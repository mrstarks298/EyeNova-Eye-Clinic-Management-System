-- The clinic's own phrase buttons beside the prescription. Run once after 028.
BEGIN;

-- One row for each box the doctor has changed. Without a row the starter list is shown.
CREATE TABLE IF NOT EXISTS public.clinic_phrases (
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  field VARCHAR(30) NOT NULL,
  items JSONB NOT NULL CHECK (jsonb_typeof(items) = 'array'),
  updated_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, field)
);
-- No direct access: the two functions below check the person first.
ALTER TABLE public.clinic_phrases ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_phrases FROM PUBLIC, anon, authenticated;

-- {field: [phrase, ...]} for the boxes that were changed.
CREATE OR REPLACE FUNCTION public.clinic_get_phrases(p_tenant_id UUID)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  RETURN (SELECT coalesce(jsonb_object_agg(field, items), '{}'::jsonb)
          FROM public.clinic_phrases WHERE tenant_id = p_tenant_id);
END $$;

-- Saves the list of one box. Without a list the box goes back to the starter phrases.
CREATE OR REPLACE FUNCTION public.clinic_save_phrases(
  p_tenant_id UUID, p_field TEXT, p_items JSONB DEFAULT NULL
) RETURNS VOID LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  IF p_items IS NULL THEN
    DELETE FROM public.clinic_phrases WHERE tenant_id = p_tenant_id AND field = p_field;
    RETURN;
  END IF;
  INSERT INTO public.clinic_phrases(tenant_id, field, items, updated_by_user_id)
  VALUES (p_tenant_id, p_field, p_items, auth.uid())
  ON CONFLICT (tenant_id, field) DO UPDATE
    SET items = excluded.items, updated_by_user_id = excluded.updated_by_user_id,
        updated_at = now();
END $$;

REVOKE ALL ON FUNCTION public.clinic_get_phrases(UUID) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.clinic_save_phrases(UUID, TEXT, JSONB) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_get_phrases(UUID) TO authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_save_phrases(UUID, TEXT, JSONB) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
