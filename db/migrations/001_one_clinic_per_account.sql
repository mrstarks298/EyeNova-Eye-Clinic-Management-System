-- Apply once through the Supabase SQL Editor after reviewing existing data.
-- Re-running is safe. This script never deletes or reassigns an account.
BEGIN;

-- Keep the preflight and new uniqueness rule consistent with concurrent writes.
LOCK TABLE public.auth_memberships IN SHARE ROW EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (
        SELECT user_id
        FROM public.auth_memberships
        GROUP BY user_id
        HAVING COUNT(*) > 1
    ) THEN
        RAISE EXCEPTION 'Some accounts have multiple memberships. Review and resolve them before applying the one-clinic rule; no records were changed.';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conrelid = 'public.auth_memberships'::regclass
          AND contype = 'u'
          AND conkey = ARRAY[
              (SELECT attnum FROM pg_attribute
               WHERE attrelid = 'public.auth_memberships'::regclass
                 AND attname = 'user_id' AND NOT attisdropped)
          ]::smallint[]
    ) THEN
        ALTER TABLE public.auth_memberships
            ADD CONSTRAINT auth_memberships_one_clinic_per_user UNIQUE (user_id);
    END IF;
END $$;

COMMIT;

-- If the preflight rejects the migration, inspect duplicates separately:
-- SELECT user_id, COUNT(*) FROM public.auth_memberships
-- GROUP BY user_id HAVING COUNT(*) > 1;
