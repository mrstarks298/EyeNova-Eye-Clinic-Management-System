-- Removes 11 columns that the application never filled. Run once after 019.
-- It stops without changing anything if one of them holds a value.
-- Do not run 008, 014 or 016 again after this file: they would add the columns back.
BEGIN;

DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM public.clinic_patients p
             WHERE to_jsonb(p)->>'aadhaar_hash' IS NOT NULL)
    OR EXISTS (SELECT 1 FROM public.clinic_paper_formats f
               WHERE coalesce(to_jsonb(f)->>'layout', 'classic') <> 'classic')
    OR EXISTS (SELECT 1 FROM public.clinic_consultations c WHERE
      coalesce(to_jsonb(c)->>'near_od_sph', '') <> ''
      OR coalesce(to_jsonb(c)->>'near_od_cyl', '') <> ''
      OR coalesce(to_jsonb(c)->>'near_od_axis', '') <> ''
      OR coalesce(to_jsonb(c)->>'near_os_sph', '') <> ''
      OR coalesce(to_jsonb(c)->>'near_os_cyl', '') <> ''
      OR coalesce(to_jsonb(c)->>'near_os_axis', '') <> ''
      OR coalesce(to_jsonb(c)->>'pd_distance', '') <> ''
      OR coalesce(to_jsonb(c)->>'pd_near', '') <> ''
      OR coalesce(to_jsonb(c)->>'lens_type', '') <> '')
  THEN
    RAISE EXCEPTION 'A column to be removed holds data; nothing was changed';
  END IF;
END $$;

-- Registration no longer takes or stores the Aadhaar hash.
DROP FUNCTION IF EXISTS public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN,TEXT,TEXT);
CREATE OR REPLACE FUNCTION public.clinic_register_patient(
  p_tenant_id UUID,
  p_registration_request_id UUID,
  p_first_name TEXT,
  p_surname TEXT,
  p_date_of_birth DATE,
  p_estimated_birth_year INTEGER,
  p_phone_number TEXT,
  p_address TEXT,
  p_village TEXT,
  p_gender TEXT DEFAULT NULL,
  p_allow_possible_duplicate BOOLEAN DEFAULT false,
  p_aadhaar_last4 TEXT DEFAULT NULL
) RETURNS SETOF public.clinic_patients
LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  existing public.clinic_patients;
  today DATE := (now() AT TIME ZONE 'Asia/Kolkata')::date;
  sequence_number INTEGER;
BEGIN
  IF NOT public.clinic_can_manage_patients(p_tenant_id) THEN
    RAISE EXCEPTION 'Patient access denied' USING ERRCODE='42501';
  END IF;

  -- The same save sent twice returns the patient created the first time.
  PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || p_registration_request_id::text,0));
  SELECT * INTO existing FROM public.clinic_patients
    WHERE tenant_id=p_tenant_id AND registration_request_id=p_registration_request_id;
  IF FOUND THEN
    RETURN NEXT existing;
    RETURN;
  END IF;

  -- Only one staff member at a time can save the same full name.
  PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || lower(btrim(p_first_name))
    || '|' || lower(btrim(coalesce(p_surname,''))),0));
  IF NOT coalesce(p_allow_possible_duplicate,false) AND EXISTS (
    SELECT 1 FROM public.clinic_patients
    WHERE tenant_id=p_tenant_id
      AND lower(btrim(first_name))=lower(btrim(p_first_name))
      AND lower(btrim(coalesce(surname,'')))=lower(btrim(coalesce(p_surname,'')))
      AND ((date_of_birth IS NOT DISTINCT FROM p_date_of_birth
            AND estimated_birth_year IS NOT DISTINCT FROM p_estimated_birth_year)
           OR (nullif(p_phone_number,'') IS NOT NULL AND phone_number=p_phone_number))
  ) THEN
    RAISE EXCEPTION 'Possible duplicate patient' USING ERRCODE='P0002';
  END IF;

  -- Patient number: date (ddmmyyyy) and the day's sequence, for example 3012202601.
  INSERT INTO public.clinic_daily_counters AS counter (tenant_id,counter_kind,counter_date,last_number)
  VALUES (p_tenant_id,'patient',today,1)
  ON CONFLICT (tenant_id,counter_kind,counter_date)
  DO UPDATE SET last_number=counter.last_number+1
  RETURNING counter.last_number INTO sequence_number;

  INSERT INTO public.clinic_patients(tenant_id,registration_request_id,patient_number,first_name,surname,
    date_of_birth,estimated_birth_year,phone_number,address,village,gender,aadhaar_last4,
    created_by_user_id,updated_by_user_id)
  VALUES(p_tenant_id,p_registration_request_id,
    to_char(today,'DDMMYYYY') || CASE WHEN sequence_number<10 THEN '0' ELSE '' END || sequence_number,
    btrim(p_first_name),nullif(btrim(p_surname),''),p_date_of_birth,p_estimated_birth_year,
    nullif(p_phone_number,''),nullif(btrim(p_address),''),btrim(p_village),nullif(p_gender,''),
    p_aadhaar_last4,auth.uid(),auth.uid())
  RETURNING * INTO existing;
  RETURN NEXT existing;
END $$;
REVOKE ALL ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN,TEXT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN,TEXT) TO authenticated;

-- Saving notes without the near-vision, PD and lens columns.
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

ALTER TABLE public.clinic_patients DROP COLUMN IF EXISTS aadhaar_hash;
ALTER TABLE public.clinic_paper_formats DROP COLUMN IF EXISTS layout;
ALTER TABLE public.clinic_consultations
  DROP COLUMN IF EXISTS near_od_sph,
  DROP COLUMN IF EXISTS near_od_cyl,
  DROP COLUMN IF EXISTS near_od_axis,
  DROP COLUMN IF EXISTS near_os_sph,
  DROP COLUMN IF EXISTS near_os_cyl,
  DROP COLUMN IF EXISTS near_os_axis,
  DROP COLUMN IF EXISTS pd_distance,
  DROP COLUMN IF EXISTS pd_near,
  DROP COLUMN IF EXISTS lens_type;

NOTIFY pgrst, 'reload schema';
COMMIT;
