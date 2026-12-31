-- Patient registration: isolated clinics, staff access, audit, retry safety.
-- Run in Supabase SQL Editor. Existing unscoped patient data is never assigned/deleted.
BEGIN;
DO $$ BEGIN
 IF to_regclass('public.clinic_patients') IS NOT NULL AND NOT EXISTS (
   SELECT 1 FROM information_schema.columns WHERE table_schema='public'
     AND table_name='clinic_patients' AND column_name='tenant_id'
 ) THEN
   RAISE EXCEPTION 'An older clinic_patients table exists without tenant ownership. Review/backfill its ownership separately; no changes applied.';
 END IF;
END $$;
CREATE TABLE IF NOT EXISTS public.clinic_patients (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
 patient_number VARCHAR(30) NOT NULL DEFAULT ('P-' || upper(substr(replace(gen_random_uuid()::text,'-',''),1,16))),
 first_name VARCHAR(100) NOT NULL CHECK (length(btrim(first_name))>0),
 surname VARCHAR(100),
 date_of_birth DATE,
 estimated_birth_year SMALLINT,
 phone_number VARCHAR(15) CHECK (phone_number IS NULL OR phone_number ~ '^[0-9]{7,15}$'),
 address VARCHAR(1000),
 search_name TEXT GENERATED ALWAYS AS (lower(btrim(first_name || ' ' || coalesce(surname,'')))) STORED,
 registration_request_id UUID NOT NULL,
 version BIGINT NOT NULL DEFAULT 1 CHECK (version>0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 created_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
 updated_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
 CONSTRAINT clinic_patients_birth_details CHECK (
   (date_of_birth IS NOT NULL AND estimated_birth_year IS NULL
    AND date_of_birth <= timezone('Asia/Kolkata',now())::date
    AND extract(year FROM date_of_birth) >= extract(year FROM timezone('Asia/Kolkata',now()))-130)
   OR (date_of_birth IS NULL AND estimated_birth_year IS NOT NULL
    AND estimated_birth_year BETWEEN extract(year FROM timezone('Asia/Kolkata',now()))-130
                                AND extract(year FROM timezone('Asia/Kolkata',now())))
 ),
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,patient_number),
 UNIQUE(tenant_id,registration_request_id)
);
CREATE INDEX IF NOT EXISTS clinic_patients_tenant_created_idx
 ON public.clinic_patients(tenant_id,created_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS clinic_patients_tenant_phone_idx ON public.clinic_patients(tenant_id,phone_number);
-- Exact duplicate candidates are advisory: same name and birth details can be different people.
CREATE OR REPLACE FUNCTION public.clinic_can_manage_patients(p_tenant_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
 SELECT EXISTS (
  SELECT 1 FROM public.auth_memberships m
  JOIN public.auth_users u ON u.id=m.user_id
  JOIN public.saas_tenants t ON t.id=m.tenant_id
  WHERE m.user_id=auth.uid() AND m.tenant_id=p_tenant_id
    AND m.role='staff' AND m.is_active AND u.is_active AND t.is_active
    AND (SELECT count(*) FROM public.auth_memberships all_m WHERE all_m.user_id=auth.uid())=1
 );
$$;
REVOKE ALL ON FUNCTION public.clinic_can_manage_patients(UUID) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_can_manage_patients(UUID) TO authenticated;
ALTER TABLE public.clinic_patients ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS clinic_patients_staff_select ON public.clinic_patients;
CREATE POLICY clinic_patients_staff_select ON public.clinic_patients FOR SELECT TO authenticated
 USING (public.clinic_can_manage_patients(tenant_id));
DROP POLICY IF EXISTS clinic_patients_staff_update ON public.clinic_patients;
CREATE POLICY clinic_patients_staff_update ON public.clinic_patients FOR UPDATE TO authenticated
 USING (public.clinic_can_manage_patients(tenant_id))
 WITH CHECK (public.clinic_can_manage_patients(tenant_id));
REVOKE ALL ON public.clinic_patients FROM anon,authenticated;
GRANT SELECT ON public.clinic_patients TO authenticated;
GRANT UPDATE(first_name,surname,date_of_birth,estimated_birth_year,phone_number,address)
 ON public.clinic_patients TO authenticated;
GRANT ALL ON public.clinic_patients TO service_role;

CREATE OR REPLACE FUNCTION public.clinic_patient_audit()
RETURNS trigger LANGUAGE plpgsql SET search_path=''
AS $$ BEGIN
 IF NOT public.clinic_can_manage_patients(NEW.tenant_id) THEN
   RAISE EXCEPTION 'Patient access denied' USING ERRCODE='42501';
 END IF;
 IF TG_OP='INSERT' THEN
   NEW.created_by_user_id:=auth.uid(); NEW.updated_by_user_id:=auth.uid();
   NEW.created_at:=statement_timestamp(); NEW.updated_at:=NEW.created_at; NEW.version:=1;
 ELSE
   IF ROW(NEW.id,NEW.tenant_id,NEW.patient_number,NEW.registration_request_id,NEW.created_by_user_id,NEW.created_at)
      IS DISTINCT FROM ROW(OLD.id,OLD.tenant_id,OLD.patient_number,OLD.registration_request_id,OLD.created_by_user_id,OLD.created_at) THEN
     RAISE EXCEPTION 'Patient identity is immutable' USING ERRCODE='42501';
   END IF;
   NEW.updated_by_user_id:=auth.uid(); NEW.updated_at:=statement_timestamp(); NEW.version:=OLD.version+1;
 END IF;
 RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.clinic_patient_audit() FROM PUBLIC,anon,authenticated;
DROP TRIGGER IF EXISTS clinic_patients_audit ON public.clinic_patients;
CREATE TRIGGER clinic_patients_audit BEFORE INSERT OR UPDATE ON public.clinic_patients
 FOR EACH ROW EXECUTE FUNCTION public.clinic_patient_audit();

CREATE OR REPLACE FUNCTION public.clinic_register_patient(
 p_tenant_id UUID, p_registration_request_id UUID, p_first_name TEXT,
 p_surname TEXT, p_date_of_birth DATE, p_estimated_birth_year INTEGER,
 p_phone_number TEXT, p_address TEXT, p_allow_possible_duplicate BOOLEAN DEFAULT false
) RETURNS SETOF public.clinic_patients LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$ DECLARE existing public.clinic_patients; BEGIN
 IF NOT public.clinic_can_manage_patients(p_tenant_id) THEN
   RAISE EXCEPTION 'Patient access denied' USING ERRCODE='42501';
 END IF;
 -- Serialize retries and same-name/birth candidates, including concurrent staff requests.
 PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || p_registration_request_id::text,0));
 SELECT * INTO existing FROM public.clinic_patients
   WHERE tenant_id=p_tenant_id AND registration_request_id=p_registration_request_id;
 IF FOUND THEN RETURN NEXT existing; RETURN; END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || lower(btrim(p_first_name))
   || '|' || lower(btrim(coalesce(p_surname,''))) || '|' || coalesce(p_date_of_birth::text,p_estimated_birth_year::text,''),0));
 IF NOT coalesce(p_allow_possible_duplicate,false) AND EXISTS (
   SELECT 1 FROM public.clinic_patients WHERE tenant_id=p_tenant_id
    AND lower(btrim(first_name))=lower(btrim(p_first_name))
    AND lower(btrim(coalesce(surname,'')))=lower(btrim(coalesce(p_surname,'')))
    AND date_of_birth IS NOT DISTINCT FROM p_date_of_birth
    AND estimated_birth_year IS NOT DISTINCT FROM p_estimated_birth_year
 ) THEN
   RAISE EXCEPTION 'A patient with the same name and birth details may already exist. Search before registering a separate patient.' USING ERRCODE='P0002';
 END IF;
 INSERT INTO public.clinic_patients(tenant_id,registration_request_id,first_name,surname,date_of_birth,
   estimated_birth_year,phone_number,address,created_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,p_registration_request_id,btrim(p_first_name),nullif(btrim(p_surname),''),p_date_of_birth,
   p_estimated_birth_year,nullif(p_phone_number,''),nullif(btrim(p_address),''),auth.uid(),auth.uid())
 RETURNING * INTO existing;
 RETURN NEXT existing;
END $$;
REVOKE ALL ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,BOOLEAN) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.clinic_register_patient(UUID,UUID,TEXT,TEXT,DATE,INTEGER,TEXT,TEXT,BOOLEAN) TO authenticated;
NOTIFY pgrst,'reload schema';
COMMIT;
