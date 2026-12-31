-- Near vision, pupillary distance (PD) and lens type on the prescription. Run once after 013.
BEGIN;

ALTER TABLE public.clinic_consultations
  ADD COLUMN IF NOT EXISTS near_od_sph TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS near_od_cyl TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS near_od_axis TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS near_os_sph TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS near_os_cyl TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS near_os_axis TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS pd_distance TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS pd_near TEXT NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS lens_type TEXT NOT NULL DEFAULT '';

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
    rx, advice,
    near_od_sph, near_od_cyl, near_od_axis, near_os_sph, near_os_cyl, near_os_axis,
    pd_distance, pd_near, lens_type,
    version, doctor_user_id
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
    coalesce(p_notes->>'near_od_sph',''),
    coalesce(p_notes->>'near_od_cyl',''),
    coalesce(p_notes->>'near_od_axis',''),
    coalesce(p_notes->>'near_os_sph',''),
    coalesce(p_notes->>'near_os_cyl',''),
    coalesce(p_notes->>'near_os_axis',''),
    coalesce(p_notes->>'pd_distance',''),
    coalesce(p_notes->>'pd_near',''),
    coalesce(p_notes->>'lens_type',''),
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
      near_od_sph = excluded.near_od_sph,
      near_od_cyl = excluded.near_od_cyl,
      near_od_axis = excluded.near_od_axis,
      near_os_sph = excluded.near_os_sph,
      near_os_cyl = excluded.near_os_cyl,
      near_os_axis = excluded.near_os_axis,
      pd_distance = excluded.pd_distance,
      pd_near = excluded.pd_near,
      lens_type = excluded.lens_type,
      version = excluded.version, doctor_user_id = excluded.doctor_user_id, updated_at = now();
  RETURN p_version + 1;
END $$;

NOTIFY pgrst, 'reload schema';
COMMIT;
