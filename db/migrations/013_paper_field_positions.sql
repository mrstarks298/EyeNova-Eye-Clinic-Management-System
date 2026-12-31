-- Where the patient's name, age, sex and date are printed on the clinic's paper.
-- Run once after 010. Saved papers are kept; they start with no positions.
BEGIN;

-- Example: {"name": {"x": 66.5, "y": 43.2}}. x and y are percent of the page.
ALTER TABLE public.clinic_paper_formats
  ADD COLUMN IF NOT EXISTS positions JSONB NOT NULL DEFAULT '{}'::jsonb;

NOTIFY pgrst, 'reload schema';
COMMIT;
