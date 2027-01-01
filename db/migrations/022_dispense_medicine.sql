-- Dispense medicine: what the staff gave from a saved prescription. Run once after 021.
BEGIN;

CREATE TABLE IF NOT EXISTS public.clinic_dispensings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  visit_id UUID NOT NULL,
  medicine TEXT NOT NULL CHECK (btrim(medicine) <> ''),
  dose TEXT NOT NULL DEFAULT '',
  quantity INTEGER NOT NULL CHECK (quantity BETWEEN 1 AND 9999),
  dispensed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  dispensed_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
  FOREIGN KEY (tenant_id, visit_id) REFERENCES public.clinic_visits(tenant_id, id) ON DELETE RESTRICT,
  -- A prescription line is given once; a request sent twice cannot record twice.
  UNIQUE (tenant_id, visit_id, medicine, dose)
);
-- No direct access: the two functions below check the person first.
ALTER TABLE public.clinic_dispensings ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_dispensings FROM anon, authenticated;

-- A patient's saved prescriptions (the Rx box only, not the doctor's other notes) and what was given.
CREATE OR REPLACE FUNCTION public.clinic_dispensing_record(p_tenant_id UUID, p_patient_id UUID)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  patient JSONB;
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  SELECT jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')))
    INTO patient FROM public.clinic_patients p
    WHERE p.tenant_id = p_tenant_id AND p.id = p_patient_id;
  IF patient IS NULL THEN
    RAISE EXCEPTION 'Patient not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN jsonb_build_object(
    'patient', patient,
    'prescriptions', (
      SELECT coalesce(jsonb_agg(row.item), '[]'::jsonb) FROM (
        SELECT jsonb_build_object('visit_id', v.id, 'visit_date', v.visit_date, 'rx', c.rx) AS item
        FROM public.clinic_visits v
        JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
        WHERE v.tenant_id = p_tenant_id AND v.patient_id = p_patient_id
          AND v.status <> 'cancelled' AND btrim(c.rx) <> ''
        ORDER BY v.visit_date DESC, v.created_at DESC
        LIMIT 20
      ) AS row),
    'dispensed', (
      SELECT coalesce(jsonb_agg(row.item), '[]'::jsonb) FROM (
        SELECT jsonb_build_object(
          'visit_id', d.visit_id, 'medicine', d.medicine, 'dose', d.dose, 'quantity', d.quantity,
          'dispensed_at', d.dispensed_at, 'by', u.full_name) AS item
        FROM public.clinic_dispensings d
        JOIN public.clinic_visits v ON v.tenant_id = d.tenant_id AND v.id = d.visit_id
        JOIN public.auth_users u ON u.id = d.dispensed_by_user_id
        WHERE d.tenant_id = p_tenant_id AND v.patient_id = p_patient_id
        ORDER BY d.dispensed_at DESC
        LIMIT 200
      ) AS row));
END $$;

-- Records the ticked medicines of one prescription: all of them, or none.
CREATE OR REPLACE FUNCTION public.clinic_dispense(p_tenant_id UUID, p_visit_id UUID, p_items JSONB)
RETURNS INTEGER LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  prescription TEXT;
  item JSONB;
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  SELECT c.rx INTO prescription
    FROM public.clinic_consultations c
    JOIN public.clinic_visits v ON v.tenant_id = c.tenant_id AND v.id = c.visit_id
    WHERE c.tenant_id = p_tenant_id AND c.visit_id = p_visit_id AND v.status <> 'cancelled';
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Prescription not found' USING ERRCODE = 'P0002';
  END IF;
  IF jsonb_typeof(p_items) IS DISTINCT FROM 'array' OR jsonb_array_length(p_items) NOT BETWEEN 1 AND 50 THEN
    RAISE EXCEPTION 'Choose the medicines' USING ERRCODE = '22023';
  END IF;
  FOR item IN SELECT * FROM jsonb_array_elements(p_items) LOOP
    -- Only what the doctor wrote in the Rx box can be given.
    IF coalesce(btrim(item->>'medicine'), '') = '' OR position(item->>'medicine' IN prescription) = 0 THEN
      RAISE EXCEPTION 'This medicine is not on the prescription' USING ERRCODE = '22023';
    END IF;
    INSERT INTO public.clinic_dispensings(tenant_id, visit_id, medicine, dose, quantity, dispensed_by_user_id)
    VALUES (p_tenant_id, p_visit_id, item->>'medicine', coalesce(item->>'dose', ''),
            (item->>'quantity')::int, auth.uid());
  END LOOP;
  RETURN jsonb_array_length(p_items);
END $$;

REVOKE ALL ON FUNCTION public.clinic_dispensing_record(UUID, UUID) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.clinic_dispense(UUID, UUID, JSONB) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_dispensing_record(UUID, UUID) TO authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_dispense(UUID, UUID, JSONB) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
