-- Adds sex and village or town to patients. Run once after 004, 005 and 006.
-- Existing patients are kept; their new values stay empty until the record is edited.
-- Do not run 004 or 005 again after this file: they would bring back the old function.
BEGIN;

ALTER TABLE public.clinic_patients
  ADD COLUMN IF NOT EXISTS gender VARCHAR(10) CHECK (gender IN ('male','female','other')),
  ADD COLUMN IF NOT EXISTS village VARCHAR(150) CHECK (village IS NULL OR length(btrim(village))>0);

-- Staff may correct the two new columns, like the other patient details.
GRANT UPDATE(gender, village) ON public.clinic_patients TO authenticated;

-- The old function has no sex or village, so it is removed before the new one is created.
DROP FUNCTION IF EXISTS public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,BOOLEAN);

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
  p_allow_possible_duplicate BOOLEAN DEFAULT false
) RETURNS SETOF public.clinic_patients
LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  existing public.clinic_patients;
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

  INSERT INTO public.clinic_patients(tenant_id,registration_request_id,first_name,surname,date_of_birth,
    estimated_birth_year,phone_number,address,village,gender,created_by_user_id,updated_by_user_id)
  VALUES(p_tenant_id,p_registration_request_id,btrim(p_first_name),nullif(btrim(p_surname),''),p_date_of_birth,
    p_estimated_birth_year,nullif(p_phone_number,''),nullif(btrim(p_address),''),btrim(p_village),
    nullif(p_gender,''),auth.uid(),auth.uid())
  RETURNING * INTO existing;
  RETURN NEXT existing;
END $$;

REVOKE ALL ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,TEXT,TEXT,BOOLEAN) TO authenticated;
NOTIFY pgrst,'reload schema';
COMMIT;
