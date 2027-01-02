-- Patient History, Daily Report, End of Day and backup. Read only. Run once after 026.
BEGIN;

-- The clinic's calendar day of a moment.
CREATE OR REPLACE FUNCTION public.clinic_day(p_moment TIMESTAMPTZ)
RETURNS DATE LANGUAGE sql STABLE SET search_path=''
AS $$ SELECT (p_moment AT TIME ZONE 'Asia/Kolkata')::date; $$;

-- Medicines given from p_from to p_to (either may be empty), for one patient or all.
CREATE OR REPLACE FUNCTION public.clinic_dispensed_rows(
  p_tenant_id UUID, p_from DATE, p_to DATE, p_patient_id UUID
) RETURNS JSONB LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.at), '[]'::jsonb) FROM (
    SELECT d.dispensed_at AS at, jsonb_build_object(
      'at', d.dispensed_at,
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'visit_id', d.visit_id, 'medicine', d.medicine, 'dose', d.dose, 'quantity', d.quantity,
      'by', u.full_name) AS item
    FROM public.clinic_dispensings d
    JOIN public.clinic_visits v ON v.tenant_id = d.tenant_id AND v.id = d.visit_id
    JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
    JOIN public.auth_users u ON u.id = d.dispensed_by_user_id
    WHERE d.tenant_id = p_tenant_id
      AND (p_patient_id IS NULL OR v.patient_id = p_patient_id)
      AND (p_from IS NULL OR public.clinic_day(d.dispensed_at) >= p_from)
      AND (p_to IS NULL OR public.clinic_day(d.dispensed_at) <= p_to)
  ) AS row;
$$;

-- Bills of the same period, deleted ones included and marked.
CREATE OR REPLACE FUNCTION public.clinic_bill_rows(
  p_tenant_id UUID, p_from DATE, p_to DATE, p_patient_id UUID
) RETURNS JSONB LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.at), '[]'::jsonb) FROM (
    SELECT b.created_at AS at, public.clinic_bill_json(b) || jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, ''))) AS item
    FROM public.clinic_bills b
    JOIN public.clinic_patients p ON p.tenant_id = b.tenant_id AND p.id = b.patient_id
    WHERE b.tenant_id = p_tenant_id
      AND (p_patient_id IS NULL OR b.patient_id = p_patient_id)
      AND (p_from IS NULL OR public.clinic_day(b.created_at) >= p_from)
      AND (p_to IS NULL OR public.clinic_day(b.created_at) <= p_to)
  ) AS row;
$$;

-- Staff: what was dispensed and billed on one day.
CREATE OR REPLACE FUNCTION public.clinic_daily_report(p_tenant_id UUID, p_date DATE)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  RETURN jsonb_build_object(
    'dispensed', public.clinic_dispensed_rows(p_tenant_id, p_date, p_date, NULL),
    'bills', public.clinic_bill_rows(p_tenant_id, p_date, p_date, NULL));
END $$;

-- Doctor: everything in a period, for one patient or all. Used by Patient History,
-- End of Day and the backup.
CREATE OR REPLACE FUNCTION public.clinic_records(
  p_tenant_id UUID, p_from DATE DEFAULT NULL, p_to DATE DEFAULT NULL,
  p_patient_id UUID DEFAULT NULL
) RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  visits JSONB;
  dispensed JSONB;
  bills JSONB;
  patients JSONB;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.day, row.at), '[]'::jsonb) INTO visits FROM (
    SELECT v.visit_date AS day, v.created_at AS at, jsonb_build_object(
      'visit_id', v.id, 'visit_date', v.visit_date, 'visit_type', v.visit_type,
      'status', v.status,
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'doctor', u.full_name,
      -- Empty when no workup was saved.
      'notes', to_jsonb(c) - 'id' - 'tenant_id' - 'visit_id' - 'doctor_user_id') AS item
    FROM public.clinic_visits v
    JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
    LEFT JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
    LEFT JOIN public.auth_users u ON u.id = c.doctor_user_id
    WHERE v.tenant_id = p_tenant_id AND v.status <> 'cancelled'
      AND (p_patient_id IS NULL OR v.patient_id = p_patient_id)
      AND (p_from IS NULL OR v.visit_date >= p_from)
      AND (p_to IS NULL OR v.visit_date <= p_to)
  ) AS row;
  dispensed := public.clinic_dispensed_rows(p_tenant_id, p_from, p_to, p_patient_id);
  bills := public.clinic_bill_rows(p_tenant_id, p_from, p_to, p_patient_id);
  -- Patients registered in the period, and everyone who appears in it.
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.at), '[]'::jsonb) INTO patients FROM (
    SELECT p.created_at AS at, jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'gender', p.gender, 'date_of_birth', p.date_of_birth,
      'estimated_birth_year', p.estimated_birth_year,
      'phone_number', p.phone_number, 'village', p.village, 'address', p.address,
      'aadhaar_last4', p.aadhaar_last4, 'registered_at', p.created_at,
      'registered_on', public.clinic_day(p.created_at)) AS item
    FROM public.clinic_patients p
    WHERE p.tenant_id = p_tenant_id
      AND (p_patient_id IS NULL OR p.id = p_patient_id)
      AND (p_patient_id IS NOT NULL
        OR ((p_from IS NULL OR public.clinic_day(p.created_at) >= p_from)
            AND (p_to IS NULL OR public.clinic_day(p.created_at) <= p_to))
        OR p.patient_number IN (
          SELECT x->>'patient_number' FROM jsonb_array_elements(visits || dispensed || bills) x))
  ) AS row;
  RETURN jsonb_build_object(
    'patients', patients, 'visits', visits, 'dispensed', dispensed, 'bills', bills);
END $$;

-- Doctor: finds a patient by name, village, mobile number or patient ID.
CREATE OR REPLACE FUNCTION public.clinic_doctor_find_patients(p_tenant_id UUID, p_text TEXT)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  -- % and _ are searched as ordinary characters.
  wanted TEXT := '%' || replace(replace(replace(btrim(p_text), '\', '\\'), '%', '\%'), '_', '\_') || '%';
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  IF length(btrim(coalesce(p_text, ''))) < 2 THEN
    RETURN '[]'::jsonb;
  END IF;
  RETURN (
    SELECT coalesce(jsonb_agg(row.item ORDER BY row.at DESC), '[]'::jsonb) FROM (
      SELECT p.created_at AS at, jsonb_build_object(
        'id', p.id, 'patient_number', p.patient_number,
        'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
        'village', p.village, 'phone_number', p.phone_number) AS item
      FROM public.clinic_patients p
      WHERE p.tenant_id = p_tenant_id
        AND (p.search_name ILIKE wanted OR p.village ILIKE wanted
             OR p.phone_number ILIKE wanted OR p.patient_number ILIKE wanted)
      ORDER BY p.created_at DESC
      LIMIT 25
    ) AS row);
END $$;

-- The row helpers are only for the functions above.
REVOKE ALL ON FUNCTION public.clinic_day(TIMESTAMPTZ) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.clinic_dispensed_rows(UUID, DATE, DATE, UUID) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.clinic_bill_rows(UUID, DATE, DATE, UUID) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.clinic_daily_report(UUID, DATE) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.clinic_records(UUID, DATE, DATE, UUID) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.clinic_doctor_find_patients(UUID, TEXT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_daily_report(UUID, DATE) TO authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_records(UUID, DATE, DATE, UUID) TO authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_doctor_find_patients(UUID, TEXT) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
