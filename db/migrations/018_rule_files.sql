-- The clinic's own diagnosis and Rx files, with all earlier versions. Run once after 017.
-- No version in use means: the built-in starter file.
BEGIN;

CREATE TABLE IF NOT EXISTS public.clinic_rule_files (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  kind VARCHAR(2) NOT NULL CHECK (kind IN ('dx', 'rx')),
  version INTEGER NOT NULL,
  file_name VARCHAR(200) NOT NULL,
  -- The uploaded workbook, so that it can be downloaded again.
  file_base64 TEXT NOT NULL,
  -- The checked rows that the diagnosis panel uses.
  rules JSONB NOT NULL,
  is_current BOOLEAN NOT NULL,
  uploaded_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, kind, version)
);
-- A clinic has at most one file of each kind in use.
CREATE UNIQUE INDEX IF NOT EXISTS clinic_rule_files_current_idx
  ON public.clinic_rule_files (tenant_id, kind) WHERE is_current;

-- Only the backend (service role) reads and writes this table.
ALTER TABLE public.clinic_rule_files ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_rule_files FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.clinic_rule_files TO service_role;

-- Saves a new version and makes it the one in use, in one step. The built-in file is version 1.
CREATE OR REPLACE FUNCTION public.clinic_add_rule_file(
  p_tenant_id UUID, p_user_id UUID, p_kind TEXT, p_file_name TEXT, p_file_base64 TEXT, p_rules JSONB
) RETURNS INTEGER LANGUAGE plpgsql SET search_path=''
AS $$
DECLARE
  next_version INTEGER;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('rules:' || p_tenant_id::text || p_kind, 0));
  SELECT coalesce(max(version), 1) + 1 INTO next_version
    FROM public.clinic_rule_files WHERE tenant_id = p_tenant_id AND kind = p_kind;
  UPDATE public.clinic_rule_files SET is_current = false
    WHERE tenant_id = p_tenant_id AND kind = p_kind AND is_current;
  INSERT INTO public.clinic_rule_files
    (tenant_id, kind, version, file_name, file_base64, rules, is_current, uploaded_by_user_id)
  VALUES
    (p_tenant_id, p_kind, next_version, p_file_name, p_file_base64, p_rules, true, p_user_id);
  RETURN next_version;
END $$;

-- Switches to an earlier version; p_id NULL goes back to the built-in file.
CREATE OR REPLACE FUNCTION public.clinic_use_rule_file(p_tenant_id UUID, p_kind TEXT, p_id UUID)
RETURNS VOID LANGUAGE plpgsql SET search_path=''
AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('rules:' || p_tenant_id::text || p_kind, 0));
  IF p_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM public.clinic_rule_files
    WHERE tenant_id = p_tenant_id AND kind = p_kind AND id = p_id
  ) THEN
    RAISE EXCEPTION 'File not found' USING ERRCODE = 'P0002';
  END IF;
  UPDATE public.clinic_rule_files SET is_current = false
    WHERE tenant_id = p_tenant_id AND kind = p_kind AND is_current;
  UPDATE public.clinic_rule_files SET is_current = true
    WHERE tenant_id = p_tenant_id AND kind = p_kind AND id = p_id;
END $$;

REVOKE ALL ON FUNCTION public.clinic_add_rule_file(UUID,UUID,TEXT,TEXT,TEXT,JSONB),
  public.clinic_use_rule_file(UUID,TEXT,UUID) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_add_rule_file(UUID,UUID,TEXT,TEXT,TEXT,JSONB),
  public.clinic_use_rule_file(UUID,TEXT,UUID) TO service_role;
NOTIFY pgrst, 'reload schema';
COMMIT;
