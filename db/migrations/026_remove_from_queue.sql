-- Staff take a patient out of today's queue (added by mistake). Run once after 025.
BEGIN;

-- Only a waiting patient, and only while nothing was done for this visit. The entry is not
-- erased: it is marked cancelled, with who did it and when.
CREATE OR REPLACE FUNCTION public.clinic_remove_from_queue(
  p_tenant_id UUID, p_queue_id UUID, p_expected_version BIGINT
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  q public.clinic_queue_entries;
  v public.clinic_visits;
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO q FROM public.clinic_queue_entries
    WHERE tenant_id = p_tenant_id AND id = p_queue_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Queue entry not found' USING ERRCODE = 'P0002';
  END IF;
  -- The same request sent twice is not an error.
  IF q.status = 'cancelled' THEN
    RETURN public.clinic_visit_result(q.visit_id, false);
  END IF;
  IF q.queue_date <> (now() AT TIME ZONE 'Asia/Kolkata')::date
     OR p_expected_version IS NULL OR q.version <> p_expected_version THEN
    RAISE EXCEPTION 'The queue changed' USING ERRCODE = 'P0003';
  END IF;
  IF q.status <> 'waiting' THEN
    RAISE EXCEPTION 'Only a waiting patient can be removed' USING ERRCODE = 'P0001';
  END IF;
  -- Locked, so that the doctor cannot save a workup while this runs.
  SELECT * INTO v FROM public.clinic_visits
    WHERE tenant_id = p_tenant_id AND id = q.visit_id FOR UPDATE;
  IF EXISTS (SELECT 1 FROM public.clinic_consultations
             WHERE tenant_id = p_tenant_id AND visit_id = v.id) THEN
    RAISE EXCEPTION 'The workup is already saved' USING ERRCODE = 'P0001';
  END IF;
  IF EXISTS (SELECT 1 FROM public.clinic_dispensings
             WHERE tenant_id = p_tenant_id AND visit_id = v.id) THEN
    RAISE EXCEPTION 'Medicine is already dispensed' USING ERRCODE = 'P0001';
  END IF;
  -- Bills belong to the patient: one made since this visit began is a bill of this visit.
  IF EXISTS (SELECT 1 FROM public.clinic_bills
             WHERE tenant_id = p_tenant_id AND patient_id = v.patient_id
               AND created_at >= v.created_at AND deleted_at IS NULL) THEN
    RAISE EXCEPTION 'A bill is already made' USING ERRCODE = 'P0001';
  END IF;

  UPDATE public.clinic_visits
    SET status = 'cancelled', version = version + 1,
        updated_at = statement_timestamp(), updated_by_user_id = auth.uid()
    WHERE tenant_id = p_tenant_id AND id = v.id;
  UPDATE public.clinic_queue_entries
    SET status = 'cancelled', version = version + 1,
        updated_at = statement_timestamp(), updated_by_user_id = auth.uid()
    WHERE tenant_id = p_tenant_id AND id = q.id;
  RETURN public.clinic_visit_result(v.id, false);
END $$;

REVOKE ALL ON FUNCTION public.clinic_remove_from_queue(UUID, UUID, BIGINT) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_remove_from_queue(UUID, UUID, BIGINT) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
