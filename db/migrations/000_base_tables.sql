-- The three tables everything else stands on: clinics, people, and who belongs to which clinic.
-- For a new Supabase project: run this first, then 001 onwards in number order.
-- A database that already has these tables is left exactly as it is.
BEGIN;

DO $$
BEGIN
  IF to_regclass('public.saas_tenants') IS NOT NULL THEN
    RAISE NOTICE 'The base tables exist already; nothing was changed.';
    RETURN;
  END IF;

  -- One row for each clinic. 002 and 003 add the logo, address and phone.
  CREATE TABLE public.saas_tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_name VARCHAR(150) NOT NULL CHECK (length(btrim(tenant_name)) > 0),
    tenant_slug VARCHAR(50) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
  );

  -- One row for each person. The password is in Supabase Auth, never here.
  CREATE TABLE public.auth_users (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    login_id VARCHAR(30) NOT NULL UNIQUE,
    full_name VARCHAR(150) NOT NULL CHECK (length(btrim(full_name)) > 0),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
  );

  -- Which clinic a person belongs to, and as what. 001 allows one clinic for each person.
  CREATE TABLE public.auth_memberships (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES public.saas_tenants(id) ON DELETE RESTRICT,
    user_id UUID NOT NULL REFERENCES public.auth_users(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('doctor', 'staff')),
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
  );

  -- Only the server reads and writes them, except that a person may read their own profile.
  ALTER TABLE public.saas_tenants ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.auth_users ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.auth_memberships ENABLE ROW LEVEL SECURITY;
  REVOKE ALL ON public.saas_tenants, public.auth_users, public.auth_memberships
    FROM PUBLIC, anon, authenticated;
  GRANT ALL ON public.saas_tenants, public.auth_users, public.auth_memberships TO service_role;
  GRANT SELECT ON public.auth_users TO authenticated;
  CREATE POLICY auth_users_own_profile ON public.auth_users
    FOR SELECT TO authenticated USING (id = auth.uid());
END $$;

NOTIFY pgrst, 'reload schema';
COMMIT;
