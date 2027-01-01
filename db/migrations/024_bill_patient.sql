-- Bill Patient: consulting, procedure and medicine charges with a receipt. Run once after 023.
BEGIN;

CREATE TABLE IF NOT EXISTS public.clinic_bills (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
  patient_id UUID NOT NULL,
  bill_number VARCHAR(30) NOT NULL,
  consultation_charge NUMERIC(12,2) NOT NULL CHECK (consultation_charge >= 0),
  procedure_charge NUMERIC(12,2) NOT NULL CHECK (procedure_charge >= 0),
  medicine_charge NUMERIC(12,2) NOT NULL CHECK (medicine_charge >= 0),
  total_amount NUMERIC(12,2) GENERATED ALWAYS AS
    (consultation_charge + procedure_charge + medicine_charge) STORED,
  -- The same request sent twice makes one bill.
  creation_request_id UUID NOT NULL,
  billed_by_user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE RESTRICT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  FOREIGN KEY (tenant_id, patient_id) REFERENCES public.clinic_patients(tenant_id, id) ON DELETE RESTRICT,
  UNIQUE (tenant_id, bill_number),
  UNIQUE (tenant_id, creation_request_id),
  CHECK (consultation_charge + procedure_charge + medicine_charge > 0)
);
-- No direct access: the two functions below check the person first.
ALTER TABLE public.clinic_bills ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_bills FROM anon, authenticated;

-- What a receipt shows about one bill.
CREATE OR REPLACE FUNCTION public.clinic_bill_json(bill public.clinic_bills)
RETURNS JSONB LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT jsonb_build_object(
    'bill_number', bill.bill_number,
    'consultation', bill.consultation_charge,
    'procedure', bill.procedure_charge,
    'medicine', bill.medicine_charge,
    'total', bill.total_amount,
    'created_at', bill.created_at,
    'by', (SELECT u.full_name FROM public.auth_users u WHERE u.id = bill.billed_by_user_id));
$$;

-- A patient's bills, with what the receipt needs about the clinic and the patient.
CREATE OR REPLACE FUNCTION public.clinic_patient_bills(p_tenant_id UUID, p_patient_id UUID)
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
    'clinic', (
      SELECT jsonb_build_object('name', t.tenant_name, 'address', t.address, 'phone', t.phone_number)
      FROM public.saas_tenants t WHERE t.id = p_tenant_id),
    'bills', (
      SELECT coalesce(jsonb_agg(public.clinic_bill_json(b) ORDER BY b.created_at DESC), '[]'::jsonb)
      FROM (
        SELECT * FROM public.clinic_bills
        WHERE tenant_id = p_tenant_id AND patient_id = p_patient_id
        ORDER BY created_at DESC
        LIMIT 50
      ) AS b));
END $$;

-- Makes one bill with the next number of the day.
CREATE OR REPLACE FUNCTION public.clinic_create_bill(
  p_tenant_id UUID, p_patient_id UUID, p_request_id UUID,
  p_consultation NUMERIC, p_procedure NUMERIC, p_medicine NUMERIC
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  bill public.clinic_bills;
  today DATE := (now() AT TIME ZONE 'Asia/Kolkata')::date;
  sequence_number INTEGER;
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended('bill:' || p_tenant_id::text || p_request_id::text, 0));
  SELECT * INTO bill FROM public.clinic_bills
    WHERE tenant_id = p_tenant_id AND creation_request_id = p_request_id;
  IF FOUND THEN
    RETURN public.clinic_bill_json(bill);
  END IF;
  IF NOT EXISTS (SELECT 1 FROM public.clinic_patients WHERE tenant_id = p_tenant_id AND id = p_patient_id) THEN
    RAISE EXCEPTION 'Patient not found' USING ERRCODE = 'P0002';
  END IF;

  INSERT INTO public.clinic_daily_counters AS counter (tenant_id, counter_kind, counter_date, last_number)
  VALUES (p_tenant_id, 'bill', today, 1)
  ON CONFLICT (tenant_id, counter_kind, counter_date)
  DO UPDATE SET last_number = counter.last_number + 1
  RETURNING counter.last_number INTO sequence_number;

  INSERT INTO public.clinic_bills(tenant_id, patient_id, bill_number, consultation_charge,
    procedure_charge, medicine_charge, creation_request_id, billed_by_user_id)
  VALUES (p_tenant_id, p_patient_id,
    'BILL-' || to_char(today, 'YYYYMMDD') || '-' || lpad(sequence_number::text, 4, '0'),
    p_consultation, p_procedure, p_medicine, p_request_id, auth.uid())
  RETURNING * INTO bill;
  RETURN public.clinic_bill_json(bill);
END $$;

REVOKE ALL ON FUNCTION public.clinic_bill_json(public.clinic_bills) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.clinic_patient_bills(UUID, UUID) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.clinic_create_bill(UUID, UUID, UUID, NUMERIC, NUMERIC, NUMERIC) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_patient_bills(UUID, UUID) TO authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_create_bill(UUID, UUID, UUID, NUMERIC, NUMERIC, NUMERIC) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
