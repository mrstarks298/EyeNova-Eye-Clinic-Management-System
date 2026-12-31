-- The doctor reads what was written at a patient's earlier visits. Run once after 018.
BEGIN;

-- The earlier visits of the patient of this visit that have saved notes, newest first.
CREATE OR REPLACE FUNCTION public.clinic_previous_consultations(p_tenant_id UUID, p_visit_id UUID)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  this_visit public.clinic_visits;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO this_visit FROM public.clinic_visits
    WHERE tenant_id = p_tenant_id AND id = p_visit_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Visit not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN (
    SELECT coalesce(jsonb_agg(row ORDER BY row->>'visit_date' DESC), '[]'::jsonb)
    FROM (
      SELECT jsonb_build_object(
        'visit_date', v.visit_date, 'visit_type', v.visit_type, 'notes', to_jsonb(c)) AS row
      FROM public.clinic_visits v
      JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
      WHERE v.tenant_id = p_tenant_id AND v.patient_id = this_visit.patient_id
        AND v.visit_date < this_visit.visit_date AND v.status <> 'cancelled'
      ORDER BY v.visit_date DESC
      LIMIT 20
    ) AS earlier
  );
END $$;

REVOKE ALL ON FUNCTION public.clinic_previous_consultations(UUID, UUID) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_previous_consultations(UUID, UUID) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
