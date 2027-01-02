-- A wrong bill can be corrected or deleted, and a record is kept. Run once after 024.
BEGIN;

-- edits: one entry per correction, with the amounts before it. A deleted bill is only marked.
ALTER TABLE public.clinic_bills
  ADD COLUMN IF NOT EXISTS edits JSONB NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS deleted_by_user_id UUID REFERENCES public.auth_users(id) ON DELETE RESTRICT;

-- As in 024, now with the corrections and the deletion. version = number of corrections.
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
    'by', (SELECT u.full_name FROM public.auth_users u WHERE u.id = bill.billed_by_user_id),
    'version', jsonb_array_length(bill.edits),
    'edits', bill.edits,
    'deleted_at', bill.deleted_at,
    'deleted_by', (SELECT u.full_name FROM public.auth_users u WHERE u.id = bill.deleted_by_user_id));
$$;

-- Finds one bill of the clinic for a change, and locks it.
CREATE OR REPLACE FUNCTION public.clinic_bill_to_change(
  p_tenant_id UUID, p_bill_number TEXT, p_version INTEGER
) RETURNS public.clinic_bills LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  bill public.clinic_bills;
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  SELECT * INTO bill FROM public.clinic_bills
    WHERE tenant_id = p_tenant_id AND bill_number = p_bill_number FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'Bill not found' USING ERRCODE = 'P0002';
  END IF;
  -- Someone else corrected or deleted it since it was shown.
  IF bill.deleted_at IS NOT NULL OR p_version IS NULL
     OR jsonb_array_length(bill.edits) <> p_version THEN
    RAISE EXCEPTION 'The bill changed' USING ERRCODE = 'P0003';
  END IF;
  RETURN bill;
END $$;

CREATE OR REPLACE FUNCTION public.clinic_correct_bill(
  p_tenant_id UUID, p_bill_number TEXT, p_version INTEGER,
  p_consultation NUMERIC, p_procedure NUMERIC, p_medicine NUMERIC
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  bill public.clinic_bills;
BEGIN
  bill := public.clinic_bill_to_change(p_tenant_id, p_bill_number, p_version);
  UPDATE public.clinic_bills SET
      consultation_charge = p_consultation,
      procedure_charge = p_procedure,
      medicine_charge = p_medicine,
      edits = edits || jsonb_build_array(jsonb_build_object(
        'at', now(),
        'by', (SELECT u.full_name FROM public.auth_users u WHERE u.id = auth.uid()),
        'by_user_id', auth.uid(),
        'consultation', bill.consultation_charge,
        'procedure', bill.procedure_charge,
        'medicine', bill.medicine_charge,
        'total', bill.total_amount))
    WHERE id = bill.id
    RETURNING * INTO bill;
  RETURN public.clinic_bill_json(bill);
END $$;

CREATE OR REPLACE FUNCTION public.clinic_delete_bill(
  p_tenant_id UUID, p_bill_number TEXT, p_version INTEGER
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  bill public.clinic_bills;
BEGIN
  bill := public.clinic_bill_to_change(p_tenant_id, p_bill_number, p_version);
  UPDATE public.clinic_bills SET deleted_at = now(), deleted_by_user_id = auth.uid()
    WHERE id = bill.id
    RETURNING * INTO bill;
  RETURN public.clinic_bill_json(bill);
END $$;

REVOKE ALL ON FUNCTION public.clinic_bill_to_change(UUID, TEXT, INTEGER) FROM PUBLIC, anon, authenticated;
REVOKE ALL ON FUNCTION public.clinic_correct_bill(UUID, TEXT, INTEGER, NUMERIC, NUMERIC, NUMERIC) FROM PUBLIC, anon;
REVOKE ALL ON FUNCTION public.clinic_delete_bill(UUID, TEXT, INTEGER) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.clinic_correct_bill(UUID, TEXT, INTEGER, NUMERIC, NUMERIC, NUMERIC) TO authenticated;
GRANT EXECUTE ON FUNCTION public.clinic_delete_bill(UUID, TEXT, INTEGER) TO authenticated;
NOTIFY pgrst, 'reload schema';
COMMIT;
