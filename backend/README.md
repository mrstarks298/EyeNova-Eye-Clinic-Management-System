# EyeNova backend

From the project root with `.venv` active:

```bash
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

| Folder / file | Responsibility |
| --- | --- |
| app/main.py | FastAPI app setup, routers, safe errors, health and frontend serving |
| auth/routes.py | Shared doctor/staff login and account verification |
| registration/routes.py | New clinic and first doctor registration |
| staff/routes.py | Signed-in doctor creating/listing their clinic's staff |
| clinic/routes.py | Clinic hospital-logo validation, upload and retrieval |
| visits/routes.py and schemas.py | Staff visit creation and today’s queue |
| core/dates.py | Server clinic date in Asia/Kolkata |
| patients/routes.py and schemas.py | Staff patient search, registration, read/edit and validation |
| core/dependencies.py | Identity validation, clinic ownership and role permissions |
| core/supabase_client.py | Environment configuration and fresh Supabase clients |
| main.py | Thin entry point forwarding to app/main.py |
| login/login.py | Compatibility with the earlier startup command |

Each feature folder includes a short README and a Python package marker. Keep feature code in its folder and common infrastructure in `core/`. Add further layers when a feature's complexity needs them.

- Registration: http://127.0.0.1:8000/register
- Doctor login: http://127.0.0.1:8000/login
- Staff login: http://127.0.0.1:8000/staff/login
- API explorer: http://127.0.0.1:8000/docs

Configuration stays in `login/.env`; dependencies stay in `login/requirements.txt`. Credentials are never part of frontend code or documentation.

Before live registration, apply `db/migrations/003_clinic_registration_details.sql` in Supabase SQL Editor. The latest independent column check found `address` and `phone_number` missing. No new database change is needed for moving Python files into folders.

The earlier command remains supported:

```bash
python -m uvicorn login:app --app-dir backend/login --reload --host 127.0.0.1 --port 8000
```

Current LLD: `lld_documnet/EyeNova_Low_Level_Design_Final_Draft.docx` with PDF and Markdown companions. Technical execution history remains in `login/README.md`; later sections supersede historical layouts and proposals.


Patient setup: run `db/migrations/004_clinic_patients.sql` in Supabase SQL Editor, sign in at `/staff/login`, and use **Patients** in the left menu. Register patient is directly available in the left menu; search is optional. Patient APIs use a verified user-token Supabase client and RLS, not a secret-key client. Registration uses a scoped database RPC with duplicate warnings and retry safety. Edits use version checks and DB-stamped audit fields. See `patients/README.md` for details. No visit/queue is created by patient registration.


Direct patient registration: staff menu contains Search patients, Register patient, Today’s queue and My account. Registration has no search while typing; use Search patients. Apply `db/migrations/005_patient_duplicate_checks.sql` after migration 004 to strengthen Save-time checks to the same full name with matching birth details OR a matching nonblank phone. It replaces only the create RPC; no table/data migration is needed. No live execution was performed by the assistant.


Visits/queue setup: apply `db/migrations/006_clinic_visits_and_queue.sql` after 004 and 005, then refresh the staff page. Search/register a patient -> **Create visit** -> choose New consultation or eligible Follow-up -> confirm. **Today’s queue** is in the left menu. `visits/README.md` explains the rules and files. This code and SQL were tested locally; no live migration or clinical write was performed by the assistant.

## Code style

After changing code, run these from the project folder, then run the tests:

```
.venv/bin/ruff format backend tests
npx prettier@3 --write "frontend/**/*.{js,css,html}"
```

Settings are in `ruff.toml` and `.prettierrc`. Do not reformat SQL files that were already run.
