-- A patient may come to the doctor again on the same day. Run once after 020.
-- While a visit is still open (waiting or with the doctor) the patient cannot be added twice.
BEGIN;

DROP INDEX IF EXISTS public.clinic_visits_one_patient_day_idx;
CREATE UNIQUE INDEX clinic_visits_one_patient_day_idx
  ON public.clinic_visits(tenant_id, patient_id, visit_date)
  WHERE status NOT IN ('cancelled', 'completed');

-- As in 017; only a completed visit no longer counts as "already in the queue".
CREATE OR REPLACE FUNCTION public.clinic_create_visit(p_tenant_id UUID,p_patient_id UUID,p_visit_type TEXT,p_creation_request_id UUID)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$ DECLARE
 day DATE:=timezone('Asia/Kolkata',now())::date;
 v public.clinic_visits; number INTEGER;
BEGIN
 IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN RAISE EXCEPTION 'Visit access denied' USING ERRCODE='42501'; END IF;
 IF p_visit_type NOT IN ('new','follow_up') OR p_visit_type IS NULL THEN RAISE EXCEPTION 'Invalid visit type' USING ERRCODE='22023'; END IF;
 IF p_creation_request_id IS NULL THEN RAISE EXCEPTION 'Missing retry key' USING ERRCODE='22023'; END IF;
 -- One clinic/day lock makes token allocation and duplicate checks atomic, without a counter table.
 PERFORM pg_advisory_xact_lock(hashtextextended('visit:'||p_tenant_id::text||':'||day::text,0));
 SELECT * INTO v FROM public.clinic_visits WHERE tenant_id=p_tenant_id AND creation_request_id=p_creation_request_id;
 IF FOUND THEN
  IF v.patient_id<>p_patient_id OR v.visit_type<>p_visit_type THEN RAISE EXCEPTION 'Retry key belongs to a different visit request' USING ERRCODE='23505'; END IF;
  RETURN public.clinic_visit_result(v.id,false);
 END IF;
 IF NOT EXISTS(SELECT 1 FROM public.clinic_patients WHERE tenant_id=p_tenant_id AND id=p_patient_id) THEN
  RAISE EXCEPTION 'Patient not found in your clinic' USING ERRCODE='P0002';
 END IF;
 SELECT * INTO v FROM public.clinic_visits WHERE tenant_id=p_tenant_id AND patient_id=p_patient_id AND visit_date=day AND status NOT IN ('cancelled','completed');
 IF FOUND THEN RETURN public.clinic_visit_result(v.id,false); END IF;
 INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,creation_request_id,created_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,p_patient_id,day,p_visit_type,p_creation_request_id,auth.uid(),auth.uid()) RETURNING * INTO v;
 SELECT coalesce(max(queue_number),0)+1 INTO number FROM public.clinic_queue_entries WHERE tenant_id=p_tenant_id AND queue_date=day;
 INSERT INTO public.clinic_queue_entries(tenant_id,visit_id,queue_date,queue_number,added_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,v.id,day,number,auth.uid(),auth.uid());
 RETURN public.clinic_visit_result(v.id,true);
END $$;

-- As in 019; an earlier visit of the same day is now part of the history too.
CREATE OR REPLACE FUNCTION public.clinic_previous_consultations(p_tenant_id UUID, p_visit_id UUID)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  this_visit public.clinic_visits;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO this_visit FROM public.clinic_visits
    WHERE tenant_id = p_tenant_id AND id = p_visit_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Visit not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN (
    SELECT coalesce(jsonb_agg(row ORDER BY row->>'visit_date' DESC, row->>'created_at' DESC), '[]'::jsonb)
    FROM (
      SELECT jsonb_build_object(
        'visit_date', v.visit_date, 'visit_type', v.visit_type, 'notes', to_jsonb(c),
        'created_at', v.created_at) AS row
      FROM public.clinic_visits v
      JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
      WHERE v.tenant_id = p_tenant_id AND v.patient_id = this_visit.patient_id
        AND v.status <> 'cancelled'
        AND (v.visit_date, v.created_at) < (this_visit.visit_date, this_visit.created_at)
      ORDER BY v.visit_date DESC, v.created_at DESC
      LIMIT 20
    ) AS earlier
  );
END $$;

NOTIFY pgrst, 'reload schema';
COMMIT;
