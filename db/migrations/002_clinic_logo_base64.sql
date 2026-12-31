-- Store one bounded Base64 WebP logo per clinic. Existing accounts are unchanged.
BEGIN;
ALTER TABLE public.saas_tenants ADD COLUMN IF NOT EXISTS logo_base64 TEXT;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'public.saas_tenants'::regclass
          AND conname = 'saas_tenants_logo_base64_limit'
    ) THEN
        ALTER TABLE public.saas_tenants
        ADD CONSTRAINT saas_tenants_logo_base64_limit CHECK (
            CASE
                WHEN logo_base64 IS NULL THEN TRUE
                -- 23-char data URL prefix + Base64 for at most 262144 bytes.
                WHEN octet_length(logo_base64) > 349551 THEN FALSE
                WHEN logo_base64 ~ '^data:image/webp;base64,[A-Za-z0-9+/]+={0,2}$'
                    THEN octet_length(decode(substring(logo_base64 FROM 24), 'base64')) BETWEEN 1 AND 262144
                ELSE FALSE
            END
        );
    END IF;
END $$;
NOTIFY pgrst, 'reload schema';
COMMIT;
