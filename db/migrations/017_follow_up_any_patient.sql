-- A follow-up can be added for any registered patient, as in the source design. Run once after 016.
-- The only change from 006: the check for an earlier completed visit is removed.
BEGIN;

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
 SELECT * INTO v FROM public.clinic_visits WHERE tenant_id=p_tenant_id AND patient_id=p_patient_id AND visit_date=day AND status<>'cancelled';
 IF FOUND THEN RETURN public.clinic_visit_result(v.id,false); END IF;
 INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,creation_request_id,created_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,p_patient_id,day,p_visit_type,p_creation_request_id,auth.uid(),auth.uid()) RETURNING * INTO v;
 SELECT coalesce(max(queue_number),0)+1 INTO number FROM public.clinic_queue_entries WHERE tenant_id=p_tenant_id AND queue_date=day;
 INSERT INTO public.clinic_queue_entries(tenant_id,visit_id,queue_date,queue_number,added_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,v.id,day,number,auth.uid(),auth.uid());
 RETURN public.clinic_visit_result(v.id,true);
END $$;

NOTIFY pgrst, 'reload schema';
COMMIT;
