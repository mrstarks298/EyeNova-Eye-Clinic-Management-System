-- The doctor's patient list for any day, not only today. Run once after 022.
BEGIN;

DROP FUNCTION IF EXISTS public.clinic_todays_opd(UUID);

-- As in 015, with an optional day. Without p_date it is today, so the old call still works.
CREATE OR REPLACE FUNCTION public.clinic_todays_opd(p_tenant_id UUID, p_date DATE DEFAULT NULL)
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
      AND q.queue_date = coalesce(p_date, (now() AT TIME ZONE 'Asia/Kolkata')::date)
      AND q.status <> 'cancelled'
    ORDER BY q.queue_number
    LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.clinic_todays_opd(UUID, DATE) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_todays_opd(UUID, DATE) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
