-- A doctor who forgot the password can use a recovery code. Run once after 027.
BEGIN;

-- Only the hash of the code is kept. No browser can read this table; the server does.
CREATE TABLE IF NOT EXISTS public.clinic_recovery_codes (
  user_id UUID PRIMARY KEY REFERENCES public.auth_users(id) ON DELETE CASCADE,
  code_hash CHAR(64) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE public.clinic_recovery_codes ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.clinic_recovery_codes FROM PUBLIC, anon, authenticated;
GRANT ALL ON public.clinic_recovery_codes TO service_role;
NOTIFY pgrst, 'reload schema';
COMMIT;
