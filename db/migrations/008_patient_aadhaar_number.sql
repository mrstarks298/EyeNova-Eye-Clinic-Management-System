-- Adds optional Aadhaar (only the last 4 digits and a keyed hash) and the new patient number.
-- Run once after 007. Existing patients and their numbers are not changed.
-- Do not run 004, 005 or 007 again after this file: they would bring back an old function.
BEGIN;

ALTER TABLE public.clinic_patients
  ADD COLUMN IF NOT EXISTS aadhaar_last4 CHAR(4) CHECK (aadhaar_last4 ~ '^[0-9]{4}$'),
  ADD COLUMN IF NOT EXISTS aadhaar_hash TEXT;

-- One Aadhaar number can belong to only one patient in a clinic.
CREATE UNIQUE INDEX IF NOT EXISTS clinic_patients_tenant_aadhaar_idx
  ON public.clinic_patients(tenant_id, aadhaar_hash) WHERE aadhaar_hash IS NOT NULL;

GRANT UPDATE(aadhaar_last4, aadhaar_hash) ON public.clinic_patients TO authenticated;

-- Numbers that restart every day, one row per clinic, kind and date.
CREATE TABLE IF NOT EXISTS public.clinic_daily_counters (
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  counter_kind VARCHAR(20) NOT NULL,
  counter_date DATE NOT NULL,
  last_number INTEGER NOT NULL,
  PRIMARY KEY (tenant_id, counter_kind, counter_date)
);
-- Only the registration function may use the counters.
ALTER TABLE public.clinic_daily_counters ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_daily_counters FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.clinic_daily_counters TO service_role;

DROP FUNCTION IF EXISTS public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN);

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
  p_aadhaar_last4 TEXT DEFAULT NULL,
  p_aadhaar_hash TEXT DEFAULT NULL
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

  -- The same Aadhaar is always the same person, so it cannot be confirmed as separate.
  IF p_aadhaar_hash IS NOT NULL THEN
    PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || p_aadhaar_hash,0));
    IF EXISTS (SELECT 1 FROM public.clinic_patients
               WHERE tenant_id=p_tenant_id AND aadhaar_hash=p_aadhaar_hash) THEN
      RAISE EXCEPTION 'Aadhaar already registered' USING ERRCODE='EN001';
    END IF;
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
    date_of_birth,estimated_birth_year,phone_number,address,village,gender,aadhaar_last4,aadhaar_hash,
    created_by_user_id,updated_by_user_id)
  VALUES(p_tenant_id,p_registration_request_id,
    to_char(today,'DDMMYYYY') || CASE WHEN sequence_number<10 THEN '0' ELSE '' END || sequence_number,
    btrim(p_first_name),nullif(btrim(p_surname),''),p_date_of_birth,p_estimated_birth_year,
    nullif(p_phone_number,''),nullif(btrim(p_address),''),btrim(p_village),nullif(p_gender,''),
    p_aadhaar_last4,p_aadhaar_hash,auth.uid(),auth.uid())
  RETURNING * INTO existing;
  RETURN NEXT existing;
END $$;

REVOKE ALL ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN,TEXT,TEXT) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN,TEXT,TEXT) TO authenticated;
NOTIFY pgrst,'reload schema';
COMMIT;
