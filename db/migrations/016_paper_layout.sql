-- Remembers which notes layout each prescription paper uses. Run once after 015.
BEGIN;

ALTER TABLE public.clinic_paper_formats
  ADD COLUMN IF NOT EXISTS layout TEXT NOT NULL DEFAULT 'classic'
  CHECK (layout IN ('classic', 'side', 'simple'));

NOTIFY pgrst, 'reload schema';
COMMIT;
