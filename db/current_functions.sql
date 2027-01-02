-- READ ONLY REFERENCE: do not run this file. To change the database, add a migration.
-- Built by db/build_current_functions.py from db/migrations.

-- ===== clinic_add_paper_format  (from migrations/010_prescription_paper.sql) =====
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

-- ===== clinic_add_rule_file  (from migrations/018_rule_files.sql) =====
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

-- ===== clinic_bill_json  (from migrations/025_correct_and_delete_bills.sql) =====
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

-- ===== clinic_bill_rows  (from migrations/027_records_and_reports.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_bill_rows(
  p_tenant_id UUID, p_from DATE, p_to DATE, p_patient_id UUID
) RETURNS JSONB LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.at), '[]'::jsonb) FROM (
    SELECT b.created_at AS at, public.clinic_bill_json(b) || jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, ''))) AS item
    FROM public.clinic_bills b
    JOIN public.clinic_patients p ON p.tenant_id = b.tenant_id AND p.id = b.patient_id
    WHERE b.tenant_id = p_tenant_id
      AND (p_patient_id IS NULL OR b.patient_id = p_patient_id)
      AND (p_from IS NULL OR public.clinic_day(b.created_at) >= p_from)
      AND (p_to IS NULL OR public.clinic_day(b.created_at) <= p_to)
  ) AS row;
$$;

-- ===== clinic_bill_to_change  (from migrations/025_correct_and_delete_bills.sql) =====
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

-- ===== clinic_can_manage_patients  (from migrations/004_clinic_patients.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_can_manage_patients(p_tenant_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
 SELECT EXISTS (
  SELECT 1 FROM public.auth_memberships m
  JOIN public.auth_users u ON u.id=m.user_id
  JOIN public.saas_tenants t ON t.id=m.tenant_id
  WHERE m.user_id=auth.uid() AND m.tenant_id=p_tenant_id
    AND m.role='staff' AND m.is_active AND u.is_active AND t.is_active
    AND (SELECT count(*) FROM public.auth_memberships all_m WHERE all_m.user_id=auth.uid())=1
 );
$$;

-- ===== clinic_can_manage_visits  (from migrations/006_clinic_visits_and_queue.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_can_manage_visits(p_tenant_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$ SELECT public.clinic_can_manage_patients(p_tenant_id); $$;

-- ===== clinic_correct_bill  (from migrations/025_correct_and_delete_bills.sql) =====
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

-- ===== clinic_create_bill  (from migrations/024_bill_patient.sql) =====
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

-- ===== clinic_create_visit  (from migrations/021_more_than_one_visit_a_day.sql) =====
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
 SELECT * INTO v FROM public.clinic_visits WHERE tenant_id=p_tenant_id AND patient_id=p_patient_id AND visit_date=day AND status NOT IN ('cancelled','completed');
 IF FOUND THEN RETURN public.clinic_visit_result(v.id,false); END IF;
 INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,creation_request_id,created_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,p_patient_id,day,p_visit_type,p_creation_request_id,auth.uid(),auth.uid()) RETURNING * INTO v;
 SELECT coalesce(max(queue_number),0)+1 INTO number FROM public.clinic_queue_entries WHERE tenant_id=p_tenant_id AND queue_date=day;
 INSERT INTO public.clinic_queue_entries(tenant_id,visit_id,queue_date,queue_number,added_by_user_id,updated_by_user_id)
 VALUES(p_tenant_id,v.id,day,number,auth.uid(),auth.uid());
 RETURN public.clinic_visit_result(v.id,true);
END $$;

-- ===== clinic_daily_report  (from migrations/027_records_and_reports.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_daily_report(p_tenant_id UUID, p_date DATE)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  IF NOT public.clinic_can_manage_visits(p_tenant_id) THEN
    RAISE EXCEPTION 'Staff access denied' USING ERRCODE = '42501';
  END IF;
  RETURN jsonb_build_object(
    'dispensed', public.clinic_dispensed_rows(p_tenant_id, p_date, p_date, NULL),
    'bills', public.clinic_bill_rows(p_tenant_id, p_date, p_date, NULL));
END $$;

-- ===== clinic_day  (from migrations/027_records_and_reports.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_day(p_moment TIMESTAMPTZ)
RETURNS DATE LANGUAGE sql STABLE SET search_path=''
AS $$ SELECT (p_moment AT TIME ZONE 'Asia/Kolkata')::date; $$;

-- ===== clinic_delete_bill  (from migrations/025_correct_and_delete_bills.sql) =====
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

-- ===== clinic_dispense  (from migrations/022_dispense_medicine.sql) =====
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

-- ===== clinic_dispensed_rows  (from migrations/027_records_and_reports.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_dispensed_rows(
  p_tenant_id UUID, p_from DATE, p_to DATE, p_patient_id UUID
) RETURNS JSONB LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.at), '[]'::jsonb) FROM (
    SELECT d.dispensed_at AS at, jsonb_build_object(
      'at', d.dispensed_at,
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'visit_id', d.visit_id, 'medicine', d.medicine, 'dose', d.dose, 'quantity', d.quantity,
      'by', u.full_name) AS item
    FROM public.clinic_dispensings d
    JOIN public.clinic_visits v ON v.tenant_id = d.tenant_id AND v.id = d.visit_id
    JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
    JOIN public.auth_users u ON u.id = d.dispensed_by_user_id
    WHERE d.tenant_id = p_tenant_id
      AND (p_patient_id IS NULL OR v.patient_id = p_patient_id)
      AND (p_from IS NULL OR public.clinic_day(d.dispensed_at) >= p_from)
      AND (p_to IS NULL OR public.clinic_day(d.dispensed_at) <= p_to)
  ) AS row;
$$;

-- ===== clinic_dispensing_record  (from migrations/022_dispense_medicine.sql) =====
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

-- ===== clinic_doctor_find_patients  (from migrations/027_records_and_reports.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_doctor_find_patients(p_tenant_id UUID, p_text TEXT)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  -- % and _ are searched as ordinary characters.
  wanted TEXT := '%' || replace(replace(replace(btrim(p_text), '\', '\\'), '%', '\%'), '_', '\_') || '%';
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  IF length(btrim(coalesce(p_text, ''))) < 2 THEN
    RETURN '[]'::jsonb;
  END IF;
  RETURN (
    SELECT coalesce(jsonb_agg(row.item ORDER BY row.at DESC), '[]'::jsonb) FROM (
      SELECT p.created_at AS at, jsonb_build_object(
        'id', p.id, 'patient_number', p.patient_number,
        'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
        'village', p.village, 'phone_number', p.phone_number) AS item
      FROM public.clinic_patients p
      WHERE p.tenant_id = p_tenant_id
        AND (p.search_name ILIKE wanted OR p.village ILIKE wanted
             OR p.phone_number ILIKE wanted OR p.patient_number ILIKE wanted)
      ORDER BY p.created_at DESC
      LIMIT 25
    ) AS row);
END $$;

-- ===== clinic_get_phrases  (from migrations/029_clinic_phrases.sql) =====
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

-- ===== clinic_is_doctor  (from migrations/012_prescription_notes.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_is_doctor(p_tenant_id UUID)
RETURNS BOOLEAN LANGUAGE sql STABLE SECURITY DEFINER SET search_path=''
AS $$
  SELECT EXISTS (
    SELECT 1 FROM public.auth_memberships m
    JOIN public.auth_users u ON u.id = m.user_id
    JOIN public.saas_tenants t ON t.id = m.tenant_id
    WHERE m.user_id = auth.uid() AND m.tenant_id = p_tenant_id AND m.role = 'doctor'
      AND m.is_active AND u.is_active AND t.is_active
  );
$$;

-- ===== clinic_open_consultation  (from migrations/012_prescription_notes.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_open_consultation(p_tenant_id UUID, p_visit_id UUID)
RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  result JSONB;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  SELECT jsonb_build_object(
    'patient', jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'age', coalesce(
        extract(year FROM age(p.date_of_birth))::int,
        extract(year FROM now() AT TIME ZONE 'Asia/Kolkata')::int - p.estimated_birth_year),
      'gender', p.gender, 'village', p.village),
    'visit_date', v.visit_date,
    'notes', to_jsonb(c))
  INTO result
  FROM public.clinic_visits v
  JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
  LEFT JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
  WHERE v.tenant_id = p_tenant_id AND v.id = p_visit_id AND v.status <> 'cancelled';
  IF result IS NULL THEN
    RAISE EXCEPTION 'Visit not found' USING ERRCODE = 'P0002';
  END IF;
  RETURN result;
END $$;

-- ===== clinic_patient_audit  (from migrations/004_clinic_patients.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_patient_audit()
RETURNS trigger LANGUAGE plpgsql SET search_path=''
AS $$ BEGIN
 IF NOT public.clinic_can_manage_patients(NEW.tenant_id) THEN
   RAISE EXCEPTION 'Patient access denied' USING ERRCODE='42501';
 END IF;
 IF TG_OP='INSERT' THEN
   NEW.created_by_user_id:=auth.uid(); NEW.updated_by_user_id:=auth.uid();
   NEW.created_at:=statement_timestamp(); NEW.updated_at:=NEW.created_at; NEW.version:=1;
 ELSE
   IF ROW(NEW.id,NEW.tenant_id,NEW.patient_number,NEW.registration_request_id,NEW.created_by_user_id,NEW.created_at)
      IS DISTINCT FROM ROW(OLD.id,OLD.tenant_id,OLD.patient_number,OLD.registration_request_id,OLD.created_by_user_id,OLD.created_at) THEN
     RAISE EXCEPTION 'Patient identity is immutable' USING ERRCODE='42501';
   END IF;
   NEW.updated_by_user_id:=auth.uid(); NEW.updated_at:=statement_timestamp(); NEW.version:=OLD.version+1;
 END IF;
 RETURN NEW;
END $$;

-- ===== clinic_patient_bills  (from migrations/024_bill_patient.sql) =====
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

-- ===== clinic_previous_consultations  (from migrations/021_more_than_one_visit_a_day.sql) =====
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
    SELECT coalesce(jsonb_agg(row ORDER BY row->>'visit_date' DESC, row->>'created_at' DESC), '[]'::jsonb)
    FROM (
      SELECT jsonb_build_object(
        'visit_date', v.visit_date, 'visit_type', v.visit_type, 'notes', to_jsonb(c),
        'created_at', v.created_at) AS row
      FROM public.clinic_visits v
      JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
      WHERE v.tenant_id = p_tenant_id AND v.patient_id = this_visit.patient_id
        AND v.status <> 'cancelled'
        AND (v.visit_date, v.created_at) < (this_visit.visit_date, this_visit.created_at)
      ORDER BY v.visit_date DESC, v.created_at DESC
      LIMIT 20
    ) AS earlier
  );
END $$;

-- ===== clinic_queue_new_patient  (from migrations/009_new_patient_joins_queue.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_queue_new_patient()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  -- Reuses the function behind "Create visit": it gives the next queue number of the day.
  PERFORM public.clinic_create_visit(NEW.tenant_id, NEW.id, 'new', gen_random_uuid());
  RETURN NEW;
END $$;

-- ===== clinic_records  (from migrations/027_records_and_reports.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_records(
  p_tenant_id UUID, p_from DATE DEFAULT NULL, p_to DATE DEFAULT NULL,
  p_patient_id UUID DEFAULT NULL
) RETURNS JSONB LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  visits JSONB;
  dispensed JSONB;
  bills JSONB;
  patients JSONB;
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.day, row.at), '[]'::jsonb) INTO visits FROM (
    SELECT v.visit_date AS day, v.created_at AS at, jsonb_build_object(
      'visit_id', v.id, 'visit_date', v.visit_date, 'visit_type', v.visit_type,
      'status', v.status,
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'doctor', u.full_name,
      -- Empty when no workup was saved.
      'notes', to_jsonb(c) - 'id' - 'tenant_id' - 'visit_id' - 'doctor_user_id') AS item
    FROM public.clinic_visits v
    JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
    LEFT JOIN public.clinic_consultations c ON c.tenant_id = v.tenant_id AND c.visit_id = v.id
    LEFT JOIN public.auth_users u ON u.id = c.doctor_user_id
    WHERE v.tenant_id = p_tenant_id AND v.status <> 'cancelled'
      AND (p_patient_id IS NULL OR v.patient_id = p_patient_id)
      AND (p_from IS NULL OR v.visit_date >= p_from)
      AND (p_to IS NULL OR v.visit_date <= p_to)
  ) AS row;
  dispensed := public.clinic_dispensed_rows(p_tenant_id, p_from, p_to, p_patient_id);
  bills := public.clinic_bill_rows(p_tenant_id, p_from, p_to, p_patient_id);
  -- Patients registered in the period, and everyone who appears in it.
  SELECT coalesce(jsonb_agg(row.item ORDER BY row.at), '[]'::jsonb) INTO patients FROM (
    SELECT p.created_at AS at, jsonb_build_object(
      'patient_number', p.patient_number,
      'name', btrim(p.first_name || ' ' || coalesce(p.surname, '')),
      'gender', p.gender, 'date_of_birth', p.date_of_birth,
      'estimated_birth_year', p.estimated_birth_year,
      'phone_number', p.phone_number, 'village', p.village, 'address', p.address,
      'aadhaar_last4', p.aadhaar_last4, 'registered_at', p.created_at,
      'registered_on', public.clinic_day(p.created_at)) AS item
    FROM public.clinic_patients p
    WHERE p.tenant_id = p_tenant_id
      AND (p_patient_id IS NULL OR p.id = p_patient_id)
      AND (p_patient_id IS NOT NULL
        OR ((p_from IS NULL OR public.clinic_day(p.created_at) >= p_from)
            AND (p_to IS NULL OR public.clinic_day(p.created_at) <= p_to))
        OR p.patient_number IN (
          SELECT x->>'patient_number' FROM jsonb_array_elements(visits || dispensed || bills) x))
  ) AS row;
  RETURN jsonb_build_object(
    'patients', patients, 'visits', visits, 'dispensed', dispensed, 'bills', bills);
END $$;

-- ===== clinic_register_patient  (from migrations/020_remove_unused_columns.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_register_patient(
  p_tenant_id UUID,
  p_registration_request_id UUID,
  p_first_name TEXT,
  p_surname TEXT,
  p_date_of_birth DATE,
  p_estimated_birth_year INTEGER,
  p_phone_number TEXT,
  p_address TEXT,
  p_village TEXT,
  p_gender TEXT DEFAULT NULL,
  p_allow_possible_duplicate BOOLEAN DEFAULT false,
  p_aadhaar_last4 TEXT DEFAULT NULL
) RETURNS SETOF public.clinic_patients
LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
DECLARE
  existing public.clinic_patients;
  today DATE := (now() AT TIME ZONE 'Asia/Kolkata')::date;
  sequence_number INTEGER;
BEGIN
  IF NOT public.clinic_can_manage_patients(p_tenant_id) THEN
    RAISE EXCEPTION 'Patient access denied' USING ERRCODE='42501';
  END IF;

  -- The same save sent twice returns the patient created the first time.
  PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || p_registration_request_id::text,0));
  SELECT * INTO existing FROM public.clinic_patients
    WHERE tenant_id=p_tenant_id AND registration_request_id=p_registration_request_id;
  IF FOUND THEN
    RETURN NEXT existing;
    RETURN;
  END IF;

  -- Only one staff member at a time can save the same full name.
  PERFORM pg_advisory_xact_lock(hashtextextended(p_tenant_id::text || lower(btrim(p_first_name))
    || '|' || lower(btrim(coalesce(p_surname,''))),0));
  IF NOT coalesce(p_allow_possible_duplicate,false) AND EXISTS (
    SELECT 1 FROM public.clinic_patients
    WHERE tenant_id=p_tenant_id
      AND lower(btrim(first_name))=lower(btrim(p_first_name))
      AND lower(btrim(coalesce(surname,'')))=lower(btrim(coalesce(p_surname,'')))
      AND ((date_of_birth IS NOT DISTINCT FROM p_date_of_birth
            AND estimated_birth_year IS NOT DISTINCT FROM p_estimated_birth_year)
           OR (nullif(p_phone_number,'') IS NOT NULL AND phone_number=p_phone_number))
  ) THEN
    RAISE EXCEPTION 'Possible duplicate patient' USING ERRCODE='P0002';
  END IF;

  -- Patient number: date (ddmmyyyy) and the day's sequence, for example 3012202601.
  INSERT INTO public.clinic_daily_counters AS counter (tenant_id,counter_kind,counter_date,last_number)
  VALUES (p_tenant_id,'patient',today,1)
  ON CONFLICT (tenant_id,counter_kind,counter_date)
  DO UPDATE SET last_number=counter.last_number+1
  RETURNING counter.last_number INTO sequence_number;

  INSERT INTO public.clinic_patients(tenant_id,registration_request_id,patient_number,first_name,surname,
    date_of_birth,estimated_birth_year,phone_number,address,village,gender,aadhaar_last4,
    created_by_user_id,updated_by_user_id)
  VALUES(p_tenant_id,p_registration_request_id,
    to_char(today,'DDMMYYYY') || CASE WHEN sequence_number<10 THEN '0' ELSE '' END || sequence_number,
    btrim(p_first_name),nullif(btrim(p_surname),''),p_date_of_birth,p_estimated_birth_year,
    nullif(p_phone_number,''),nullif(btrim(p_address),''),btrim(p_village),nullif(p_gender,''),
    p_aadhaar_last4,auth.uid(),auth.uid())
  RETURNING * INTO existing;
  RETURN NEXT existing;
END $$;

-- ===== clinic_remove_from_queue  (from migrations/026_remove_from_queue.sql) =====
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

-- ===== clinic_save_consultation  (from migrations/020_remove_unused_columns.sql) =====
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
    rx, advice, version, doctor_user_id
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
      version = excluded.version, doctor_user_id = excluded.doctor_user_id, updated_at = now();
  RETURN p_version + 1;
END $$;

-- ===== clinic_save_phrases  (from migrations/029_clinic_phrases.sql) =====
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

-- ===== clinic_set_queue_status  (from migrations/015_doctor_queue_actions.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_set_queue_status(p_tenant_id UUID,p_queue_id UUID,p_status TEXT,p_expected_version BIGINT)
RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$ DECLARE q public.clinic_queue_entries; next_visit_status TEXT; BEGIN
 IF NOT public.clinic_is_doctor(p_tenant_id) THEN RAISE EXCEPTION 'Queue access denied' USING ERRCODE='42501'; END IF;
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

-- ===== clinic_todays_opd  (from migrations/023_day_wise_list.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_todays_opd(p_tenant_id UUID, p_date DATE DEFAULT NULL)
RETURNS TABLE (
  visit_id UUID, queue_number INTEGER, patient_number VARCHAR, patient_name TEXT,
  visit_type VARCHAR, status VARCHAR, added_at TIMESTAMPTZ,
  queue_id UUID, queue_version BIGINT
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  IF NOT public.clinic_is_doctor(p_tenant_id) THEN
    RAISE EXCEPTION 'Doctor access denied' USING ERRCODE = '42501';
  END IF;
  RETURN QUERY
    SELECT v.id, q.queue_number, p.patient_number,
           btrim(p.first_name || ' ' || coalesce(p.surname, '')),
           v.visit_type, q.status, q.added_at, q.id, q.version
    FROM public.clinic_queue_entries q
    JOIN public.clinic_visits v ON v.tenant_id = q.tenant_id AND v.id = q.visit_id
    JOIN public.clinic_patients p ON p.tenant_id = v.tenant_id AND p.id = v.patient_id
    WHERE q.tenant_id = p_tenant_id
      AND q.queue_date = coalesce(p_date, (now() AT TIME ZONE 'Asia/Kolkata')::date)
      AND q.status <> 'cancelled'
    ORDER BY q.queue_number
    LIMIT 500;
END $$;

-- ===== clinic_use_paper_format  (from migrations/010_prescription_paper.sql) =====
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

-- ===== clinic_use_rule_file  (from migrations/018_rule_files.sql) =====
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

-- ===== clinic_visit_result  (from migrations/006_clinic_visits_and_queue.sql) =====
CREATE OR REPLACE FUNCTION public.clinic_visit_result(p_visit_id UUID,p_created BOOLEAN)
RETURNS JSONB LANGUAGE sql SET search_path=''
AS $$ SELECT jsonb_build_object(
 'created',p_created,
 'visit',jsonb_build_object('id',v.id,'patient_id',v.patient_id,'visit_date',v.visit_date,'visit_type',v.visit_type,'status',v.status,'version',v.version),
 'queue_entry',jsonb_build_object('id',q.id,'queue_date',q.queue_date,'queue_number',q.queue_number,'status',q.status,'version',q.version)
 ) FROM public.clinic_visits v JOIN public.clinic_queue_entries q ON q.tenant_id=v.tenant_id AND q.visit_id=v.id WHERE v.id=p_visit_id;
$$;
