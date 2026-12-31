# Doctor portal checks

Run the backend tests from the project root with the application's Python dependencies installed:

```bash
python tests/test_accounts.py
```

They use fake Supabase clients and do not create real accounts.

The optional browser suite requires Playwright and Google Chrome at `/usr/bin/google-chrome`:

```bash
pip install playwright
python tests/test_portal_browser.py
```

It starts a temporary server on 127.0.0.1:8019 using dummy configuration. The browser intercepts
account API requests with test responses; no live Supabase accounts are created. It writes four
local screenshots into `tests/`. It checks both user-provided HTML entry points, direct HTML
forms, success/error states, role rejection, account creation/listing, expiry, logout, refresh,
mobile layout and HTML injection resistance. The route checks cover unauthenticated API denial
and refusal to serve backend secrets. Browser tests require local socket/process permissions.

Live Supabase staff provisioning remains a separate manual check using a deliberate test staff
account created by the clinic's doctor through the portal.

The browser suite also disables JavaScript to verify that forms are present in both HTML sources. Submitting/authenticating still requires JavaScript for JSON API requests and bearer headers.


Staff login coverage now includes /staff/login and /staff, separate role gates, multi-clinic staff
selection, account refresh, revoked/removed access, expiry and logout. Account API requests remain
mocked. Additional screenshots use staff-login-* and staff-dashboard-* names and are ignored by Git.


Current model: one account belongs to one clinic. Earlier multi-clinic selection checks were replaced
by read-only clinic display and server-derived staff tenancy. There are now 19 backend tests.
The browser suite confirms no clinic selectors or caller-supplied tenant IDs in staff requests.

Optional migration verification (requires PostgreSQL 16 binaries at /usr/lib/postgresql/16/bin):

```bash
python tests/test_one_clinic_migration.py
```

This creates a disposable PostgreSQL cluster under /tmp and tests only dummy data. It never connects
to Supabase. Run db/migrations/001_one_clinic_per_account.sql separately through the real project's
SQL Editor to install the unique membership rule in your application database.


Clinic logo checks (require Pillow from backend/login/requirements.txt):

```bash
python tests/test_clinic_logo.py
python tests/test_clinic_logo_migration.py
```

The first uses mocked storage and actual Pillow image validation/normalization. The second needs
PostgreSQL 16 local binaries and checks limits in a fresh disposable database, never Supabase.
The browser suite now also checks original-file size/type rejection, upload retry, saved logo
rendering for doctor/staff and clearing on sign-out. There are 19 account tests and 12 logo tests.


Backend split: account tests now import backend.auth, staff, dependencies and main; all mocked
connections patch backend.supabase_client.new_client. Logo tests target backend.clinic.

```bash
python tests/test_backend_startup.py
```

The two HTTP smoke tests start temporary localhost servers for backend.main:app and the legacy
login:app entry point, using dummy environment values. They check imports from outside the project,
public routes, API authentication denial, schema paths and password-error sanitization. This test
needs permission to open localhost sockets. No live Supabase credentials are used.


## Patient feature

```bash
python -m unittest discover -s tests -p 'test_patients.py' -v
python tests/test_patient_migration.py
python tests/test_patients_browser.py
```

The 10 API tests use fake clients. The migration suite starts/stops an isolated PostgreSQL 16 cluster on a temporary Unix socket (port 55441) and verifies real RLS, access denial, concurrent duplicate/retry handling, audit and edit constraints; it never connects to Supabase. Browser checks use mocked APIs and a localhost server on port 8026. They require Playwright/Chrome and local process/socket permissions. Existing no-clinic-selector checks allow the legitimate patient search/birth-mode dropdowns while still rejecting tenant selection.


Doctor portal browser checks now navigate the left menu between staff list, account creation and clinic logo settings. They assert exactly one visible panel, active item, headings, both doctor HTML entry pages and mobile Menu/Escape behavior. Patient and registration browser regressions also passed after the shared-asset update.


Staff navigation checks now cover default Patients, separate My account, active item, one top-level panel, contextual headings/breadcrumbs, mobile Menu/Escape, retained patient draft across sections and separate patient search/editor views. The doctor/staff and patient browser suites and both startup tests passed after this UI update.


Patient tests cover clinic-scoped search, registration, the save-time duplicate check and confirmation, editing, and that nothing is searched while registering. APIs are mocked.


## Staff visits and queue

```bash
python -m unittest discover -s tests -p 'test_visits.py' -v
python tests/test_visit_migration.py
python tests/test_visits_browser.py
```

Eight API checks use fake storage. SQL checks use a temporary PostgreSQL 16 Unix socket on port 55442, validating real RLS, same-clinic FKs, concurrent numbering/duplicates, atomic rollback, retry identity, follow-up and status/version rules. Browser checks run the real staff HTML on localhost 8027 with mocked accounts/clinical APIs. No remote accounts or patient records are read/written. Startup tests now include the four visit/queue API paths.
