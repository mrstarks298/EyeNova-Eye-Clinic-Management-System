# EyeNova: Eye Clinic Management System

A multi-clinic web application for eye clinics: patient registration, today's queue,
prescriptions with diagnosis suggestions, and printing on the clinic's own paper.
Each clinic sees only its own data.

Built with FastAPI, Supabase (PostgreSQL) and plain HTML, CSS and JavaScript.

## Run it

1. Install the packages:

       python3 -m venv .venv
       .venv/bin/pip install -r backend/login/requirements.txt

2. Create `backend/login/.env` with your Supabase project's values. Never commit this file.

       SUPABASE_URL=
       SUPABASE_PUBLISHABLE_KEY=
       SUPABASE_SECRET_KEY=

3. In the Supabase SQL Editor, run the files in `db/migrations` once each, in number order.
   The three base tables (`saas_tenants`, `auth_users`, `auth_memberships`) must exist first;
   their columns are in section 7.1 of the design document.

4. For voice input, fetch the speech model once (about 36 MB):

       .venv/bin/python scripts/get_voice_model.py

5. Start the server and open http://127.0.0.1:8000/register

       .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000

## Where to read

| File | What it explains |
| --- | --- |
| `code_guide/EyeNova_Code_Walkthrough.md` | Every workflow with file, function and line |
| `lld_documnet/EyeNova_Low_Level_Design_Version_1.6.pdf` | Design, screens and database |
| `PROGRESS.md` | What is built and what remains |
| `db/current_functions.sql` | The latest database functions (for reading only) |

## Not built yet

The daily report and password recovery.
