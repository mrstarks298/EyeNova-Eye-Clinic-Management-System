-- Additive and rerunnable. Run in the project's Supabase SQL Editor.
-- Existing clinics remain valid; registration fills these optional contact fields.
BEGIN;
ALTER TABLE public.saas_tenants
    ADD COLUMN IF NOT EXISTS address VARCHAR(1000),
    ADD COLUMN IF NOT EXISTS phone_number VARCHAR(25);
NOTIFY pgrst, 'reload schema';
COMMIT;
