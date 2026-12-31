-- Prescription notes written by the doctor for one visit. Run once after 011.
BEGIN;

CREATE TABLE IF NOT EXISTS public.clinic_consultations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  visit_id UUID NOT NULL,
  referred_by TEXT NOT NULL DEFAULT '',
  chief_complaints TEXT NOT NULL DEFAULT '',
  systemic_history TEXT NOT NULL DEFAULT '',
  ocular_history TEXT NOT NULL DEFAULT '',
  pva_od TEXT NOT NULL DEFAULT '',
  bcva_od TEXT NOT NULL DEFAULT '',
  pr_od TEXT NOT NULL DEFAULT '',
  pva_os TEXT NOT NULL DEFAULT '',
  bcva_os TEXT NOT NULL DEFAULT '',
  pr_os TEXT NOT NULL DEFAULT '',
  acc_od_sph TEXT NOT NULL DEFAULT '',
  acc_od_cyl TEXT NOT NULL DEFAULT '',
  acc_od_axis TEXT NOT NULL DEFAULT '',
  acc_os_sph TEXT NOT NULL DEFAULT '',
  acc_os_cyl TEXT NOT NULL DEFAULT '',
  acc_os_axis TEXT NOT NULL DEFAULT '',
  acc_add TEXT NOT NULL DEFAULT '',
  anterior_od TEXT NOT NULL DEFAULT '',
  anterior_os TEXT NOT NULL DEFAULT '',
  fundus_od TEXT NOT NULL DEFAULT '',
  fundus_os TEXT NOT NULL DEFAULT '',
  impressions TEXT NOT NULL DEFAULT '',
  rx TEXT NOT NULL DEFAULT '',
  advice TEXT NOT NULL DEFAULT '',
  version INTEGER NOT NULL DEFAULT 1,
  doctor_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, visit_id),
  FOREIGN KEY (tenant_id, visit_id) REFERENCES public.clinic_visits(tenant_id, id) ON DELETE RESTRICT
);
-- No direct access: the doctor uses the two functions below.
ALTER TABLE public.clinic_consultations ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_consultations FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.clinic_consultations TO service_role;

-- True when the signed-in user is an active doctor of this clinic.
CREATE OR REPLACE FUNCTION public.clinic_is_doctor(p_tenant_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.auth_memberships m
    JOIN public.auth_users u ON u.id = m.user_id
    JOIN public.saas_tenants t ON t.id = m.tenant_id
    WHERE m.user_id = auth.uid() AND m.tenant_id = p_tenant_id AND m.role = 'doctor'
      AND m.is_active AND u.is_active AND t.is_active
  );
$$;

-- The patient of a visit and the notes already saved for it.
CREATE OR REPLACE FUNCTION public.clinic_open_consultation(p_tenant_id UUID, p_visit_id UUID)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  result JSONB;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  SELECT jsonb_build_object(
    'patient', jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'age', coalesce(
        extract(year FROM age(p.date_of_birth))::int,
        extract(year FROM now() AT TIME ZONE 'Asia/Kolkata')::int - p.estimated_birth_year),
      'gender', p.gender, 'village', p.village),
    'visit_date', v.visit_date,
    'notes', to_jsonb(c))
  INTO result
  FROM public.clinic_visits v
  JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
  LEFT JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
  WHERE v.tenant_id = p_tenant_id AND v.id = p_visit_id AND v.status <> 'cancelled';
  IF result IS NULL THEN
    RAISE EXCEPTION 'Visit not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN result;
END $$;

-- Saves the notes. p_version is the version that was opened (0 for the first save).
CREATE OR REPLACE FUNCTION public.clinic_save_consultation(
  p_tenant_id UUID, p_visit_id UUID, p_notes JSONB, p_version INTEGER
) RETURNS INTEGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  current_version INTEGER;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  -- Lock the visit so that two saves cannot run at the same moment.
  PERFORM 1 FROM public.clinic_visits
    WHERE tenant_id = p_tenant_id AND id = p_visit_id AND status <> 'cancelled' FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Visit not found' USING ERRCODE = 'P0002';
  END IF;
  SELECT version INTO current_version FROM public.clinic_consultations
    WHERE tenant_id = p_tenant_id AND visit_id = p_visit_id;
  IF coalesce(current_version, 0) <> p_version THEN
    RAISE EXCEPTION 'The notes changed since they were opened' USING ERRCODE = 'P0003';
  END IF;
  INSERT INTO public.clinic_consultations
  (
    tenant_id, visit_id, referred_by, chief_complaints, systemic_history, ocular_history,
    pva_od, bcva_od, pr_od, pva_os, bcva_os, pr_os,
    acc_od_sph, acc_od_cyl, acc_od_axis, acc_os_sph, acc_os_cyl, acc_os_axis,
    acc_add, anterior_od, anterior_os, fundus_od, fundus_os, impressions,
    rx, advice, version, doctor_user_id
  )
  VALUES (
    p_tenant_id, p_visit_id,
    coalesce(p_notes->>'referred_by',''),
    coalesce(p_notes->>'chief_complaints',''),
    coalesce(p_notes->>'systemic_history',''),
    coalesce(p_notes->>'ocular_history',''),
    coalesce(p_notes->>'pva_od',''),
    coalesce(p_notes->>'bcva_od',''),
    coalesce(p_notes->>'pr_od',''),
    coalesce(p_notes->>'pva_os',''),
    coalesce(p_notes->>'bcva_os',''),
    coalesce(p_notes->>'pr_os',''),
    coalesce(p_notes->>'acc_od_sph',''),
    coalesce(p_notes->>'acc_od_cyl',''),
    coalesce(p_notes->>'acc_od_axis',''),
    coalesce(p_notes->>'acc_os_sph',''),
    coalesce(p_notes->>'acc_os_cyl',''),
    coalesce(p_notes->>'acc_os_axis',''),
    coalesce(p_notes->>'acc_add',''),
    coalesce(p_notes->>'anterior_od',''),
    coalesce(p_notes->>'anterior_os',''),
    coalesce(p_notes->>'fundus_od',''),
    coalesce(p_notes->>'fundus_os',''),
    coalesce(p_notes->>'impressions',''),
    coalesce(p_notes->>'rx',''),
    coalesce(p_notes->>'advice',''),
    p_version + 1, auth.uid()
  )
  ON CONFLICT (tenant_id, visit_id) DO UPDATE SET
      referred_by = excluded.referred_by,
      chief_complaints = excluded.chief_complaints,
      systemic_history = excluded.systemic_history,
      ocular_history = excluded.ocular_history,
      pva_od = excluded.pva_od,
      bcva_od = excluded.bcva_od,
      pr_od = excluded.pr_od,
      pva_os = excluded.pva_os,
      bcva_os = excluded.bcva_os,
      pr_os = excluded.pr_os,
      acc_od_sph = excluded.acc_od_sph,
      acc_od_cyl = excluded.acc_od_cyl,
      acc_od_axis = excluded.acc_od_axis,
      acc_os_sph = excluded.acc_os_sph,
      acc_os_cyl = excluded.acc_os_cyl,
      acc_os_axis = excluded.acc_os_axis,
      acc_add = excluded.acc_add,
      anterior_od = excluded.anterior_od,
      anterior_os = excluded.anterior_os,
      fundus_od = excluded.fundus_od,
      fundus_os = excluded.fundus_os,
      impressions = excluded.impressions,
      rx = excluded.rx,
      advice = excluded.advice,
      version = excluded.version, doctor_user_id = excluded.doctor_user_id, updated_at = now();
  RETURN p_version + 1;
END $$;

-- The OPD list now also returns the visit, so that a patient can be opened.
DROP FUNCTION IF EXISTS public.clinic_todays_opd(UUID);
CREATE FUNCTION public.clinic_todays_opd(p_tenant_id UUID)
RETURNS TABLE (
  visit_id UUID, queue_number INTEGER, patient_number VARCHAR, patient_name TEXT,
  visit_type VARCHAR, status VARCHAR, added_at TIMESTAMPTZ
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

REVOKE ALL ON FUNCTION public.clinic_is_doctor(UUID), public.clinic_open_consultation(UUID,UUID),
  public.clinic_save_consultation(UUID,UUID,JSONB,INTEGER), public.clinic_todays_opd(UUID) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_is_doctor(UUID), public.clinic_open_consultation(UUID,UUID),
  public.clinic_save_consultation(UUID,UUID,JSONB,INTEGER), public.clinic_todays_opd(UUID) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
