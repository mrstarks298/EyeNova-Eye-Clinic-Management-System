-- The clinic's own prescription (Rx) paper. Run once. No existing data is changed.
BEGIN;

-- A private storage folder. Files can be reached only through the backend.
INSERT INTO storage.buckets (id, name, public)
VALUES ('prescription-papers', 'prescription-papers', false)
ON CONFLICT (id) DO NOTHING;

-- One row for every saved version of a clinic's paper.
CREATE TABLE IF NOT EXISTS public.clinic_paper_formats (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  version INTEGER NOT NULL,
  file_name VARCHAR(200) NOT NULL,
  storage_path TEXT NOT NULL,
  -- The empty area where the prescription is written, in percent of the page.
  area_left NUMERIC(5,2) NOT NULL,
  area_top NUMERIC(5,2) NOT NULL,
  area_width NUMERIC(5,2) NOT NULL,
  area_height NUMERIC(5,2) NOT NULL,
  is_current BOOLEAN NOT NULL,
  uploaded_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (tenant_id, version),
  CHECK (area_left >= 0 AND area_top >= 0 AND area_width >= 10 AND area_height >= 10
         AND area_left + area_width <= 100 AND area_top + area_height <= 100)
);
-- A clinic has at most one paper in use.
CREATE UNIQUE INDEX IF NOT EXISTS clinic_paper_formats_current_idx
  ON public.clinic_paper_formats (tenant_id) WHERE is_current;

-- Only the backend (service role) reads and writes this table.
ALTER TABLE public.clinic_paper_formats ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_paper_formats FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.clinic_paper_formats TO service_role;

-- Saves a new version and makes it the one in use, in one step.
CREATE OR REPLACE FUNCTION public.clinic_add_paper_format(
  p_tenant_id UUID, p_user_id UUID, p_file_name TEXT, p_storage_path TEXT,
  p_area_left NUMERIC, p_area_top NUMERIC, p_area_width NUMERIC, p_area_height NUMERIC
) RETURNS SETOF public.clinic_paper_formats
LANGUAGE plpgsql SET search_path=''
AS $$
DECLARE
  next_version INTEGER;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('paper:' || p_tenant_id::text, 0));
  SELECT coalesce(max(version), 0) + 1 INTO next_version
    FROM public.clinic_paper_formats WHERE tenant_id = p_tenant_id;
  UPDATE public.clinic_paper_formats SET is_current = false
    WHERE tenant_id = p_tenant_id AND is_current;
  RETURN QUERY
    INSERT INTO public.clinic_paper_formats (tenant_id, version, file_name, storage_path,
      area_left, area_top, area_width, area_height, is_current, uploaded_by_user_id)
    VALUES (p_tenant_id, next_version, p_file_name, p_storage_path,
      p_area_left, p_area_top, p_area_width, p_area_height, true, p_user_id)
    RETURNING *;
END $$;

-- Switches back to an earlier version.
CREATE OR REPLACE FUNCTION public.clinic_use_paper_format(p_tenant_id UUID, p_id UUID)
RETURNS SETOF public.clinic_paper_formats
LANGUAGE plpgsql SET search_path=''
AS $$
BEGIN
  PERFORM pg_advisory_xact_lock(hashtextextended('paper:' || p_tenant_id::text, 0));
  IF NOT EXISTS (SELECT 1 FROM public.clinic_paper_formats
                 WHERE tenant_id = p_tenant_id AND id = p_id) THEN
    RAISE EXCEPTION 'Paper not found' USING ERRCODE = 'P0002';
  END IF;
  UPDATE public.clinic_paper_formats SET is_current = false
    WHERE tenant_id = p_tenant_id AND is_current;
  RETURN QUERY
    UPDATE public.clinic_paper_formats SET is_current = true
    WHERE tenant_id = p_tenant_id AND id = p_id RETURNING *;
END $$;

REVOKE ALL ON FUNCTION public.clinic_add_paper_format(UUID,UUID,TEXT,TEXT,NUMERIC,NUMERIC,NUMERIC,NUMERIC)
  FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.clinic_use_paper_format(UUID,UUID) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_add_paper_format(UUID,UUID,TEXT,TEXT,NUMERIC,NUMERIC,NUMERIC,NUMERIC)
  TO service_role;
GRANT EXECUTE ON FUNCTION public.clinic_use_paper_format(UUID,UUID) TO service_role;
NOTIFY pgrst, 'reload schema';
COMMIT;
