-- Only the doctor calls, completes and cancels patients in today's queue. Run once after 014.
BEGIN;

-- Same rules as in 006; only the person allowed has changed from staff to doctor.
CREATE OR REPLACE FUNCTION public.clinic_set_queue_status(p_tenant_id UUID,p_queue_id UUID,p_status TEXT,p_expected_version BIGINT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$ DECLARE q public.clinic_queue_entries; next_visit_status TEXT; BEGIN
 IF NOT public.clinic_is_doctor(p_tenant_id) THEN RAISE EXCEPTION 'Queue access denied' USING ERRCODE='42501'; END IF;
 SELECT * INTO q FROM public.clinic_queue_entries WHERE tenant_id=p_tenant_id AND id=p_queue_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Queue entry not found in your clinic' USING ERRCODE='P0002'; END IF;
 IF q.queue_date<>timezone('Asia/Kolkata',now())::date THEN RAISE EXCEPTION 'Only today''s queue can be changed; refresh the queue' USING ERRCODE='P0003'; END IF;
 IF p_expected_version IS NULL OR q.version<>p_expected_version THEN RAISE EXCEPTION 'This queue entry changed; refresh before updating' USING ERRCODE='P0003'; END IF;
 IF p_status=q.status THEN RETURN public.clinic_visit_result(q.visit_id,false); END IF;
 IF NOT ((q.status='waiting' AND p_status IN ('called','cancelled')) OR
         (q.status='called' AND p_status IN ('waiting','completed','cancelled'))) OR p_status IS NULL THEN
  RAISE EXCEPTION 'This status change is not allowed' USING ERRCODE='22023';
 END IF;
 next_visit_status:=CASE p_status WHEN 'waiting' THEN 'registered' WHEN 'called' THEN 'in_consultation' ELSE p_status END;
 UPDATE public.clinic_visits SET status=next_visit_status,version=version+1,updated_at=statement_timestamp(),updated_by_user_id=auth.uid()
 WHERE tenant_id=p_tenant_id AND id=q.visit_id;
 UPDATE public.clinic_queue_entries SET status=p_status,version=version+1,updated_at=statement_timestamp(),updated_by_user_id=auth.uid()
 WHERE tenant_id=p_tenant_id AND id=q.id;
 RETURN public.clinic_visit_result(q.visit_id,false);
END $$;

-- The OPD list now also returns the queue entry, so that its status can be changed.
DROP FUNCTION IF EXISTS public.clinic_todays_opd(UUID);
CREATE FUNCTION public.clinic_todays_opd(p_tenant_id UUID)
RETURNS TABLE (
  visit_id UUID, queue_number INTEGER, patient_number VARCHAR, patient_name TEXT,
  visit_type VARCHAR, status VARCHAR, added_at TIMESTAMPTZ,
  queue_id UUID, queue_version BIGINT
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT v.id, q.queue_number, p.patient_number,
           btrim(p.first_name || ' ' || coalesce(p.surname, '')),
           v.visit_type, q.status, q.added_at, q.id, q.version
    FROM public.clinic_queue_entries q
    JOIN public.clinic_visits v ON v.tenant_id = q.tenant_id AND v.id = q.visit_id
    JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
    WHERE q.tenant_id = p_tenant_id
      AND q.queue_date = (now() AT TIME ZONE 'Asia/Kolkata')::date
      AND q.status <> 'cancelled'
    ORDER BY q.queue_number
    LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.clinic_todays_opd(UUID) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_todays_opd(UUID) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
