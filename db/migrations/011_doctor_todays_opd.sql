-- Lets a clinic's doctor read today's queue (OPD). Read only. Run once after 006.
BEGIN;

-- Returns only what the OPD list shows. The doctor gets no direct access to the tables.
CREATE OR REPLACE FUNCTION public.clinic_todays_opd(p_tenant_id UUID)
RETURNS TABLE (
  queue_number INTEGER,
  patient_number VARCHAR,
  patient_name TEXT,
  visit_type VARCHAR,
  status VARCHAR,
  added_at TIMESTAMPTZ
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  -- The signed-in user must be an active doctor of this clinic.
  IF NOT EXISTS (
    SELECT 1 FROM public.auth_memberships m
    JOIN public.auth_users u ON u.id = m.user_id
    JOIN public.saas_tenants t ON t.id = m.tenant_id
    WHERE m.user_id = auth.uid() AND m.tenant_id = p_tenant_id AND m.role = 'doctor'
      AND m.is_active AND u.is_active AND t.is_active
  ) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;

  -- Cancelled entries are left out: those patients did not come.
  RETURN QUERY
    SELECT q.queue_number, p.patient_number,
           btrim(p.first_name || ' ' || coalesce(p.surname, '')),
           v.visit_type, q.status, q.added_at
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
