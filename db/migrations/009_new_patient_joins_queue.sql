-- A newly registered patient is added to today's queue. Run once after 006 and 008.
-- Patients registered earlier are not added.
BEGIN;

-- Runs after a patient row is inserted, inside the same transaction.
-- If the queue step fails, the patient is not saved either.
CREATE OR REPLACE FUNCTION public.clinic_queue_new_patient()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=''
AS $$
BEGIN
  -- Reuses the function behind "Create visit": it gives the next queue number of the day.
  PERFORM public.clinic_create_visit(NEW.tenant_id, NEW.id, 'new', gen_random_uuid());
  RETURN NEW;
END $$;
REVOKE ALL ON FUNCTION public.clinic_queue_new_patient() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS clinic_patients_join_queue ON public.clinic_patients;
CREATE TRIGGER clinic_patients_join_queue AFTER INSERT ON public.clinic_patients
  FOR EACH ROW EXECUTE FUNCTION public.clinic_queue_new_patient();

COMMIT;
