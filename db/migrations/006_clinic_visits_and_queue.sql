-- Visits and today's queue. Apply after migrations 004/005 in Supabase SQL Editor.
-- No existing patient data is changed or assigned to a clinic.
BEGIN;
DO $$ DECLARE target_table TEXT; BEGIN
 FOREACH target_table IN ARRAY ARRAY['clinic_visits','clinic_queue_entries'] LOOP
  IF to_regclass('public.'||target_table) IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM information_schema.columns c WHERE c.table_schema='public'
      AND c.table_name=target_table AND c.column_name='tenant_id'
  ) THEN RAISE EXCEPTION 'An older % table has no tenant ownership. Review it separately; no changes applied.',target_table; END IF;
 END LOOP;
END $$;
CREATE TABLE IF NOT EXISTS public.clinic_visits (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
 patient_id UUID NOT NULL,
 visit_date DATE NOT NULL,
 visit_type VARCHAR(20) NOT NULL CHECK(visit_type IN ('new','follow_up')),
 status VARCHAR(25) NOT NULL DEFAULT 'registered' CHECK(status IN ('registered','in_consultation','completed','cancelled')),
 creation_request_id UUID NOT NULL,
 version BIGINT NOT NULL DEFAULT 1 CHECK(version>0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 created_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
 updated_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
 CONSTRAINT clinic_visits_patient_fk FOREIGN KEY(tenant_id,patient_id) REFERENCES public.clinic_patients(tenant_id,id) ON DELETE RESTRICT,
 UNIQUE(tenant_id,id), UNIQUE(tenant_id,id,visit_date), UNIQUE(tenant_id,creation_request_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS clinic_visits_one_patient_day_idx
 ON public.clinic_visits(tenant_id,patient_id,visit_date) WHERE status<>'cancelled';
CREATE INDEX IF NOT EXISTS clinic_visits_history_idx ON public.clinic_visits(tenant_id,patient_id,visit_date DESC);
CREATE TABLE IF NOT EXISTS public.clinic_queue_entries (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
 visit_id UUID NOT NULL,
 queue_date DATE NOT NULL,
 queue_number INTEGER NOT NULL CHECK(queue_number>0),
 status VARCHAR(20) NOT NULL DEFAULT 'waiting' CHECK(status IN ('waiting','called','completed','cancelled')),
 version BIGINT NOT NULL DEFAULT 1 CHECK(version>0),
 added_at TIMESTAMPTZ NOT NULL DEFAULT now(),updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 added_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
 updated_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
 CONSTRAINT clinic_queue_entries_visit_fk FOREIGN KEY(tenant_id,visit_id,queue_date)
   REFERENCES public.clinic_visits(tenant_id,id,visit_date) ON DELETE RESTRICT,
 UNIQUE(tenant_id,visit_id), UNIQUE(tenant_id,queue_date,queue_number)
);
CREATE OR REPLACE FUNCTION public.clinic_can_manage_visits(p_tenant_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$ SELECT public.clinic_can_manage_patients(p_tenant_id); $$;
REVOKE ALL ON FUNCTION public.clinic_can_manage_visits(UUID) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.clinic_can_manage_visits(UUID) TO authenticated;
ALTER TABLE public.clinic_visits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clinic_queue_entries ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS clinic_visits_staff_select ON public.clinic_visits;
CREATE POLICY clinic_visits_staff_select ON public.clinic_visits FOR SELECT TO authenticated
 USING(public.clinic_can_manage_visits(tenant_id));
DROP POLICY IF EXISTS clinic_queue_staff_select ON public.clinic_queue_entries;
CREATE POLICY clinic_queue_staff_select ON public.clinic_queue_entries FOR SELECT TO authenticated
 USING(public.clinic_can_manage_visits(tenant_id));
REVOKE ALL ON public.clinic_visits,public.clinic_queue_entries FROM anon,authenticated;
GRANT SELECT ON public.clinic_visits,public.clinic_queue_entries TO authenticated;
GRANT ALL ON public.clinic_visits,public.clinic_queue_entries TO service_role;

-- Internal serializer. No client role can call it directly.
CREATE OR REPLACE FUNCTION public.clinic_visit_result(p_visit_id UUID,p_created BOOLEAN)
RETURNS JSONB LANGUAGE sql SET search_path=''
AS $$ SELECT jsonb_build_object(
 'created',p_created,
 'visit',jsonb_build_object('id',v.id,'patient_id',v.patient_id,'visit_date',v.visit_date,'visit_type',v.visit_type,'status',v.status,'version',v.version),
 'queue_entry',jsonb_build_object('id',q.id,'queue_date',q.queue_date,'queue_number',q.queue_number,'status',q.status,'version',q.version)
 ) FROM public.clinic_visits v JOIN public.clinic_queue_entries q ON q.tenant_id=v.tenant_id AND q.visit_id=v.id WHERE v.id=p_visit_id;
$$;
REVOKE ALL ON FUNCTION public.clinic_visit_result(UUID,BOOLEAN) FROM PUBLIC,anon,authenticated;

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
 IF p_visit_type='follow_up' AND NOT EXISTS(
  SELECT 1 FROM public.clinic_visits WHERE tenant_id=p_tenant_id AND patient_id=p_patient_id AND visit_date<day AND status='completed'
 ) THEN RAISE EXCEPTION 'A follow-up needs a previous completed visit; use New consultation' USING ERRCODE='22023'; END IF;
 INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,creation_request_id,created_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,p_patient_id,day,p_visit_type,p_creation_request_id,auth.uid(),auth.uid()) RETURNING * INTO v;
 SELECT coalesce(max(queue_number),0)+1 INTO number FROM public.clinic_queue_entries WHERE tenant_id=p_tenant_id AND queue_date=day;
 INSERT INTO public.clinic_queue_entries(tenant_id,visit_id,queue_date,queue_number,added_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,v.id,day,number,auth.uid(),auth.uid());
 RETURN public.clinic_visit_result(v.id,true);
END $$;
REVOKE ALL ON FUNCTION public.clinic_create_visit(UUID,UUID,TEXT,UUID) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.clinic_create_visit(UUID,UUID,TEXT,UUID) TO authenticated;

CREATE OR REPLACE FUNCTION public.clinic_set_queue_status(p_tenant_id UUID,p_queue_id UUID,p_status TEXT,p_expected_version BIGINT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$ DECLARE q public.clinic_queue_entries; next_visit_status TEXT; BEGIN
 IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN RAISE EXCEPTION 'Queue access denied' USING ERRCODE='42501'; END IF;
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
REVOKE ALL ON FUNCTION public.clinic_set_queue_status(UUID,UUID,TEXT,BIGINT) FROM PUBLIC,anon;
GRANT EXECUTE ON FUNCTION public.clinic_set_queue_status(UUID,UUID,TEXT,BIGINT) TO authenticated;
NOTIFY pgrst,'reload schema';
COMMIT;
