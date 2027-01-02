# EyeNova — Low Level Design Document

Version 1.7 · 2 January 2027

## 1. Introduction

This Low Level Design documents the current EyeNova multi-tenant clinic SaaS: clinic/doctor registration, shared authentication, doctor-managed staff accounts, clinic logos, staff patient registration/search/correction, visit creation and daily queue management. It provides use cases, screens and controls, validations, four-layer mappings, API contracts, database structures, E2E/error flows, deployment prerequisites and verification evidence. Designs that are not built are marked as planned.

Document status: Version 1.7. Updated: 2 January 2027. Document author: Saurabh Agrahari. History is on the last page.

### 1.1 Current system and deployment status

Doctor registration creates a clinic and its doctor account. Each clinic uses its own logo and details (section 5.4); the login pages show the logo remembered on that computer (section 5.4). Database scripts 000–029 build the whole database and are applied in number order.

### 1.2 Multi-clinic (SaaS) rule

Nothing about one clinic or doctor is fixed in the application. Doctor name comes from signup; clinic name, address, phone and logo come from the clinic record; each doctor uploads their own diagnosis, Rx, phrase and prescription-paper files. Records and uploads are visible only inside their clinic.

### 1.3 Workflow Used

EyeNova does not use n8n or any other workflow automation tool. Each workflow is written in the application code and runs as: HTML and JavaScript screen -> FastAPI (Python) -> Supabase Auth and PostgreSQL functions. Flow charts are in section 9.

## 2. About EyeNova and Requirement Scope

EyeNova is intended to serve multiple independent clinics through one SaaS product. One clinic is one tenant/customer. That clinic has its own doctor account, staff, facilities and eventual patient/business records. Every account belongs to exactly one clinic; users do not choose between clinics after login.

```text
SaaS platform
  Clinic A -> Doctor A -> Staff A1, Staff A2, facilities and clinic records
  Clinic B -> Doctor B -> Staff B1, Staff B2, facilities and clinic records

One account -> one clinic. Many accounts/facilities -> the same clinic.
```

### 2.1 Current increment and planned modules

| Module | Built | Planned |
| --- | --- | --- |
| Shared doctor/staff authentication | Doctor and staff login, own account, change password, recovery code for the doctor. | Email OTP recovery. |
| Doctor team access | Create, list, disable, enable and reset the password of staff. | Audit screen. |
| Staff login and dashboard | Today's queue, register, search, dispense, bill, daily report, My account. | Phone layout. |
| Clinic logo | Implemented bounded Base64 storage/upload;  | Reuse in future clinic profile/prescription/report screens. |
| Doctor signup and clinic onboarding | Doctor registration creates the clinic. | Doctor qualification, registration number and email. |
| Clinical, dispensing and billing modules | Patient intake, diagnosis, files, paper and print, second page, fonts, dose bar, editable phrases, dispensing, billing with corrections, patient history, end of day, backup. | Optical shop, eye photos, remote doctor. |
| Password change/reset and staff disable | Built; section 5.17. | Email OTP; section 5.17.1. |
| Prescription application features | Built except handwriting on the sheet, name suggestions at registration and phone layout. | Sections 5.22 and 5.23. |

### 2.2 Explicit scope boundaries

- Current frontend uses plain HTML/CSS with JavaScript for API requests, returned data and essential session/form interactions. Forms are not generated from database metadata.

- Current clinical APIs cover staff patient search/registration/correction, visit creation and today’s queue. Facility selection and medicine stock remain future increments.

- Medicines are recorded as text, typed by the doctor or uploaded from Excel or CSV. No medicine stock is kept.

- Bills record full payment only; split/partial payment and a separate payments table remain deferred. Previous-document/OCR intake also remains deferred.

- Symptom/disease/medicine catalogues are associations for doctor-maintained options. They are not an implemented exact-disease predictor or calibrated probability model.

## 3. Architecture and Design Conventions

### 3.1 Implemented deployment shape

The local prototype is FastAPI + Supabase Auth/PostgreSQL in a single project. The application uses public.saas_tenants, public.auth_users and public.auth_memberships. Supabase owns auth.users and passwords. A physical saas_master database or db_tenant_<slug> routing infrastructure has not been provisioned. Clinical tenant isolation still needs schema/RLS design before business features are enabled.

```text
Static HTML/CSS + essential JavaScript
  -> same-origin FastAPI API
  -> verified identity and one-clinic permission checks
  -> Supabase Auth / clinic-scoped database operation
```

### 3.1.1 Folder Structure and Import Flow

```text
backend/
  main.py                 # stable entry point only
  app/main.py             # application setup and page addresses
  auth/                   # login and account lookup
  registration/           # create doctor and new clinic
  staff/                  # doctor-managed staff accounts
  clinic/                 # clinic logo
  patients/               # patient search, registration, edit
  visits/                 # visits, queue, doctor's OPD list
  consultations/          # prescription notes
  prescription_paper/     # clinic's Rx paper
  core/                   # permissions, dates, database clients
  login/                  # alternative start file, private .env
frontend/
  pages/                  # doctor_login, doctor_dashboard, staff_login,
                          # staff_dashboard, doctor_register
  auth/                   # api, session, login, portal, common style
  doctor/                 # OPD list, Patient Intake, paper, staff accounts
  staff/  patients/  visits/
db/migrations/            # SQL 001 to 012, run in order
tests/
```

Feature code lives in its own folder. Shared verification/configuration lives in core; app composes feature routers. Feature packages contain README guides. Package markers and root main.py contain no business implementation. Run python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000. Alternative: python -m uvicorn login:app --app-dir backend/login --reload --host 127.0.0.1 --port 8000.

### 3.2 Naming rules and current exceptions

| Item | Convention / current decision |
| --- | --- |
| Tables and identifiers | Plural lowercase snake_case with module prefix; PK id; logical FK names such as patient_id reference clinic_patients.id. |
| Screens | scr_<table>_<action>, with documented auth screen names such as scr_auth_login and scr_auth_staff_login. |
| Inputs/buttons | ctrl_<column> and btn_<action>. Staff inputs use unique DOM IDs ctrl_staff_login_id/ctrl_staff_password while name/data-control-name retain their bindings. |
| Transient fields | Password, password confirmation and the chosen logo file are not public-table password columns. Their request/persistence mapping is stated explicitly. |
| Metadata UI | Forms are authored directly in HTML, with CSS and JavaScript for API calls and essential interactions. app_screens/app_controls tables and dynamic metadata rendering are not implemented. |
| Tenant selection | No clinic dropdown. Backend resolves the single clinic from the verified user identity; staff requests cannot choose tenant_id. |

### 3.3 Access rules

| Action | Doctor | Staff |
| --- | --- | --- |
| Use shared password login / own /me | Yes, active account and clinic | Yes, active account and clinic |
| Enter doctor team workspace | Yes | No |
| Enter staff workspace | No for a doctor-only account | Yes |
| Create/list staff accounts | Own clinic only | No |
| Read clinic logo | Own clinic | Own clinic |
| Upload/replace clinic logo | Own clinic only | No |
| Choose clinic in request | No | No |
| Dispense medicine; make, correct or delete a bill; daily report | No | Own clinic |
| Remove a waiting patient from today's queue | No | Own clinic |
| Patient history, end of day, backup, edit phrases | Own clinic | No |
| Reset a staff password; disable or enable staff | Own clinic | No |
| Search/register patients; create visits; read today’s queue | Finds patients for history only | Own active clinic; user-token RLS |

Role and tenant checks run on the backend. UI visibility is presentation only. Account status, exactly one membership (including inactive rows when counting), membership activity and clinic activity are checked before protected operations. Application records with zero or multiple memberships are rejected.

### 3.4 Session and configuration behavior

- Visible login is User ID + password. Backend resolves the internal managed Auth email using the profile UUID, then Supabase verifies the unchanged password.

- The login token is kept in the browser session storage of that tab (section 5.16). A refresh stays signed in; closing the tab, signing out, expiry or a protected 401 removes it.

- Local sign-out clears UI/token state; it does not revoke every previously issued access token.

- Backend configuration stays in backend/login/.env and is excluded from Git. Publishable/secret clients are separate; privileged SDK operations require explicit server authorization.

- Staff Auth identities use a non-deliverable internal email alias. Ordinary email recovery is unavailable for these aliases; the doctor resets a staff password, and uses a recovery code for their own (section 5.17).

### 3.1.2 Feature Folders Added Later

```text
backend/
  billing/         bills and receipts
  dispensing/      medicines given
  reports/         daily report, history, end of day, backup
  accounts/        passwords and recovery code
  phrases/         the clinic's phrase buttons
```

### 3.1.3 Data Flow

```text
Every request:
  page (HTML) -> feature JavaScript -> FastAPI route
    -> core/dependencies.py: verify user, clinic and role
    -> Supabase table or database function (own clinic only) -> JSON -> page

Built:
  register  -> saas_tenants + auth_users + auth_memberships
  login     -> Supabase Auth -> token -> dashboard page
  patient   -> clinic_patients + today's visit + queue number (one transaction)
  doctor    -> today's OPD list -> Patient Intake -> clinic_consultations
  Rx paper  -> private file storage + clinic_paper_formats

  desk      -> dispensing -> bill -> daily report
  doctor    -> print -> patient history -> end of day
```

### 3.5 Coding Standards

- One folder per feature; routes, input checks and database calls kept separate.
- Clear names, short functions and one statement per line.
- Shared logic such as permission checks and error handling written once.
- Format Python with ruff and JavaScript with prettier.
- Each new feature has its own test.
- Code must be readable, understandable and maintainable: a new developer can follow a screen from the page to the database.
- Every file and function has a short comment in plain English saying what it does.
- Only files and code that are used are kept in the project.
- Features taken from the source file are written again in small files by feature; its single-file code is not copied as it is.

## 4. Screen and Control Register

**Design:** signed-in screens use the source file's colours, with a fixed top bar and a left sidebar that can be folded; the account and Log out are at the bottom of the sidebar. A confirmation such as Saved is a pop-up for 3 seconds; errors stay on screen. Login and dashboard are separate pages (sections 5.3, 5.8 and 5.16).

| Screen | Route / area | Status |
| --- | --- | --- |
| scr_auth_login | /login; doctor login | Implemented |
| scr_auth_register | /register; public doctor/clinic registration | Implemented |
| scr_auth_staff_login | /staff/login; staff login | Implemented |
| scr_auth_users_create | Doctor workspace / Create staff account menu; only selected panel visible | Implemented |
| scr_auth_users_list | Doctor workspace / Clinic staff menu; default after login | Implemented |
| scr_saas_tenants_logo_update | Doctor workspace / Clinic settings menu; hospital logo form | Implemented |
| staff-workspace | /staff/login; Search patients default; Register patient, Today’s queue, My account | Implemented; one top-level panel visible |
| scr_clinic_patients_list | Staff / Patients: search/results view | Implemented; migration 004 required |
| scr_clinic_patients_create | Staff / Register patient; opens directly without search | Implemented; base migration 004 and upgraded duplicate-check migration 005 required |
| scr_clinic_patients_edit | Staff / Patients: view/edit form; search hidden | Implemented; migration 004 required |
| password-form, staff-reset, forgot-form | My account (doctor and staff); Clinic staff; doctor login | Implemented; SQL 028 for the recovery code |
| scr_clinic_consultations_edit | Doctor / Patient Intake | Implemented; SQL 012 required |
| scr_clinic_rules_upload | Doctor / Diagnosis file, Rx file; Edit phrases on Patient Intake | Implemented; SQL 018 and 029 required |
| scr_clinic_paper_formats_upload | Doctor / Prescription paper | Implemented; SQL 010 to 016 required |
| scr_clinic_dispensings_create | Staff / Dispense medicine | Implemented; SQL 022 required |
| scr_clinic_bills_create | Staff / Bill patient | Implemented; SQL 024 and 025 required |
| scr_clinic_reports_list | Staff daily report; doctor patient history and end of day | Implemented; SQL 027 required |
| scr_clinic_telemedicine_cases | Remote doctor and main doctor queues | Planned; section 5.22 |
| staff-account-panel | Staff / My account; own identity, clinic and Refresh account | Implemented |
| scr_clinic_visits_create | Staff / selected patient / Create visit | Implemented; SQL 006 required |
| scr_clinic_queue_entries_list | Staff / Today’s queue | Implemented; SQL 006 required |

For each future screen, add use case, direct HTML control table, happy/error paths, four-layer mapping, API/schema impact, screenshot and validation evidence in the same module structure used below.

## 5. Module-Level Low Level Design

### 5.1 Doctor Registration and Clinic Onboarding

| Use case | Value |
| --- | --- |
| ID | UC-AUTH-003 |
| Name | Create clinic and its first doctor account |
| Actor | New doctor / clinic owner |
| Preconditions | Backend running; account tables and migrations 001–003 ready; globally unused User ID. No existing login required. |
| Postconditions | One new clinic, managed Auth identity, public profile and one active doctor membership exist. Optional logo is normalized and saved. User is prompted to sign in; no token is returned by registration. |

E2E happy path: (1) Open Create doctor account on /login. (2) Enter doctor and clinic details, User ID/password/confirmation and optional image. (3) Submit POST /api/auth/register. (4) Backend validates JSON/body/image bounds and schema readiness; checks global User ID availability. (5) Create managed identity, generated clinic, profile and doctor membership. (6) Return 201 and clear/hide the form. (7) Follow sign-in link; normal login verifies identity and opens the doctor workspace. (8) Existing clinic-logo GET displays the saved logo; doctor can create staff accounts.

Error paths: native required/length checks and confirmation mismatch stop browser submit. Backend rejects extra fields (including tenant_id/role), invalid phone/name/User ID/password and invalid image with 422. Duplicate User ID, including a profile unique-constraint race, returns 409. Request/logo size overflow returns 413; wrong content type 415; provider throttling 429. Missing registration columns returns 503 before Auth creation. Service/partial-write failures trigger scoped compensation and sanitized 503. Connection uncertainty prompts sign-in before retry. Recovery, disabling, facility setup and subscriptions are not added here.

| Field / control | Example | UI type | DB type / binding | Read DB? |
| --- | --- | --- | --- | --- |
| ctrl_full_name | Dr Example | Required text, 150 max | public.auth_users.full_name VARCHAR(150) | No |
| ctrl_clinic_name | Example Hospital | Required text, 150 max | public.saas_tenants.tenant_name VARCHAR(150); deliberate request alias | No |
| ctrl_clinic_address | Example Road | Optional text, 1000 max | saas_tenants.address VARCHAR(1000), migration 003 | No |
| ctrl_clinic_phone_number | +91 98765 43210 | Optional tel, 25 max | saas_tenants.phone_number VARCHAR(25), migration 003 | No |
| ctrl_login_id | doctor_example | Required text, 3–30 | public.auth_users.login_id VARCHAR(30), globally unique | Availability lookup |
| ctrl_password | Not recorded | Password, 8–128 | Transient; managed Auth credential | Never retrieve password |
| ctrl_password_confirmation | Not recorded | Password, transient | No request/DB column | No |
| ctrl_logo_base64 | Optional PNG/JPEG/WebP | File, original <=1 MiB | saas_tenants.logo_base64 TEXT, normalized Base64 WebP | No |
| btn_register | Create doctor account | Submit | Creates Auth, clinic, profile and membership | Schema and availability checks |
| lnk_login | Already have an account? Sign in | Link /login | No persistence; normal login follows | No |

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| ctrl_full_name: text; Doctor’s full name; Your full name | Required, trimmed nonblank, max 150 | Submit POST /api/auth/register JSON full_name | Configured Supabase: public.auth_users.full_name VARCHAR(150); profile id UUID PK/FK -> auth.users.id |
| ctrl_clinic_name: text; Clinic / hospital name; Your hospital or clinic name | Required, trimmed nonblank, max 150 | Same POST JSON clinic_name | public.saas_tenants.tenant_name VARCHAR(150); id UUID PK generated server-side |
| ctrl_clinic_address: text; Clinic address; Street, city and postal code | Optional; trim, max 1000 | Same POST JSON clinic_address | public.saas_tenants.address VARCHAR(1000) NULL; blank -> null |
| ctrl_clinic_phone_number: tel; Clinic phone number; e.g. +91 98765 43210 | Optional; 7–15 digits, leading + and common separators, max 25 | Same POST JSON clinic_phone_number | public.saas_tenants.phone_number VARCHAR(25) NULL; blank -> null |
| ctrl_login_id: text; User ID; Choose your User ID | Trim/lowercase; 3–30; starts letter; letters/digits/underscores; global unique | Same POST JSON login_id; unique conflict 409 | public.auth_users.login_id VARCHAR(30) UNIQUE; server never overwrites another profile |
| ctrl_password: password; Password; Choose a password | 8–128 chars, letter+digit, exact value preserved; provider policy | Same POST JSON password; never returned/logged | Supabase Auth only; internal doctor alias; no public plaintext password column |
| ctrl_password_confirmation: password; Confirm password; Re-enter your password | Client-only equality check | Submit blocked on mismatch; excluded from JSON | None |
| ctrl_logo_base64: file; Hospital logo; optional | Existing actual-content, decoded-byte, dimension, animation and normalized output limits | FileReader -> same POST JSON logo_base64; optional | public.saas_tenants.logo_base64 TEXT with migration 002 bounds; at most 512x512, decoded output <=256 KiB |
| btn_register: submit; Create doctor account | Disable duplicate submits; reject caller tenant/role; force new clinic + doctor role | POST /api/auth/register; 201 {message,user:{id,login_id,full_name},clinic:{id,tenant_name},role:doctor} | Auth identity -> clinic -> public profile -> auth_memberships(id PK,user_id FK,tenant_id FK,role doctor); UNIQUE(user_id) and UNIQUE(tenant_id,user_id) |
| lnk_login: link; Sign in | No automatic session; cleared password and form after success | GET /login; later POST /api/auth/login | Normal existing login read path; registration itself returns no token |

All application relations above are in the configured Supabase project public schema; managed credentials are in auth. tenant_slug is generated as clinic_<32 hexadecimal characters>; clinic name is not globally unique and does not select an existing tenant.

Compensation: after a returned Auth identity exists, any later write failure attempts deletion of only that newly created Auth user (cascades profile/membership), then the generated clinic. If cleanup fails, log generated identifiers only and attempt deactivation.

Schema/application boundary: migration 003 is additive and rerunnable, adding only optional address/phone columns. Startup loads the registration route even while the migration is pending; submissions return an actionable 503 until the columns exist. Staff cannot use registration to join an existing clinic because tenant/role overrides are forbidden.

![Figure 1: Doctor registration](screenshots/registration.png)

### 5.2 Doctor Login

| Use case | Value |
| --- | --- |
| ID | UC-AUTH-001 |
| Name | Doctor Login |
| Actor | Doctor |
| Preconditions | Auth account, active profile and exactly one active clinic membership with doctor role exist. |
| Postconditions | Doctor team access is displayed with the server-derived clinic. No clinic selection is offered. |

End-to-end happy path:

1. Open /login and enter assigned User ID/password.

2. Submit POST /api/auth/login; normalize User ID only.

3. Backend resolves profile/internal identity; Supabase verifies password.

4. Resolve exactly one active clinic and return token, user, clinic and role.

5. Frontend calls GET /api/auth/me to verify the current account.

6. Require doctor role, display that clinic and load staff list/logo.

Error / alternate paths:

- Missing fields: native HTML checks; malformed request: 422.

- Unknown User ID, inactive profile at login or wrong password: generic 401.

- Unassigned/multiple/inactive memberships or clinic: 403.

- Staff role on doctor page: token/UI cleared and doctor-account message shown.

- Expired token: 401 and sign-in again. Auth rate limit: 429. Dependency failure: sanitized 503.

| Field / control | Example | UI type | DB type / binding | Read DB? |
| --- | --- | --- | --- | --- |
| ctrl_login_id | doctor_example | Text, required | public.auth_users.login_id VARCHAR(30) | Lookup |
| ctrl_password | Not recorded | Password, required | Transient; managed Supabase Auth credential | No password retrieval |
| btn_login | Sign in | Submit | No direct column | No |
| Password Show/Hide | Show | Button with data-password-toggle | Client-only interaction | No |

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| ctrl_login_id | Required; trim/lowercase; regex starts with letter, 3–30 letters/digits/underscores. | Submit login JSON {login_id,password}. | auth_users.login_id globally UNIQUE; id maps to auth.users.id. |
| ctrl_password | Required; preserve exact input; Supabase verifies. | Same POST; successful response has access_token, expires_in, user, clinic, role. | Supabase-managed credential only; no password in public tables. |
| btn_login | Disable duplicate submits; verify /me and doctor role before workspace. | POST /api/auth/login then GET /api/auth/me. | Read active profile and auth_memberships joined to saas_tenants. |
| Password toggle | Does not alter credential value. | Click toggles existing input type. | None. |

Cross-screen navigation: Staff sign-in link opens /staff/login. Success opens the doctor dashboard page. Failure stays at sign-in. No foreign-key lookup dropdown appears here.

![Figure 2: Doctor login](screenshots/login_doctor.png)

### 5.3 Doctor Dashboard and Navigation

| Use case | Value |
| --- | --- |
| ID | UC-NAV-001 |
| Actor | Authenticated doctor in one active clinic |
| Page | /doctor |
| Default | Dashboard: today's OPD counts and patient list |
| Sidebar | Dashboard; Clinic settings; Clinic staff; Create staff account |

The dashboard shows Total, New and Follow-up beside today's patient list (five in sight, then scrolling). Clicking a patient's row opens Patient Intake. Unsaved notes are offered with a Continue button, the browser Back button returns to the previous screen, and Log out asks before unsaved notes are lost. On a phone the sidebar becomes a row across the top.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_doctor_dashboard | Default after login | Reads GET /api/doctor/todays-opd | Read only |
| btn_nav_settings | Paper, diagnosis and Rx files, clinic logo | Shows Clinic settings | See 5.15, 5.5 and 5.4 |
| btn_nav_list, btn_nav_create | Staff list and new staff account | Existing GET and POST /api/staff | See 5.6 |
| btn_refresh_opd | Reload today's list | Same GET | Read only |

![Figure 3: Doctor dashboard: counts beside today's patient list](screenshots/doctor_dashboard.png)

### 5.3.1 Doctor's Today's OPD (Built)

The doctor opens Today's OPD from the dashboard and sees the number of patients today (total, new and follow-up) and the list: queue number, patient number, name, type, status and time added. Cancelled entries are left out. It is view only. API: GET /api/doctor/todays-opd. Database: function clinic_todays_opd (SQL 011), which allows only an active doctor of that clinic; the doctor has no direct table access.

### 5.4 Clinic Logo Upload and Reuse

**Login pages:** the clinic is not known before sign-in, so the browser remembers the last clinic logo and name used on that computer and shows them on the login pages. A new computer shows none until the first sign-in there. The logo stays alongside the prescription paper (section 5.15).

| Use case | Value |
| --- | --- |
| ID | UC-CLINIC-001 |
| Name | Clinic Logo Upload and Reuse |
| Actor | Doctor uploads; doctor and staff read |
| Preconditions | Caller is active in one clinic; migration 002 is applied for storage. |
| Postconditions | One normalized Base64 WebP data URL is saved for the account clinic; current logo is replaced only on successful save. |

End-to-end happy path:

1. Doctor chooses PNG, JPEG or WebP in the direct HTML logo form.

2. Browser rejects files above 1 MiB and unsupported declared types.

3. PUT /api/clinic/logo sends {logo_base64: original data URL} with bearer token.

4. Backend authorizes doctor, bounds the streamed JSON, validates actual decoded image and rejects animations/oversized dimensions.

5. Resize within 512 x 512, preserve aspect ratio/alpha and encode WebP; enforce 256 KiB stored-byte limit.

6. Save Base64 data URL in own saas_tenants.logo_base64 and display successful saved result.

7. Doctor/staff later GET /api/clinic/logo after login/refresh to reuse the saved logo.

Error / alternate paths:

- Staff upload: 403. No tenant_id or extra fields accepted.

- Original >1,048,576 bytes, request >1,450,000 bytes or normalized output >262,144 bytes: 413.

- Invalid JSON/image/Base64, wrong actual format, animation or dimensions: 422. Unsupported request media type: 415.

- Source max 4,000,000 pixels and max 4096 on a side; stored max 512 x 512.

- Missing logo column/schema cache or unavailable storage: actionable 503. Login can continue with placeholder.

| Field / control | Example | UI type | DB type / binding | Read DB? |
| --- | --- | --- | --- | --- |
| ctrl_logo_base64 | A non-sensitive clinic image | File input | Transient file -> JSON data URL -> saas_tenants.logo_base64 TEXT | No |
| btn_save_clinic_logo | Save logo | Submit | PUT /api/clinic/logo | Write |
| data-clinic-logo / placeholder | Own clinic logo | Read-only image | GET /api/clinic/logo | Yes |

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| ctrl_logo_base64 | Required static PNG/JPEG/WebP; original max 1 MiB; actual backend content validation. | Choose file then FileReader data URL; no upload before submit. | No raw-file column; original is not saved. |
| btn_save_clinic_logo | Doctor only; request/decoded/pixel/output limits; normalize WebP; reject caller tenant. | PUT /api/clinic/logo -> {logo_base64: normalized data URL}. | Update own public.saas_tenants.logo_base64 TEXT; DB CHECK limits Base64 and decoded bytes. |
| Logo display | Doctor/staff read own clinic; clear on logout; ignore stale reads after newer upload/session change. | GET /api/clinic/logo -> {logo_base64: data URL or null}. | Own saas_tenants.logo_base64 only; not duplicated in every login/me payload. |

Maximum stored text is 349,551 ASCII bytes including the data URL prefix (roughly 342 KB). Database constraint checks encoded length, prefix/Base64 shape and decoded image-byte length. Actual image-content validation is a backend responsibility. Logo storage is an encoding choice, not encryption.

![Figure 4: Clinic logo saved](screenshots/clinic_logo.png)

### 5.5 Diagnosis File, Rx File and Quick Phrases (Built)

The doctor manages two Excel files in Clinic settings. Until a clinic uploads its own, the built-in starter files of the source design are used. An upload adds only the rows that are not yet in the clinic's file (names compared ignoring capital letters) and reports the skipped ones; an existing row is changed with Add or change one entry. Each change is a new version; earlier versions can be downloaded or used again.

| Use case | Value |
| --- | --- |
| ID | UC-RULE-001 upload or change a rule file; UC-RULE-002 maintain phrase list (section 5.23.9) |
| Actor | Doctor |
| Preconditions | Active doctor. |
| Postconditions | A checked new version is in use; earlier versions are kept. |

```text
Download the file in use -> edit -> upload .xlsx
  or Add or change one entry on screen (written into the file in use)
  -> server checks sheets and rows -> errors listed by sheet and row, nothing changed
  -> or only the new rows added to the clinic's file (the others listed as skipped), saved as a new version -> the diagnosis panel uses it at once
```

Rules and error paths: .xlsx only, up to 2 MB; a diagnosis file uploaded as the Rx file, or the other way round, is refused; text typed on screen never becomes an Excel formula; going back to the built-in file is always possible.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| Upload new file | Doctor only; all rows checked | POST /api/doctor/rule-files | clinic_rule_files (SQL 018) |
| Save entry | Changes the row of that diagnosis, or adds it | POST /api/doctor/rule-files/rx-entry or /dx-entry | New version of the file |
| Use this / Download | Own clinic only | PUT /api/doctor/rule-files/current; GET /{id}/file | One version in use per kind |

![Figure 5: Clinic settings: diagnosis and Rx files](screenshots/settings_files.png)

### 5.6 Doctor Creates and Lists Staff

| Use case | Value |
| --- | --- |
| ID | UC-STAFF-001 |
| Name | Doctor Creates and Lists Staff |
| Actor | Doctor |
| Preconditions | Caller has a verified active doctor account and one active clinic. |
| Postconditions | New staff belongs to the doctor clinic, has staff role and appears in the clinic list. No password/alias is returned. |

End-to-end happy path:

1. Doctor opens team access; GET /api/staff lists only staff in the caller clinic.

2. Enter full name, globally unique User ID, initial password and confirmation.

3. Frontend checks required fields, format, password shape and confirmation.

4. POST /api/staff sends {full_name,login_id,password}; no role/tenant field.

5. Backend fixes role=staff and clinic=caller clinic; creates managed Auth identity, then profile and membership.

6. Return 201 with minimal account confirmation; clear password form and refresh staff list.

Error / alternate paths:

- Duplicate User ID, including a unique-constraint race: 409.

- Invalid fields, weak password shape, role or tenant override: 422.

- Staff caller: 403 before privileged operations; unauthenticated caller: 401.

- Failure after creating Auth identity: attempt delete of that new identity; cascade removes partial profile/membership. If cleanup fails, log identity UUID and attempt profile deactivation.

- Cross-service writes are not one database transaction. Crash/ambiguous network outcomes still need operator reconciliation and future durable idempotency.

| Field / control | Example | UI type | DB type / binding | Read DB? |
| --- | --- | --- | --- | --- |
| ctrl_full_name | Example Staff | Text, required | auth_users.full_name VARCHAR(150) | No |
| ctrl_staff_login_id | staff_example | Text, required | name=login_id; auth_users.login_id VARCHAR(30) | Uniqueness lookup |
| ctrl_staff_password | Not recorded | Password, required | name=password; managed Auth only | No |
| ctrl_password_confirmation | Not recorded | Password, required | Transient, excluded from JSON | No |
| btn_create_staff | Create staff account | Submit | Auth identity + profile + staff membership | No direct input binding |
| btn_refresh_staff | Refresh | Button | GET /api/staff | Yes |

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| ctrl_full_name | Trim; required nonblank; max 150. | Submit in POST /api/staff. | public.auth_users.full_name VARCHAR(150). |
| ctrl_staff_login_id | Lowercase, 3–30 valid characters; globally unique. | Same POST; reject duplicate 409. | public.auth_users.login_id VARCHAR(30) UNIQUE. |
| ctrl_staff_password | 8–128 characters; letter and number; provider policy also applies. | Same POST; never returned. | Supabase Auth credential storage only. |
| ctrl_password_confirmation | Must match; no backend persistence. | Client comparison before POST. | None. |
| btn_create_staff | Doctor only; server derives clinic and fixes staff role; reject extra JSON fields. | POST /api/staff -> 201 {user,tenant_id,role}. | auth.users, public.auth_users and public.auth_memberships; UUID links. |
| btn_refresh_staff | Require active clinic doctor; list only own staff; no tenant query parameter. | GET /api/staff -> {staff:[id,login_id,full_name,is_active,created_at]}. | Read auth_memberships filtered by derived tenant_id and role=staff, joined to auth_users. |

Cross-screen/FK links: auth_users.id = auth.users.id; auth_memberships.user_id -> auth_users.id; auth_memberships.tenant_id -> saas_tenants.id. Initial password is shared privately outside the response/document. Reset and disable are described in section 5.17.

![Figure 6: Doctor: clinic staff list (test account)](screenshots/staff_list.png)

### 5.7 Staff Login and My Account

| Use case | Value |
| --- | --- |
| ID | UC-AUTH-002 |
| Name | Staff Login and My Account |
| Actor | Staff |
| Preconditions | Doctor-created staff account, active profile and exactly one active staff membership exist. |
| Postconditions | Search patients opens by default. Today’s queue and My account are separate left-menu sections. |

End-to-end happy path:

1. Open /staff/login using the doctor-page link or direct route.

2. Enter the staff User ID and assigned password.

3. Use the shared login API; frontend verifies the token through /me.

4. Require staff role, open Patients by default and display the assigned clinic. Select My account to view own full name and User ID.

5. Load clinic logo separately; Refresh account revalidates identity/membership and reloads logo.

6. Sign out or let session expire to return to staff sign-in.

Error / alternate paths:

- Wrong credentials: generic 401. Doctor-only account on staff page: staff-account message.

- 403 during refresh or a changed clinic UUID: clear workspace and require sign-in.

- 401/expiry: clear state; transient service failure: show retryable message.

| Field / control | Example | UI type | DB type / binding | Read DB? |
| --- | --- | --- | --- | --- |
| ctrl_login_id / ctrl_password | staff_example / not recorded | Text/password | Same login bindings as doctor page | Lookup / transient |
| btn_login | Sign in | Submit | Shared auth API | No direct write |
| btn_verify_staff_session | Refresh account | Button | GET /api/auth/me + GET /api/clinic/logo | Yes |
| btn_logout | Sign out | Button | Local session clearing | No DB write |
| Account fields / clinic logo | Actual own profile/clinic | Read-only text/image | auth_users, auth_memberships, saas_tenants | Yes |

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| Login inputs and btn_login | Same credential checks; staff-only workspace role gate. | POST /api/auth/login then GET /api/auth/me. | Same managed Auth/profile/one-clinic relationship. |
| btn_verify_staff_session | Only show current active own account; reject changed clinic/role. | GET /api/auth/me then GET /api/clinic/logo. | Read own profile/membership and own saas_tenants.logo_base64. |
| btn_logout | Clear token, form/reveal state, account details and logo. | Click returns to sign-in; no server revocation endpoint yet. | None. |
| Read-only clinic panel | Never accepts a tenant choice. | Fill text/image from verified account and logo response. | Own saas_tenants.id; logo TEXT. |

Cross-screen navigation: Doctor sign-in link goes to /login. Staff has no staff-provisioning controls and does not call the doctor-only /api/staff APIs.

![Figure 7: Staff login](screenshots/login_staff.png)

![Figure 8: Staff: My account (test account)](screenshots/my_account.png)

### 5.8 Staff Dashboard and Navigation

| Use case | Value |
| --- | --- |
| ID | UC-NAV-002 |
| Actor | Staff of one active clinic |
| Page | /staff |
| Default | Today's queue with its counts, new patient and returning patient (section 5.9) |
| Sidebar | Today's queue; Register patient; Search patients; My account |

Staff sign in at /staff/login and reach the dashboard. Registration does not search while details are typed; the duplicate check runs on Save. A new patient is added to today's queue. The open screen is kept in the address, so a refresh returns to it. Signing out leaves the dashboard page, so no patient data stays on screen.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_staff_nav_register, btn_staff_nav_patients | Register and search stay separate | See 5.10 | clinic_patients |
| btn_staff_nav_account, btn_verify_staff_session | Own account; recheck access | GET /api/auth/me | Read only |

### 5.9 Staff Today’s Queue

| Use case | Value |
| --- | --- |
| ID / name | UC-QUE-001 / Read today’s queue; UC-QUE-002 / Change queue status |
| Actor | Staff read the queue; the doctor changes a status. |
| Preconditions | Verified staff; SQL 006 installed; queue row exists for updates. |
| Postconditions | Filtered clinic/day rows shown, or visit and queue statuses/audit/version updated together. |
| Screen | Today's queue: the staff home on /staff (one screen) |

Happy path: the staff queue is a list only, with no status buttons. On the doctor dashboard, today’s list has the buttons: Call a waiting patient -> Called -> Complete after the consultation. Back to waiting is available from Called. Cancel (asked to confirm) is available from Waiting or Called. Refresh reads the current state; there is no background polling.

```text
Queue status -> visit status
waiting     -> registered
called      -> in_consultation
completed   -> completed
cancelled   -> cancelled

Allowed: waiting -> called/cancelled
         called -> waiting/completed/cancelled
Final: completed, cancelled (no reopening).
Same state + current expected_version: returns unchanged.
Each real transition increments both versions and records actor/time.
```

Error/alternate paths: unauthorized 401; lost clinic access 403 signs out; own-clinic missing queue 404; stale version or historical-day edit 409; invalid transition 422; missing storage/unavailable service 503. After an uncertain PATCH, do not automatically repeat it; refresh queue to inspect current state. Completed rows have no buttons. Only today’s queue is editable. Cancelled entries leave the doctor list and remain visible in the staff queue; a replacement visit uses a fresh retry UUID and higher token, never reusing the old number.

| Layer 1: UI | Layer 2: business logic | Layer 3: trigger / API / JSON | Layer 4: database |
| --- | --- | --- | --- |
| btn_staff_dashboard; Today's queue (home) | Staff only; read again when opened and every 30 seconds while in sight | GET /api/visits/queue?status=all&page=n, until has_more is false | Own clinic and day |
| Filter buttons All / Waiting / With doctor / Completed (Cancelled when there is one), each with its count | Filtering on screen; "All" leaves out cancelled | Click | Read only |
| + New patient; Returning patient box | The two main tasks | Opens registration, or Search patients with the text filled in | See 5.10 |
| Doctor list: Call / Back to waiting / Complete / Cancel buttons | Doctor only; only allowed transitions shown; expected_version required; staff refused | Click PATCH /api/doctor/queue/{queue_id}/status {status,expected_version} -> then GET /api/doctor/todays-opd | RPC clinic_set_queue_status, doctor only (SQL 015); row lock; both tables status and version; updated_at and updated_by_user_id. |
| btn in search results: Add to queue | Select existing registration first | Client navigation Search patients; no write | No insert until explicit Create visit submission. |

Queue response exact structure: {queue:[{queue_entry:{id,queue_date,queue_number,status,version},visit:{id,patient_id,visit_date,visit_type,status,version},patient:{id,patient_number,first_name,surname}}],queue_date:"YYYY-MM-DD",page:0,has_more:false}. No address, DOB, phone or actor details are returned to the queue table.

Frontend modules: staff_dashboard.html contains static forms/panels. frontend/staff/workspace.js handles sidebar navigation; frontend/patients/patient_search.js / patient_form.js supplies patient-selection entry points; frontend/visits/visits.js handles requests/session state and safe text rendering; visits.css provides responsive table scrolling. API access tokens remain in memory; logout/expiry/denial resets visit identity, retry key and queue rows. Earlier/session responses are discarded.

A date box above the list (staff and doctor) shows the patients and counts of any earlier day; Today returns. Earlier days are view only for the doctor (SQL 023).

**Remove from today's queue (SQL 026).** For a patient added by mistake: Remove on a waiting row, then confirm. The database refuses it when the workup is saved, medicine is dispensed, or a bill was made since the patient was added, and when the doctor has already called the patient. Nothing is erased: the visit and queue entry are marked cancelled with who did it. The registration stays. API: POST /api/visits/queue/{queue_id}/remove {expected_version}.

![Figure 9: Staff: Today's queue with Remove, Dispense and Bill (test data)](screenshots/staff_queue.png)

### 5.10 Staff Patient Search, Registration and Correction

| Use case | Value |
| --- | --- |
| IDs | UC-PAT-001 Search; UC-PAT-002 Register; UC-PAT-003 View/edit |
| Actor | Staff assigned to one active clinic. Doctor patient workflow is a future feature. |
| Preconditions | Login and /me verified; migrations 001–005 applied; patient RLS/functions installed. |
| Postconditions | Matching clinic records shown, or one permanent patient created/updated; no visit, queue entry, prescription or bill is created. |

Search happy path: sign in as staff -> Search patients -> type in the one box (name, village, mobile number or Patient ID; 4 digits also match Aadhaar) -> results appear while typing -> View / edit, Add to queue, Dispense or Bill. For words, every word must be in the name, village or Patient ID. Previous/More buttons reuse the last search. No empty full-clinic listing is offered.

Registration happy path: select Register patient directly (no prior search required) -> enter name and exact DOB/approximate age, optional phone/address -> advisory matches appear after a typing pause -> choose an existing record, or confirm a different person when matches are shown -> Save -> backend derives clinic from verified staff -> RPC checks access/retry and duplicate candidates under transaction locks -> return the saved patient number/row. Identity/clinic/audit fields remain server controlled.

Duplicate/retry path: typing suggestions use partial name/birth or an exact normalized phone, so they are possible matches rather than proof of identity. The UI offers Use existing patient and explicit separate-person confirmation. Save independently checks exact trimmed case-insensitive first name + surname and either identical birth representation/details OR the same nonblank normalized phone. Migration 005 replaces this check and serializes full-name candidates even if DOB differs. A matching phone alone is not a save-time duplicate. The same registration retry UUID/clinic returns its original row; starting a genuinely new form generates a new UUID. No automatic merge occurs.

Correction happy path: choose View / edit -> fetch clinic row/version -> correct editable fields -> PUT with expected_version -> matching row/version updates atomically -> DB stamps editor/time and increments version -> show saved confirmation. On 409 another staff member changed the record; preserve typed fields and require re-opening the row before saving. There is no delete or tenant transfer action.

Other errors: 401 returns to login and clears patient state. A protected 403 also clears state and requires sign-in. Foreign/missing UUID reads/updates return 404; malformed fields/UUID/query return 422; unavailable schema/RPC returns actionable 503 with migration 004 guidance. Results and forms clear on logout/expiry; stale async responses cannot restore prior-session patient data. UI strings use textContent, not HTML injection.

| Field / control | Example | UI type | DB type / binding | Read DB? |
| --- | --- | --- | --- | --- |
| ctrl_patient_search_by | Name | Select | Transient search field; maps to search_name/phone_number/patient_number | Lookup |
| ctrl_patient_search | Priya | Text 2–100 | ILIKE literal contains term; no raw OR expression | Yes, same clinic only |
| ctrl_first_name | Priya | Required text, 100 max | clinic_patients.first_name VARCHAR(100) | Load for edit |
| ctrl_surname | Sharma | Optional text, 100 max | clinic_patients.surname VARCHAR(100) NULL | Load for edit |
| ctrl_birth_details_type | Date of birth / approximate age | Select | Transient; exactly one stored birth representation | No |
| ctrl_date_of_birth | 1990-01-01 | Date | clinic_patients.date_of_birth DATE NULL | Load for edit |
| ctrl_age | 40 | Integer 0–130 | Transient; estimated_birth_year = current India year - entered age | Derived for edit |
| ctrl_phone_number | 9876543210 | Optional tel, formatted input 30 max | Normalized 7–15 digits -> VARCHAR(15); not unique | Load for edit |
| ctrl_address | Example Road | Optional text, 1000 max | clinic_patients.address VARCHAR(1000) NULL | Load for edit |
| ctrl_allow_possible_duplicate | Unchecked initially | Checkbox shown after conflict | Transient RPC flag; not a patient-table column | No |

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| ctrl_patient_search_by / ctrl_patient_search: select + text; Search by / Search; Enter at least 2 characters | Min 2/max 100; literal wildcard escaping; phone normalized; no empty bulk list | Submit GET /api/patients?q=...&search_by=...&page=0 | Configured Supabase public.clinic_patients, same tenant_id; search_name TEXT generated, phone_number VARCHAR(15), patient_number VARCHAR(30) |
| btn_search_patients: submit; Search patients | Verify active staff; clear old results; discard stale responses | Same GET -> {patients,page,has_more}; 25 rows + 1 lookahead | SELECT allowed by clinic RLS; explicit tenant filter and stable created_at/id ordering |
| btn_patient_previous / btn_patient_next: buttons; Previous results / More results | Use last successful search; page 0–400; hidden if unavailable | Same GET with page -/+ 1 | Offset pagination, 25 visible rows; no unbounded query |
| btn_new_patient: button; Register a new patient | Always available; does not require a successful search; new UUID for a new registration | Open HTML create panel; no write until Save | No DB write; registration_request_id UUID is reserved client-side |
| ctrl_first_name / ctrl_surname: text; First name / Surname; blank default | First name required nonblank; trim; max 100 each | POST/PUT JSON first_name,surname | public.clinic_patients.first_name VARCHAR(100), surname VARCHAR(100) NULL |
| ctrl_birth_details_type: select; Birth details available | Exactly one birth mode; inactive input disabled | Select date_of_birth or estimated_birth_year representation | No column for the selector; CHECK enforces one birth representation |
| ctrl_date_of_birth: date; Date of birth | Not in future; within last 130 birth years using Asia/Kolkata date | POST/PUT JSON date_of_birth; estimated_birth_year null | clinic_patients.date_of_birth DATE; mutually exclusive CHECK |
| ctrl_age: number; Approximate age in years; blank default | Whole years 0–130; marked approximate; do not invent an exact DOB | Convert to POST/PUT estimated_birth_year integer; date_of_birth null | clinic_patients.estimated_birth_year SMALLINT; age not stored |
| ctrl_phone_number: tel; Phone number; 7–15 digits; family numbers allowed | Optional; strip formatting; validate 7–15 digits; shared phones valid | POST/PUT JSON phone_number | clinic_patients.phone_number VARCHAR(15) NULL, nonunique indexed field |
| ctrl_address: text; Address; blank default | Optional; trim; max 1000 | POST/PUT JSON address | clinic_patients.address VARCHAR(1000) NULL |
| ctrl_allow_possible_duplicate: checkbox; confirmed separate person | Shown with advisory matches or after save-time 409; requires explicit separate-person choice; changed identity input resets the choice | POST JSON allow_possible_duplicate true after review | RPC confirmation flag only; not a patient column; no merge or tenant bypass |
| btn_save_patient: submit; Save patient (create) | No prerequisite search; keep same retry key; prompt for candidate choice; Save independently checks exact full name with same birth details OR same nonblank phone | POST /api/patients {first_name,surname,date_of_birth,estimated_birth_year,phone_number,address,registration_request_id,allow_possible_duplicate} -> 201 {patient} | RPC clinic_register_patient; own-clinic insert; patient id/number and audit generated; UNIQUE(tenant_id,registration_request_id) |
| View / edit: row button, generated for returned row | Fetch only chosen clinic record; hide editor during fetch; ignore late results | GET /api/patients/{UUID} -> {patient}; missing/foreign 404 | SELECT public.clinic_patients WHERE tenant_id=verified clinic AND id=path UUID |
| btn_save_patient: submit; Save patient (edit) | Full editable fields; expected_version from read; stale edits rejected; actor not supplied | PUT /api/patients/{UUID} {editable fields,expected_version} -> {patient}; stale 409 | UPDATE WHERE tenant_id/id/version; trigger increments version BIGINT and stamps updated_by_user_id/updated_at |
| btn_cancel_patient: button; Cancel | Clear unsaved details; ignore late edit/save results | Close editor; no request | No change; an already accepted in-flight create may complete; search before retrying |
| btn_staff_nav_patients / btn_staff_nav_register / btn_staff_nav_account: buttons | Direct search/register/account navigation; active item follows the current task | Client-only navigation; existing API functions unchanged | No navigation write; API identity/clinic checks remain enforced |
| btn_patient_back_search: button; Back to patient search | Clear current editor/draft and invalidate pending editor responses | Return from register/edit view to search/results, no request | No write; accepted in-flight requests may already have completed |

Screen layout: forms stay in staff_dashboard.html. Left-menu items are Search patients, Register patient, Today’s queue and My account. Search/results or the patient editor is visible at a time. Register patient is always available, including before any search and if search fails. Back/Cancel returns to search. workspace.js controls navigation; patient_search.js / patient_form.js controls forms/API, 350ms debounced matching, stale-response guards and choice handling. API-backed data is added as text nodes, never interpolated HTML.

Cross-screen flow: staff membership -> saas_tenants.id -> clinic_patients.tenant_id; selecting Create visit passes only patient UUID. SQL 006 enforces clinic_visits(tenant_id,patient_id) -> clinic_patients(tenant_id,id). Patient registration Save alone creates no visit/queue.

![Figure 10: Staff: register a patient](screenshots/patient_register.png)

![Figure 11: Staff: one search box (test data)](screenshots/patient_search.png)

![Figure 12: Staff: correct a saved patient (test data)](screenshots/patient_edit.png)

### 5.11 Direct Registration and Duplicate Check

Register patient opens directly from the dashboard or the sidebar. Matching while typing has been removed (CH-14): finding a patient is done in Search patients. The duplicate check happens on Save; on a 409 the staff member either searches for the existing patient or confirms a separate person (same phone number alone is allowed). API: POST /api/patients. Database: clinic_register_patient (SQL 004 and 005).

![Figure 13: Staff: possible duplicate warning on Save (test data)](screenshots/duplicate_patient.png)

### 5.12 Staff Create Visit

| Use case | Value |
| --- | --- |
| ID / name | UC-VIS-001 / Create today’s visit and queue entry |
| Actor | Active staff in exactly one active clinic |
| Preconditions | Authenticated staff; existing permanent patient in own clinic; migrations 004/005/006 installed. |
| Postconditions | One visit plus one queue entry committed together; token returned, or the existing open visit (waiting or with doctor) returned without a new row. After a visit is completed the patient can be added again (SQL 021). |
| Screen / entry | scr_clinic_visits_create; Create visit on patient search result or existing patient editor; stays under /staff/login. |
| Foreign-key navigation | Patient UUID -> own-clinic context -> visit -> queue; Back to patient search and View today’s queue. No user-supplied tenant. |

Happy path: search or register patient -> choose Create visit -> GET authorized context -> show identity, server date and last prior completed visit -> default New consultation -> staff confirms a type -> submit stable UUID -> RPC atomically creates visit and token -> display Today’s queue and the assigned number. Saving patient details alone does not create attendance.

![Figure 14: Staff: Add to queue, after choosing a patient from search (test data)](screenshots/add_to_queue.png)

![Figure 15: Staff: the same patient twice in one day (test data)](screenshots/queue_second_visit.png)

Returning-patient rule: as in the source design, any registered patient found by search can be added as a follow-up (SQL 017); Follow-up is selected by default and New consultation can be chosen.

Error/alternate paths: foreign/missing patient 404; missing migration 503; a visit of today that is still waiting or with the doctor is not repeated: the queue opens and that row is highlighted. A completed or cancelled visit does not block a new one. Same request UUID/payload returns the original record even if now cancelled. Changed payload under that UUID is 409. On uncertain response, preserve the original UUID/type, retry without automatic duplication, or reopen patient context to inspect saved state. Access loss/expiry clears private UI state.

| Layer 1: UI | Layer 2: business logic | Layer 3: trigger / API / JSON | Layer 4: database |
| --- | --- | --- | --- |
| Create visit row button; btn_patient_create_visit in editor; button; label Create visit; no placeholder | Own-clinic persisted patient only; no auto-visit on registration | Click GET /api/visits/patients/{patient_id}/context -> {patient,visit_date,has_previous_visits,last_completed_visit,default_visit_type,today_visit} | Configured Supabase public.clinic_patients.id UUID; clinic_visits.patient_id UUID; tenant filter on all reads. |
| ctrl_visit_type; select; Visit type; options New consultation/Follow-up | Required enum new/follow_up; Follow-up selected by default | Change before Create visit | clinic_visits.visit_type |
| btn_create_visit; submit; Create visit and add to queue; no placeholder | Staff permission; one open visit per patient/clinic/day; disable while sending; stable retry payload | onSubmit POST /api/visits {patient_id,visit_type,creation_request_id} -> 201 {created,visit,queue_entry} | RPC clinic_create_visit; clinic_visits UUID PK, tenant/patient FK, request UUID; queue UUID PK, tenant/visit/date FK, positive integer token; audit UUID/timestamps. All writes one transaction. |
| btn_view_queue; button; View today’s queue; no placeholder | Staff session required; show one panel | Click -> queue panel; GET /api/visits/queue?status=all&page=0 -> queue list | Own-clinic/current-day clinic_queue_entries joined to visit and patient; no navigation write. |
| btn_visit_patient_search; button; Back to patient search; no placeholder | Invalidate pending visit-context response | Client navigation only | No write; an already submitted accepted write may finish. |

Exact create request: {"patient_id":"<patient UUID>","visit_type":"new","creation_request_id":"<new request UUID>"}. Extra fields, tenant_id, visit_date, queue_number and actor IDs are forbidden. The backend derives clinic from validated identity; SQL derives Asia/Kolkata date and auth.uid().

```text
201 response:
{"created":true,
 "visit":{"id":"<visit UUID>","patient_id":"<patient UUID>","visit_date":"YYYY-MM-DD","visit_type":"new","status":"registered","version":1},
 "queue_entry":{"id":"<queue UUID>","queue_date":"YYYY-MM-DD","queue_number":1,"status":"waiting","version":1}}
Retry/existing: same shape; created:false; actual persisted type/status/version returned.
```

### 5.13 Doctor Consultation and Prescription (Built)

Built: the sheet, phrase buttons and Save (section 5.13.1, SQL 012), diagnosis suggestions, printing and editable phrases.

| Use case | Value |
| --- | --- |
| ID | UC-RX-001 |
| Actor | Doctor |
| Preconditions | Active doctor; patient registered; today's visit in the queue; CH-08 done. |
| Postconditions | Consultation notes and prescription saved against the visit. |

```text
Doctor opens Patient Intake -> selects patient from today's queue
  -> chief complaints, systemic illness, ocular surgical history
  -> visual acuity (PVA, BCVA), acceptance, anterior segment, fundus; each OD and OS
  -> impressions -> Rx -> advice
  -> Save to patient record -> Print or Save PDF
```

Rules and error paths: nothing to save unless chief complaints, impressions or Rx has text; the header also has Referred by; visual acuity is picked from PVA and BCVA lists; anterior segment has quick phrases for each eye (for example lid edema, madarosis, chalazion, stye); Rx and Advice continue on page 2 when page 1 is full; warn before clearing or leaving unsaved notes; a finalized prescription is not overwritten, a correction creates a new version; a stale version returns 409; another clinic returns 404.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_select_patient | Own clinic patient only | Opens search or today's queue | Read clinic_patients, clinic_visits |
| Complaint and history text areas | Free text; quick phrases append to the field | Typing or phrase click | clinic_consultations |
| OD and OS examination fields | Separate value for each eye; acuity chosen from a list | Change stores form state | clinic_consultations |
| ctrl_impressions, ctrl_rx, ctrl_advice | Rx is one medicine per line | Typing or suggestion | clinic_consultations |
| btn_save_record | Doctor only; one record per visit version | PUT consultation | clinic_consultations |

Data: clinic_consultations (section 7.1.3). Not built: a finalize step, and handwriting on the sheet.

### 5.13.1 Patient Intake, Part 1 (Built)

The doctor clicks a patient in today's list. The screen follows the source file: phrase buttons on both sides and the sheet in the middle. Fields: referred by, chief complaints, systemic illness and ocular surgical history, vision (PVA, BCVA, PR), acceptance (sphere, cylinder, axis, add), anterior segment and fundus per eye, impressions, Rx and advice. Save to patient record stores them for that visit; opening the patient again shows them. A save based on old notes is refused. API: GET and PUT /api/doctor/visits/{visit_id}/consultation. Table clinic_consultations (SQL 012), reached only through functions that allow an active doctor of the clinic. Diagnosis button: the panel lists up to ten possible diagnoses from the chief complaints and history, using the starter list and ranking rules of the source design (diagnosis_rules.json, diagnosis_rank.js); the doctor ticks and adds them to Impressions. Final diagnosis adds the ticked diagnoses to Impressions and shows their Rx and Advice lines as buttons at the sides; a click writes one line. The clinic can upload its own files (section 5.5) and edit the phrases (section 5.23.9).

Saving: notes are saved by themselves two seconds after typing stops, when the tab is left, and before another patient is opened or the doctor logs out; Save does it at once. They can be left unsaved only when saving fails. Print saves first.

![Figure 16: Patient Intake: patient bar, phrase buttons and the sheet on the clinic paper](screenshots/intake.png)

### 5.13.2 Earlier Visits (Built)

When a patient comes back, the doctor reads what was written before. A "Last visit" button with its date appears in the patient bar only when there are earlier notes. It opens a panel with up to 20 earlier visits, newest first. Nothing is filled in by itself: "Copy Rx and Advice" or "Copy everything" writes into today's boxes that are still empty, and never replaces what has been typed.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_history, panel of earlier visits | Doctor only; same clinic and patient; visits before today's; cancelled left out | GET /api/doctor/visits/{visit_id}/history | Function clinic_previous_consultations (SQL 019), read only |
| Copy Rx and Advice / Copy everything | Fills empty boxes only; saved only with Save to patient record | Click | None until saved |

Each earlier visit is a small date square (month and day); nothing is shown until a square is clicked, and the latest five are listed with an Older button. Staff see the same squares under a patient’s View / edit, with the visit type, status and medicines only (needs SQL 022).

![Figure 17: Earlier visits of a returning patient (test data)](screenshots/earlier_visits.png)

### 5.14 Possible Diagnosis and Rx Suggestion (Built with the starter list)

| Use case | Value |
| --- | --- |
| ID | UC-RX-002 |
| Actor | Doctor |
| Preconditions | A patient's sheet is open. |
| Postconditions | A ranked list is shown; only the doctor's choice is written to the record. |

```text
Read chief complaints and history -> match symptom names and synonyms, ignoring negated words
  -> read side (one or both eyes), onset and pain -> drop rows that contradict these
  -> score each diagnosis, add boosts from illness history -> show top 10
Doctor ticks -> Add to Impressions, or Final diagnosis
  -> Final diagnosis lists Rx and Advice of each diagnosis in the panel;
     a click adds a line, a second click removes it
```

Rules and error paths: the list only suggests; nothing is written to Rx without a doctor click; a diagnosis without saved lines says "No Rx saved". The starter list has medicine lines for few diagnoses and must be checked by an eye specialist before real use.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_diagnosis | Opens the suggestion panel; phrase buttons stay | Click; refreshes while typing | None (starter list in diagnosis_rules.json) |
| btn_add_impressions | Adds each name once | Click | Saved with the consultation |
| btn_final_diagnosis | Shows Rx and Advice lines per diagnosis | Click | Saved with the consultation |

Data: the starter list and ranking rules are those of the source design (diagnosis_rank.js). A clinic can replace them with its own files (section 5.5).

![Figure 18: Possible diagnosis panel](screenshots/diagnosis.png)

![Figure 19: Rx and Advice of the chosen diagnoses](screenshots/rx_advice.png)

### 5.15 Print, PDF and Prescription Paper (Built)

The clinic chooses its prescription paper: one of three ready A4 templates (Classic, Side panel, Simple) or its own JPG or PNG. Every item (patient details and each part of the notes) is a block that can be moved, resized, removed and added back. The same places are used on the intake screen and in print. Until a paper is saved, the Classic template is used.

| Use case | Value |
| --- | --- |
| ID | UC-RX-003 print; UC-RX-004 set clinic paper |
| Actor | Doctor |
| Preconditions | For printing: a patient's sheet is open. For upload: a JPG or PNG of the clinic's blank paper. |
| Postconditions | The notes print on one A4 page at the places of the paper. |

```text
Paper setup: click a template or drop a picture -> move / resize / remove items
  -> Save and use this paper (new version); clicking a template again restores it
Print: notes are saved first -> each item printed at its place
  -> an item that does not fit stops printing with a message
```

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| Template cards, file drop box | Doctor only; JPG or PNG up to 8 MB, content checked | POST /api/clinic/paper-formats; PUT /api/clinic/paper-formats/{id} | clinic_paper_formats (positions, SQL 013); picture in private storage |
| Saved versions | Earlier versions can be used again | PUT /api/clinic/paper-formats/current | One current version per clinic |
| ctrl_print_paper | Also prints the paper design, for plain paper | Click Print / Save PDF | None |

Data: positions are percentages of the page, so they are the same on every screen and on A4. A long Rx or Advice continues on a second page (section 5.23.4).

![Figure 20: Paper setup: templates and movable items](screenshots/paper_setup.png)

![Figure 21: Printed A4 page (Classic template, test data)](screenshots/printed_page.png)

### 5.16 Pages and Login Session (Built)

Login pages (/login, /staff/login) and dashboard pages (/doctor, /staff) are separate. After login the token and its end time are kept in the browser's session storage for that tab only, so a refresh stays signed in on the same screen. Closing the tab, signing out or the token ending removes it. The password is never stored. Every data request is still checked by the server.

### 5.17 Password Change, Password Reset and Staff Disable (Built)

| Use case | Actor | Behaviour |
| --- | --- | --- |
| UC-AUTH-004 Change own password | Doctor or staff | Current password, new password and confirmation on My account. The current password is checked first. |
| UC-AUTH-005 Forgot password | Doctor | User ID, recovery code and new password on the login page. The code works once and a new one is shown. |
| UC-STAFF-002 Reset staff password | Doctor | Clinic staff -> Reset password. Only staff of the doctor's own clinic. |
| UC-STAFF-003 Disable or enable staff | Doctor | A disabled account is refused at login and at every protected request. Records it created are kept. |

| Endpoint | Request | Permission |
| --- | --- | --- |
| POST /api/account/password | {current_password,new_password} | Signed-in doctor or staff, own account |
| POST /api/account/recovery-code | {current_password} | Doctor, own account |
| POST /api/auth/forgot | {login_id,recovery_code,new_password} | No login; one answer for every failure |
| PUT /api/staff/{user_id}/password | {new_password} | Doctor; staff member of own clinic |
| PUT /api/staff/{user_id}/active | {is_active} | Doctor; staff member of own clinic |

Rules: new passwords have 8–128 characters with a letter and a number. Passwords stay in Supabase Auth and are never returned or logged. The recovery code has 16 random characters; only its hash is stored (SQL 028). A staff account of another clinic returns 404. A staff member who forgot the password asks the doctor.

![Figure 22: Doctor: reset or disable a staff login (test data)](screenshots/staff_accounts.png)

![Figure 23: My account: change password and make a recovery code (test data)](screenshots/my_password.png)

![Figure 24: Doctor login: forgot password with the recovery code](screenshots/forgot_password.png)

### 5.17.1 Forgot Password by Email OTP (Future)

| Use case | Value |
| --- | --- |
| ID | UC-AUTH-005 |
| Actor | Doctor; staff who have a verified email |
| Preconditions | A verified email is stored for the account. |
| Postconditions | New password set; the old password no longer works. |

```text
Forgot password -> enter User ID -> one-time code sent to the registered email
  -> enter code and new password -> password changed -> sign in
```

Rules: the reply is the same whether or not the User ID exists; a code is single use, expires in a few minutes, and attempts and resends are limited. Staff without an email are reset by the doctor (section 5.17). Login by email OTP can be added later on the same mechanism.

Needed changes: collect and verify the doctor's email at signup. Accounts now use an internal non-deliverable email alias in Supabase Auth, so either the alias is replaced by the real email or the application sends the code to a separately stored email.

Planned API: POST /api/auth/forgot-password {login_id}; POST /api/auth/reset-password {login_id,code,new_password}.

### 5.18 Changes Required in Built Modules

These changes are needed in the built screens and APIs. CH-01 to CH-07, CH-14 and CH-15 are built; CH-12 is built and the logo is kept (SQL 007 and 008 add the new columns); the rest are not. Patient fields (CH-01 to CH-06) are confirmed. CH-12 and CH-14 were added on 29 December 2026; CH-15 to CH-17 on 30 December 2026 to match the source file. CH-13 (add page) was withdrawn on 30 December 2026: Rx and Advice already continue on page 2 automatically.

| Change | Built today | Required | Frontend | Backend and database |
| --- | --- | --- | --- | --- |
| CH-01 Gender | Not captured | Male / Female / Other, optional | staff_dashboard.html, patient_search.js / patient_form.js | patients/schemas.py, routes.py; new column; update registration function |
| CH-02 Village or town | Only optional address | Required village or town; keep address optional | staff_dashboard.html, patient_search.js / patient_form.js | Same files; new column |
| CH-03 Mobile number | Optional, 7–15 digits | Required 10-digit Indian mobile starting 6–9; +91, 91 or 0 prefix removed | staff_dashboard.html, patient_search.js / patient_form.js | patients/schemas.py; existing rows kept, rule applied to new and edited records |
| CH-04 Aadhaar | Not captured | Optional; only the last 4 digits are entered and saved; staff can search by them; not used to find duplicates | staff_dashboard.html, patient_search.js / patient_form.js | New column aadhaar_last4 |
| CH-05 Patient number | P- plus 16 hexadecimal characters | Date ddmmyyyy plus daily sequence, for example 2712202601 | Display only | Clinic-scoped daily counter inside the registration transaction; existing numbers unchanged |
| CH-06 Search | Name, phone or patient number | Also search by surname; village is shown in results but not searched | staff_dashboard.html, patient_search.js / patient_form.js | patients/routes.py |
| CH-07 Queue after registration | Separate Create visit step | New patient is added to today's queue on registration | patient_search.js / patient_form.js, visits.js | Single transaction for patient, visit and queue |
| CH-08 Doctor access to patients and queue | Staff only | Doctor reads patients, visits and queue of own clinic for consultation | Doctor workspace in doctor_dashboard.html | patients and visits routes; row level security policies |
| CH-09 Clinic and doctor details on print | Doctor name, clinic name, address, phone and logo stored; header and receipt use the signed-in clinic | Print every header and receipt from the signed-in clinic and doctor; no fixed text | doctor_register.html, prescription screen | Add qualification, speciality and registration number to the doctor profile |
| CH-10 Remote doctor role (deferred) | Roles are doctor and staff | Add remote doctor role when telemedicine is taken up | Login routing | core/dependencies.py, staff creation, role constraint in the database |
| CH-11 Email for recovery | Not collected | Verified email at doctor signup, optional for staff | doctor_register.html, register.js | registration routes; profile column; Supabase Auth settings |
| CH-12 Prescription paper | Doctor uploads a clinic logo | Doctor also uploads the clinic's own Rx paper, used when printing. The logo stays: it is asked at registration and shown on the login pages and dashboards | prescription paper screen, login and registration pages | clinic_paper_formats table (built) |
| CH-14 Remove search while registering | Register patient searches for matches while details are typed | No search on the registration form; use Search patients. Duplicate check on Save stays | patient_search.js / patient_form.js, staff_dashboard.html, patients.css | Remove POST /api/patients/matches and its schema; no database change |
| CH-15 Surname required | Optional | Required, as in the source file; existing rows kept | staff_dashboard.html, patient_search.js / patient_form.js | patients/schemas.py |
| CH-16 Follow-up (built) | Needed an earlier completed visit | Any registered patient can be added to today's queue as follow-up | visits.js | SQL 017 |
| CH-17 Duplicate patient rule | Same name with same birth details or phone | Same mobile number with same first name and surname | patient_search.js / patient_form.js | New registration function, after CH-03 and CH-15 |

Accounts stay in Supabase Auth and records in PostgreSQL with clinic isolation.

### 5.19 Dispense Medicine (Built)

| Use case | Value |
| --- | --- |
| ID | UC-DSP-001 |
| Actor | Staff |
| Preconditions | A prescription with text in the Rx box is saved (SQL 022 applied). |
| Postconditions | Given medicines recorded with quantity, time and staff member. |

```text
Search patients -> Dispense -> choose the prescription (by date) -> tick medicines
  -> enter quantity -> Dispense -> line marked with date and staff name -> history shown
```

Rules: each line of the Rx box is one medicine, with the dosage after a dash; bullet and Review lines are left out. At least one medicine; quantity 1 to 9999; a prescription line is given once; the ticked lines are saved together or not at all. Staff receive the Rx box only, not the doctor's other notes. No stock is kept.

API: GET /api/dispensing/patients/{patient_id}; POST /api/dispensing {visit_id, items: [{medicine, dose, quantity}]}.

![Figure 25: Staff: Dispense medicine (test data)](screenshots/dispense.png)

### 5.20 Billing and Receipt (Built)

| Use case | Value |
| --- | --- |
| ID | UC-BILL-001 |
| Actor | Staff |
| Preconditions | Registered patient; SQL 024 and 025 applied. |
| Postconditions | A numbered bill is saved and its receipt can be printed. |

```text
Bill (search result or completed queue row) -> enter consulting, procedure, medicine charges
  -> total shown -> Generate Bill -> receipt -> Print receipt -> listed under Earlier bills
```

Rules: amounts in rupees with at most two decimals, none negative, total above zero. Bill number BILL-yyyymmdd-0001, counted for each clinic and day. The same request sent twice makes one bill. A wrong bill can be corrected or deleted by staff (SQL 025). A correction keeps the amounts before it, with who and when; a deleted bill stays listed, struck through, and is left out of all totals. Nothing is erased. The receipt shows the clinic's name, address and phone from registration.

API: GET /api/billing/patients/{patient_id}; POST /api/billing {patient_id, request_id, consultation, procedure, medicine}; PUT /api/billing/{bill_number} {version, three charges}; POST /api/billing/{bill_number}/delete {version}. A stale version returns 409.

![Figure 26: Staff: earlier bills, one corrected and one deleted (test data)](screenshots/bill.png)

### 5.21 Daily Report, Patient History, End of Day and Backup (Built)

| Use case | Value |
| --- | --- |
| ID | UC-REP-001 daily report; UC-REP-002 patient history; UC-REP-003 end of day and backup |
| Actor | Staff for the daily report; doctor for history, end of day and backup |
| Preconditions | SQL 027 applied. |
| Postconditions | Totals or history shown and downloadable. |

```text
Daily report (staff): choose date -> medicines dispensed and bills with totals -> Excel
Patient history (doctor): find patient -> every visit with notes, medicines and bills -> Excel
End of day (doctor): day counts, visits without a workup, changed bills -> Excel or backup
```

Rules: dates use Asia/Kolkata; only own clinic rows. Staff never receive the doctor's notes. Deleted bills are listed and not counted. Text typed by people is written to Excel as text, never as a formula. The backup is one file with patients, visits, notes, medicines and bills; it is a copy to keep and cannot be loaded back.

API: GET /api/reports/day, /api/reports/day/excel (staff); GET /api/records/patients, /api/records/patients/{patient_id} and its /excel, /api/records/day, /api/records/excel, /api/records/backup (doctor).

![Figure 27: Staff: daily report (test data)](screenshots/daily_report.png)

![Figure 28: Doctor: patient history (test data)](screenshots/patient_history.png)

![Figure 29: Doctor: end of day (test data)](screenshots/end_of_day.png)

### 5.22 Remote Ophthalmology (Deferred)

Not part of the first release. The design is kept for later.

| Use case | Value |
| --- | --- |
| ID | UC-TM-001 send case; UC-TM-002 decide case |
| Actor | Remote doctor and main doctor |
| Preconditions | CH-10 approved; patient registered by the remote doctor. |
| Postconditions | Case is answered with a prescription or a request for physical examination. |

```text
Remote doctor -> patient -> complaints and history -> eye photo + anterior segment photo
  -> submit (status New)
Main doctor -> opens case -> suggestions -> Final diagnosis with Rx and advice (Prescribed)
                                     or -> Physical examination (Call for exam)
Remote doctor -> sees the answer -> prints; main doctor may open a ready WhatsApp message
```

Rules and error paths: both photos and a chief complaint required; photo JPG or PNG, at most 15 MB, shorter side at least 600 pixels, not too dark, bright or blurred; a remote doctor sees only patients and cases they created; a decided case is closed.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_take_photo, btn_select_photo, btn_upload | Quality check | Camera or gallery | Private photo storage |
| btn_submit_case | All required items present | POST case | clinic_telemedicine_cases |
| btn_send_prescription, btn_call_for_exam | Main doctor; case still New | PATCH case | Status, decision, actor and time |

Planned API: POST and GET /api/telemedicine/cases; PATCH /api/telemedicine/cases/{id}/decision.

Data: Photos are sensitive health data: private storage, short-lived access links, clinic isolation.

### 5.23 Other Features from the Source File

The source file is the single-page EyeNova application. These features are in it; each heading says whether it is built. It keeps records in one browser; EyeNova keeps them per clinic in the database.

#### 5.23.1 Speak (Built)

On Patient Intake the doctor clicks a box on the paper (Chief complaints, Systemic illness, Ocular surgical history, Anterior segment, Rx or Advice), presses Speak and speaks. The matching phrases are written straight into that box; the patient bar says what was written and offers Undo. Clicking another box moves the listening there. A phrase said after no, not or without is not written; a phrase the model was unsure of is written and marked "Please check". The microphone can still miss "no", so the doctor reads the sheet before printing. Words the model does not have, including most medicine names, cannot be heard; the bar says how many phrases of the box that is. The Vosk library (Indian English small model, about 36 MB) runs inside the browser, so no sound leaves the computer. It listens only for a limited list: the phrase buttons, the symptoms of the diagnosis file and durations, or the advice lines of the Rx file.

![Figure 30: Doctor: Speak writes into the chosen box (test speech)](screenshots/voice.png)

#### 5.23.2 Rx Dose Bar (Built)

Under the Rx box, for the medicine line being written: how often (OD, BD, TDS, QID, 5X or STAT for tablets and syrups; 1 to 8 times a day for drops; OD or BD for injections), number of days, weeks or months, ml for syrups, route for injections and food timing for tablets and syrups. The choice is written into that line after a dash, so that Dispense shows the medicine and the dosage separately. The doctor can still type freely.

![Figure 31: Dose bar under the Rx box (test data)](screenshots/dose_bar.png)

#### 5.23.3 Suggestions While Typing (Built in the prescription)

While the doctor types in Chief complaints, Systemic illness, Ocular surgical history, Anterior segment, Rx or Advice, up to six matching phrases of that box appear under the line: those beginning with the typed letters first, then those with a word beginning with them. Tab or a click takes the marked one, the arrows choose (then Enter), Esc closes. The phrases are the same list Speak uses. Nothing opens when a phrase button or Speak writes. Not built: suggestions of names and villages in patient registration.

![Figure 32: Suggestions while typing (test data)](screenshots/typing.png)

#### 5.23.4 Writing and Page Settings (Built)

Aa Fonts sets one font and size for the printed headings and one for the doctor's writing; the choice is remembered on that computer. Rx and Advice that do not fit on page 1 continue on page 2 at print time. Page 2 is the same paper, with the same heading and patient details, and each text continues in its own column from where the notes begin. Any other box that is too small, or text too long for two pages, is refused before printing. Print / Save PDF uses the browser's print window.

![Figure 33: Fonts for headings and writing (test data)](screenshots/fonts.png)

![Figure 34: A long prescription printed on two pages (test data)](screenshots/second_page.png)

#### 5.23.5 Prescription Paper Set-up

Built; see section 5.15. Still planned from the source design: cutting the sheet out of a photo taken on a table.

#### 5.23.6 Open a Saved Prescription (Planned)

Open patient brings back the last saved prescription as the doctor left it. On the same day it updates that visit; a prescription from an earlier day is only a starting point for a new visit.

#### 5.23.7 Phone Layout

Patient intake is usable on a phone as one column, with large controls.

#### 5.23.8 Photo Capture and Photo Check (with remote ophthalmology, deferred)

A guided camera takes the eye and anterior segment photos and improves sharpness without painting anything in. A photo check suggests possible findings such as cataract, pterygium or red eye. It is a suggestion only and not a diagnosis; the doctor decides. The original photo is always kept.

#### 5.23.9 Edit Phrases (Built)

Edit phrases on Patient Intake: a click removes a phrase, + Add adds one, Starter list puts the original phrases back. The list is saved for the clinic (SQL 029), so it is the same on every computer. Boxes that were not changed show the starter phrases. API: GET /api/doctor/phrases; PUT /api/doctor/phrases/{box} {items or null}.

![Figure 35: Editing the phrase buttons (test data)](screenshots/edit_phrases.png)

## 6. REST API Contracts and Backend Responsibilities

| Method / endpoint | Request | Success | Permission |
| --- | --- | --- | --- |
| POST /api/auth/register | {full_name,login_id,password,clinic_name,clinic_address?,clinic_phone_number?,logo_base64?}; extra fields rejected | 201: message,user,clinic,role:doctor; sign in separately | Public; creates a new clinic and its doctor only; no caller role or tenant accepted |
| POST /api/auth/login | {login_id,password} | 200: access_token, token_type, expires_in, user, clinic, role, one membership entry | Active account; credentials verified by Supabase |
| GET /api/auth/me | Authorization: Bearer <token> | 200: user, clinic, role, one membership entry | Active own account + exactly one active clinic |
| GET /api/staff | Bearer only; tenant_id query rejected | 200: {staff:[...]} | Clinic doctor only |
| POST /api/staff | {full_name,login_id,password}; extra fields forbidden | 201: {user,tenant_id,role:staff} | Clinic doctor only; tenant_id derived server-side |
| GET /api/clinic/logo | Bearer | 200: {logo_base64:null or data URL} | Own clinic doctor/staff |
| PUT /api/clinic/logo | JSON {logo_base64}; streamed body bounded | 200: normalized {logo_base64} | Own clinic doctor only |
| GET /health/db | No input | 200: connected, or 503 | Local prototype health endpoint; reads one ID from three tables |
| GET /api/doctor/todays-opd | Bearer | 200 counts and today's patients | Clinic doctor only |
| GET /api/doctor/visits/{visit_id}/history | Bearer | 200 {visits} newest first | Clinic doctor only |
| GET, PUT /api/doctor/visits/{visit_id}/consultation | PUT {version,notes} | 200 notes / {version}; 409 if changed | Clinic doctor only |
| GET, POST /api/clinic/paper-formats; PUT /current, /{id}; GET /{id}/image | POST {image_base64,file_name,area,positions} | 200/201 {paper} or list | Clinic doctor only |
| GET, POST /api/doctor/rule-files; PUT /current; POST /rx-entry, /dx-entry; GET /{id}/file | POST {kind,file_name,file_base64} or one entry | 200/201; 422 lists the rows to correct | Clinic doctor only |
| GET /api/patients | Bearer; q 2–100 characters (name, village, mobile or Patient ID), page 0–400 | 200 {patients:[...],page,has_more}; 25 rows/page | Active staff in exactly one clinic; user-token RLS + explicit tenant filter |
| POST /api/patients | Bearer; patient fields, registration_request_id UUID, allow_possible_duplicate false by default | 201 {patient}; replaying same key returns original row | Same-clinic staff; database RPC authorizes tenant and performs locked duplicate/retry checks |
| GET /api/patients/{patient_id} | Bearer; UUID path | 200 {patient}; 404 if foreign/missing | Own-clinic staff only |
| PUT /api/patients/{patient_id} | Full editable fields + expected_version positive integer | 200 {patient}; 409 if stale; 404 if foreign/missing | Own-clinic staff; identity/audit/request fields cannot be supplied |
| GET /api/visits/patients/{patient_id}/context | Bearer; patient UUID; no tenant/body | 200 {patient,visit_date,has_previous_visits,last_completed_visit,default_visit_type:"follow_up",today_visit}; 404 foreign/missing | Active same-clinic staff |
| POST /api/visits | {patient_id,visit_type:"new"/"follow_up",creation_request_id:UUID} | 201 {created:boolean,visit,queue_entry}; existing returns created:false | Active same-clinic staff; atomic authorized RPC |
| GET /api/visits/queue | Bearer; status all/waiting/called/completed/cancelled, page 0–400 | 200 {queue:[{queue_entry,visit,patient}],queue_date,page,has_more}; 25 rows/page | Active same-clinic staff; explicit tenant/date + RLS |
| POST /api/visits/queue/{queue_id}/remove | {expected_version} | 200 cancelled visit and queue entry; 409 with the reason | Active same-clinic staff |
| GET, POST /api/dispensing | POST {visit_id,items} | 200/201 | Active same-clinic staff |
| POST /api/billing; PUT /{bill_number}; POST /{bill_number}/delete | Charges; version | 201/200; 409 if changed | Active same-clinic staff |
| GET /api/reports/day and /excel | day | 200 rows or {file_name,file_base64} | Active same-clinic staff |
| GET /api/records/... (patients, day, excel, backup) | q, day, scope | 200 records or file | Clinic doctor only |
| GET /api/doctor/phrases; PUT /{box} | {items} or {items:null} | 200 | Clinic doctor only |
| POST /api/account/password, /recovery-code; POST /api/auth/forgot | Section 5.17 | 200; 422 if wrong | Own account; forgot needs no login |
| PUT /api/staff/{user_id}/password, /active | Section 5.17 | 200; 404 if not own staff | Clinic doctor only |
| PATCH /api/doctor/queue/{queue_id}/status | {status,expected_version:positive strict integer} | 200 {created:false,visit,queue_entry}; stale/historical 409 | Clinic doctor only (SQL 015); atomic |

Database target: the configured Supabase project, public application schema plus managed auth schema. Physical database name and live clinical catalog have not been independently inspected. No API key or actual access token is reproduced here.

### 6.1 Common error handling

| HTTP | Meaning |
| --- | --- |
| 400 | Caller attempts clinic selection in staff-list query. |
| 401 | Missing/invalid/expired token or generic login credential failure. |
| 403 | Wrong role, inactive clinic/account/membership, zero/multiple clinic assignments or unavailable own clinic. |
| 404 | Patient or queue entry is missing or belongs to another clinic. |
| 409 | Duplicate User ID, possible duplicate patient, stale record version, changed retry payload or historical-day queue edit. |
| 413 / 415 | Logo/body size or request media-type rejection. |
| 422 | Input validation, ineligible follow-up or invalid queue status change; rejected input is stripped from error payloads so passwords/images are not echoed. |
| 429 / 503 | Provider throttling or sanitized dependency/storage/configuration failure. |

### 6.2 Common Rules for All APIs

Every endpoint, built or planned, derives the clinic from the signed-in user, rejects tenant_id in the request, checks the role on the server and uses the error codes in section 6.1.

## 7. Database Tables and Relationships

The current implemented database design includes managed authentication, the public identity/clinic tables, clinic_patients, clinic_visits and clinic_queue_entries. This chapter provides their constraints and relationships. Section 7.2 keeps earlier table designs that were not built.

### 7.1 Current identity and clinic schema

#### public.saas_tenants

One clinic/customer; existing name/slug/status plus the bounded logo extension.

| Column | Type | Constraint / purpose |
| --- | --- | --- |
| id | UUID | PK; generated clinic ID |
| tenant_name | VARCHAR(150) | Required nonblank clinic name |
| tenant_slug | VARCHAR(50) | Unique organization code made by the server |
| is_active | BOOLEAN | Default true; disabled clinic cannot use protected features |
| created_at | TIMESTAMPTZ | Creation timestamp |
| logo_base64 | TEXT NULL | Migration 002; normalized WebP data URL; max 349,551 encoded ASCII bytes and 262,144 decoded bytes |
| address | VARCHAR(1000) NULL | Migration 003; optional clinic address; application trims input |
| phone_number | VARCHAR(25) NULL | Migration 003; optional clinic contact; application checks 7–15 digits with common separators |

#### public.auth_users

Application profile; UUID deliberately matches the managed Auth identity.

| Column | Type | Constraint / purpose |
| --- | --- | --- |
| id | UUID | PK and FK -> auth.users.id, ON DELETE CASCADE |
| login_id | VARCHAR(30) | Globally unique lowercase visible User ID |
| full_name | VARCHAR(150) | Required nonblank display name |
| is_active | BOOLEAN | Default true; application access check |
| created_at | TIMESTAMPTZ | Creation timestamp |

#### public.auth_memberships

One assignment per account; many accounts can belong to a clinic.

| Column | Type | Constraint / purpose |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | FK -> saas_tenants.id |
| user_id | UUID | FK -> auth_users.id; UNIQUE after migration 001 |
| role | VARCHAR(20) | doctor or staff; server fixes staff during staff creation |
| is_active | BOOLEAN | Default true; assignment must be active |
| created_at | TIMESTAMPTZ | Creation timestamp |

Managed auth.users stores credentials through supported Supabase Auth APIs. The application does not add a password/password_hash column to public.auth_users. RLS/read grants and server role checks are part of the auth prototype; no clinical-table policies are implied.

```text
auth.users.id = public.auth_users.id
  -> auth_memberships.user_id [unique account assignment]
  -> auth_memberships.tenant_id -> saas_tenants.id
```

### 7.1.1 Current Patient Table and SQL Migration 004

Migration 004 supplies public.clinic_patients, access helper, RLS policies, audit trigger and clinic_register_patient RPC. Existing unscoped patient tables cause a safe abort rather than automatic backfill, reassignment or deletion.

| Column / constraint | Type | Purpose |
| --- | --- | --- |
| id | UUID | PK; generated permanent internal patient ID |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; restrictive delete; verified clinic ownership |
| patient_number | VARCHAR(30) | Patient ID: the date (ddmmyyyy) and that day's count, for example 3112202601 (SQL 008); UNIQUE(tenant_id,patient_number) |
| first_name / surname | VARCHAR(100) | First required/nonblank; surname optional |
| date_of_birth | DATE NULL | Exact DOB, or estimated birth year; future/invalid range rejected |
| estimated_birth_year | SMALLINT NULL | Approximate year, or exact DOB; age not stored |
| gender | VARCHAR NULL | male, female or other; optional (SQL 007) |
| village | VARCHAR NULL | Village or town; required on registration (SQL 007) |
| aadhaar_last4 | VARCHAR(4) NULL | Last four digits only, optional (SQL 008); the full number is never stored |
| phone_number | VARCHAR(15) NULL | 7–15 normalized digits; families may share; not unique |
| address | VARCHAR(1000) NULL | Optional address |
| search_name | TEXT generated | Lowercase first name + surname, used for search; not editable |
| registration_request_id | UUID NOT NULL | Generated client retry key; UNIQUE(tenant_id,registration_request_id); immutable |
| version | BIGINT NOT NULL | Starts at 1; trigger increments; API edits require expected_version |
| created_at / updated_at | TIMESTAMPTZ | DB stamps creation/latest correction time |
| created_by_user_id / updated_by_user_id | UUID NOT NULL | FK public.auth_users.id ON DELETE RESTRICT; DB stamps authenticated staff identity |
| Composite identity | UNIQUE(tenant_id,id) | Same-clinic child FK target for clinic_visits. |

RLS/access: helper clinic_can_manage_patients checks auth.uid(), active profile/clinic/membership, staff role and exactly one membership including inactive rows. Only own-clinic SELECT and UPDATE are allowed to authenticated staff. Anonymous access and direct INSERT/DELETE are revoked. INSERT is through the narrowly granted SECURITY DEFINER RPC with explicit authorization; it uses a fixed empty search_path. Backend searches/reads/updates use the verified user-token client, so RLS remains effective alongside explicit tenant filters. Service-role APIs are not used for patient CRUD.

Transactions/integrity: clinic_register_patient serializes candidates by clinic + normalized full name, checks exact birth details OR the same nonblank phone, and checks the retry key. A candidate produces P0002/HTTP 409 unless explicitly confirmed separate. Install 004 followed by 005 to obtain this behavior. The scripts were tested in temporary PostgreSQL; no live execution is claimed.

Example: Patient P-6A9D2C3E4F507182, Priya Sharma, DOB 1990-01-01, family phone 9876543210. Clinic A staff can view/edit; Clinic B staff receive no matching row. Connections: tenant_id -> saas_tenants.id; created/updated actor -> auth_users.id; clinic_visits uses a same-clinic composite foreign key to this patient. Same phone for a second family member is allowed.

Date conventions: current supported clinic date/timezone is Asia/Kolkata. Exact DOB and estimated-year rules allow the current birth year through 130 birth years earlier. Approximate age is converted to estimated birth year; this does not imply a known birthday. Search names are literal contains matches; probabilistic identity scoring and automatic duplicate merges are deferred. Readable patient numbers use random identifiers, not a daily counter.

### 7.1.2 Current Visit and Queue Tables — SQL 006

Database: configured Supabase PostgreSQL project, public schema. saas_master / db_tenant_<slug> physical databases are not implemented; this deployment uses strict tenant_id enforcement with RLS. No verified physical database name is asserted. SQL 006 requires 004/005 and is transactional/rerunnable for its own schema. Incompatible existing unscoped tables abort; no backfill, reassignment or deletion occurs. Exact script path: db/migrations/006_clinic_visits_and_queue.sql.

public.clinic_visits — attendance header; one patient may have many visits across days.

| Column / constraint | Data type | Purpose / rule |
| --- | --- | --- |
| id | UUID PK default gen_random_uuid() | Permanent visit identifier |
| tenant_id | UUID NOT NULL FK saas_tenants.id | Clinic owner; ON DELETE RESTRICT |
| patient_id | UUID NOT NULL | FK (tenant_id,patient_id) -> clinic_patients(tenant_id,id), RESTRICT |
| visit_date | DATE NOT NULL | Set by RPC to current Asia/Kolkata day |
| visit_type | VARCHAR(20) NOT NULL | CHECK new/follow_up; any registered patient can be a follow-up (SQL 017) |
| status | VARCHAR(25) NOT NULL default registered | CHECK registered/in_consultation/completed/cancelled |
| creation_request_id | UUID NOT NULL | UNIQUE(tenant_id,creation_request_id); retry payload checked |
| version | BIGINT NOT NULL default 1 | Positive; incremented during status updates |
| created_at / updated_at | TIMESTAMPTZ NOT NULL default now() | RPC updates latest-change time |
| created_by_user_id / updated_by_user_id | UUID NOT NULL | FK auth_users.id ON DELETE RESTRICT; actor auth.uid() |
| Composite keys | UNIQUE(tenant_id,id); UNIQUE(tenant_id,id,visit_date) | Queue same-tenant/date FK target |
| One open visit a day | Partial UNIQUE(tenant_id,patient_id,visit_date) | WHERE status NOT IN (cancelled, completed): after a completed visit the patient can come again (SQL 021) |
| History index | (tenant_id,patient_id,visit_date DESC) | Latest earlier completed-visit lookup |

public.clinic_queue_entries — the waiting token for a visit; one visit has exactly one queue entry through the supported RPC. Privileged direct SQL must preserve that invariant.

| Column / constraint | Data type | Purpose / rule |
| --- | --- | --- |
| id | UUID PK default gen_random_uuid() | Queue-entry identifier |
| tenant_id | UUID NOT NULL FK saas_tenants.id | Owner; restrictive delete |
| visit_id | UUID NOT NULL | Unique per tenant/visit |
| queue_date | DATE NOT NULL | FK (tenant_id,visit_id,queue_date) -> clinic_visits(tenant_id,id,visit_date), RESTRICT |
| queue_number | INTEGER NOT NULL CHECK > 0 | UNIQUE(tenant_id,queue_date,queue_number); clinic/day generated token |
| status | VARCHAR(20) NOT NULL default waiting | CHECK waiting/called/completed/cancelled; no skipped state in current implementation |
| version | BIGINT NOT NULL default 1 CHECK > 0 | Optimistic concurrency token |
| added_at / updated_at | TIMESTAMPTZ NOT NULL default now() | Creation/latest status times |
| added_by_user_id / updated_by_user_id | UUID NOT NULL FK auth_users.id | Stable staff actor; auth.uid(); restrictive delete |

RLS and functions: clinic_can_manage_visits delegates to the existing staff/patient permission helper (active user/profile/clinic, staff role, exactly one membership including inactive rows). Authenticated gets own-clinic SELECT only; anon and direct authenticated writes are revoked. SECURITY DEFINER RPCs use fixed empty search_path, authorize before accessing data, and are granted only to authenticated. Internal clinic_visit_result is not callable by client roles. Secret/service-role access is not used by visit APIs.

Atomic creation: clinic_create_visit takes an advisory transaction lock keyed by clinic + Asia/Kolkata day; checks retry identity/payload, patient ownership, today’s existing visit, follow-up eligibility; inserts visit; allocates max(queue_number)+1 under that lock; inserts queue; returns both. Transaction failure rolls both rows back. No counter table is needed at this scale. Hash collisions can serialize unrelated clinic/day writes but cannot mix their filtered data. Unique constraints are the final integrity guard.

Atomic transitions: clinic_set_queue_status locks own queue row FOR UPDATE, checks clinic date/expected_version/allowed transition, then updates both status/version/actor/time fields. Other staff using an older version get a conflict. No automatic ordering changes, token reuse, delete or completed/cancelled reopening occurs.

Example: clinic A patient P-EXAMPLE -> visit UUID V (new, registered, today) -> queue UUID Q (token 1, waiting, same date). Call changes Q to called and V to in_consultation together. Complete changes both to completed. Clinic B can independently issue token 1 but cannot read or reference A’s patient/visit/queue.

Implementation limits: one open visit per patient at a time; a patient may come again the same day after a completed visit; one clinic-wide queue; no facility/doctor assignment; India timezone fixed; any registered patient can be a follow-up (SQL 017), not medical episode classification. Staff must confirm actual consultation completion; this flag does not record a diagnosis or prescription.

### 7.1.3 Prescription, Paper and File Tables (Built)

These tables exist and are used by the application. Each row belongs to one clinic.

#### clinic_consultations

Doctor notes for one visit.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| visit_id | UUID NOT NULL | FK (tenant_id,visit_id) -> clinic_visits |
| version | INTEGER NOT NULL | Goes up on each save; an old version cannot overwrite |
| referred_by | TEXT | Printed with the notes |
| chief_complaints, systemic_history, ocular_history | TEXT | Entered text and quick phrases |
| pva_od, bcva_od, pr_od, pva_os, bcva_os, pr_os | TEXT | Vision per eye |
| acc_od_sph, acc_od_cyl, acc_od_axis, acc_os_sph, acc_os_cyl, acc_os_axis, acc_add | TEXT | Distance acceptance per eye, and Add |
| anterior_od, anterior_os, fundus_od, fundus_os | TEXT | Examination per eye |
| impressions, rx, advice | TEXT | Doctor entries |
| doctor_user_id | UUID NOT NULL | FK auth_users.id |
| updated_at | TIMESTAMPTZ | Last change |
| created_at | TIMESTAMPTZ | Automatic |

#### clinic_paper_formats

Clinic prescription paper.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| version | INTEGER NOT NULL | Unique per clinic |
| file_name | VARCHAR(200) NOT NULL | Name of the uploaded picture |
| storage_path | TEXT NOT NULL | Private image location |
| area_left, area_top, area_width, area_height | NUMERIC(5,2) | Empty area of the paper, in percent |
| positions | JSONB NOT NULL | Where each item stands, in percent of the page (SQL 013) |
| is_current | BOOLEAN NOT NULL | One current format per clinic |
| uploaded_by_user_id | UUID NOT NULL | FK auth_users.id |
| created_at | TIMESTAMPTZ | Automatic |

#### clinic_rule_files

Uploaded diagnosis and Rx files with every version (SQL 018). Backend only.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| kind | VARCHAR(2) NOT NULL | dx or rx |
| version | INTEGER NOT NULL | Unique per clinic and kind; the built-in file is version 1 |
| file_name | VARCHAR(200) NOT NULL | Uploaded file |
| file_base64 | TEXT NOT NULL | The workbook, for download |
| rules | JSONB NOT NULL | Checked rows used by the diagnosis panel |
| is_current | BOOLEAN NOT NULL | At most one per clinic and kind |
| uploaded_by_user_id | UUID NOT NULL | FK auth_users.id |
| created_at | TIMESTAMPTZ | Automatic |

#### clinic_daily_counters

Patient and bill numbers that restart each day. Primary key: tenant_id, counter_kind, counter_date.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| tenant_id | UUID NOT NULL | FK saas_tenants.id |
| counter_kind | VARCHAR(20) NOT NULL | patient or bill |
| counter_date | DATE NOT NULL | Asia/Kolkata date |
| last_number | INTEGER NOT NULL | Increased inside the same transaction as the record |

#### clinic_dispensings

Medicines given from a saved prescription (SQL 022).

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| visit_id | UUID NOT NULL | FK (tenant_id,visit_id) -> clinic_visits |
| medicine | TEXT NOT NULL | As written in the Rx box |
| dose | TEXT NOT NULL | Dosage after the dash, or empty |
| quantity | INTEGER NOT NULL | 1 to 9999 |
| dispensed_at | TIMESTAMPTZ | Time given |
| dispensed_by_user_id | UUID NOT NULL | FK auth_users.id |
| Once per line | UNIQUE(tenant_id,visit_id,medicine,dose) | Cannot be recorded twice |

#### clinic_bills

Bills of a patient (SQL 024).

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| patient_id | UUID NOT NULL | FK (tenant_id,patient_id) -> clinic_patients |
| bill_number | VARCHAR(30) | BILL-yyyymmdd-0001, unique per clinic |
| consultation_charge, procedure_charge, medicine_charge | NUMERIC(12,2) | Rupees, not negative |
| total_amount | NUMERIC(12,2) | Calculated by the database; above zero |
| creation_request_id | UUID NOT NULL | Unique per clinic; a repeat makes no second bill |
| billed_by_user_id | UUID NOT NULL | FK auth_users.id |
| created_at | TIMESTAMPTZ | Time of the bill |
| edits | JSONB NOT NULL | One entry for each correction: amounts before, who, when (SQL 025) |
| deleted_at | TIMESTAMPTZ NULL | Set when the bill is deleted; the row stays |
| deleted_by_user_id | UUID NULL | FK auth_users.id |

#### clinic_recovery_codes

The doctor's recovery code (SQL 028). Only the server reads it.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| user_id | UUID | PK; FK auth_users.id |
| code_hash | CHAR(64) NOT NULL | Hash of the code; the code itself is not stored |
| created_at | TIMESTAMPTZ | Time the code was made |

#### clinic_phrases

The phrase buttons a clinic has changed (SQL 029).

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| tenant_id | UUID | PK with field; FK saas_tenants.id |
| field | VARCHAR(30) | The box on the sheet |
| items | JSONB NOT NULL | The phrases in order |
| updated_by_user_id | UUID NOT NULL | FK auth_users.id |
| updated_at | TIMESTAMPTZ | Time of the last change |

#### Database functions

| Function | Used for | Who may run it |
| --- | --- | --- |
| clinic_register_patient | Register a patient, give the Patient ID, add to today's queue | Staff |
| clinic_create_visit | Add a returning patient to today's queue (SQL 017) | Staff |
| clinic_set_queue_status | Call, complete, back to waiting, cancel (SQL 015) | Doctor |
| clinic_todays_opd | Doctor's list of today | Doctor |
| clinic_open_consultation, clinic_save_consultation | Read and save prescription notes | Doctor |
| clinic_previous_consultations | Earlier visits of a patient (SQL 019) | Doctor |
| clinic_add_paper_format, clinic_use_paper_format | Paper versions | Backend only |
| clinic_dispensing_record, clinic_dispense | Prescriptions to dispense; record what was given (SQL 022) | Staff |
| clinic_patient_bills, clinic_create_bill | Earlier bills; make a bill (SQL 024) | Staff |
| clinic_add_rule_file, clinic_use_rule_file | Diagnosis and Rx file versions | Backend only |
| clinic_remove_from_queue | Take a waiting patient out of today's queue (SQL 026) | Staff |
| clinic_correct_bill, clinic_delete_bill | Correct or delete a bill (SQL 025) | Staff |
| clinic_daily_report | Dispensed medicines and bills of a day (SQL 027) | Staff |
| clinic_records, clinic_doctor_find_patients | History, end of day, backup (SQL 027) | Doctor |
| clinic_get_phrases, clinic_save_phrases | The clinic's phrase buttons (SQL 029) | Doctor |

### 7.2 Earlier Table Designs, Not Built

These designs were not built. Prescriptions, dispensing and bills use the tables in section 7.1.3 instead; no medicine or disease catalogue tables exist. All clinic-owned tables require tenant_id ownership and same-clinic relationships before implementation. The permanent patient, visit and queue schemas are defined in sections 7.1.1 and 7.1.2. IDs such as M001 are explanatory labels, not UUID values.

#### clinic_medicines

Doctor-maintained medicine catalogue.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| medicine_code | VARCHAR(30) | Required readable unique catalogue code |
| generic_name | VARCHAR(150) | Required salt/generic name |
| brand_name | VARCHAR(150) | Optional brand |
| strength | VARCHAR(50) | Required concentration/strength |
| dosage_form | VARCHAR(30) | Drops/tablets/ointment etc. |
| is_active | BOOLEAN | Default true; inactive excluded from new selection |
| created_at | TIMESTAMPTZ | Automatic |

Example: M001 / Medicine A / Salt A / bottle.

Connection: Referenced by prescription items and disease-medicine links.

#### clinic_diseases

Disease/diagnosis catalogue.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| disease_name | VARCHAR(200) | Required diagnosis name |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMPTZ | Automatic |

Example: D001 / Disease A.

Connection: Referenced by disease-symptom and disease-medicine links.

#### clinic_symptoms

Symptom catalogue.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| symptom_name | VARCHAR(200) | Required; prevent duplicate names |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMPTZ | Automatic |

Example: S001 / Burning.

Connection: Referenced by synonyms and disease-symptom links.

#### clinic_symptom_synonyms

Alternative words for a symptom.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| symptom_id | UUID | FK -> clinic_symptoms.id |
| synonym | VARCHAR(200) | Prevent repeated synonym for the same symptom |

Example: SS001 / S001 / burning eyes.

Connection: symptom_id -> clinic_symptoms.id.

#### clinic_disease_symptoms

Many-to-many symptom/disease associations.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| symptom_id | UUID | FK |
| disease_id | UUID | FK |
| context | VARCHAR(250) | Default General; part of association uniqueness |
| display_order | INTEGER | Positive doctor-maintained order |
| created_at | TIMESTAMPTZ | Automatic |

Example: S001 -> D001 / General / display order 1.

Connection: symptom_id -> clinic_symptoms.id; disease_id -> clinic_diseases.id.

#### clinic_disease_medicines

Many-to-many disease/medicine catalogue links.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| disease_id | UUID | Required FK |
| medicine_id | UUID | Required FK |
| created_at | TIMESTAMPTZ | Automatic; pair should be unique |

Example: D001 -> M001 and M002; D002 -> M001.

Connection: FK disease_id -> clinic_diseases.id; medicine_id -> clinic_medicines.id. Not a patient prescription.

#### clinic_prescriptions

Prescription header for one visit.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| visit_id | UUID | Required FK |
| prescription_number | VARCHAR(30) | Readable unique number |
| status | VARCHAR(20) | draft/finalized/cancelled |
| created_at | TIMESTAMPTZ | Automatic |
| finalized_at | TIMESTAMPTZ | Nullable until finalized |

Example: PR001 / V201 / RX-0001 / finalized.

Connection: visit_id -> clinic_visits.id; items reference this id.

#### clinic_prescription_items

Individual prescribed medicines.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | Required FK -> saas_tenants.id; owning clinic |
| medicine_name | VARCHAR(200) | Required; medicine as typed or uploaded |
| prescription_id | UUID | Required FK |
| medicine_id | UUID | Optional FK |
| dose | VARCHAR(100) | Doctor-entered amount + unit |
| frequency | VARCHAR(100) | Doctor-entered frequency |
| route | VARCHAR(50) | Doctor-entered route |
| affected_eye | VARCHAR(20) | Optional right/left/both where applicable |
| duration | VARCHAR(100) | Doctor-entered duration |
| quantity_prescribed | INTEGER | Positive supply quantity |
| instructions | TEXT | Optional directions |
| created_at | TIMESTAMPTZ | Automatic |

Example: PI001 / PR001 / M001 / quantity 2.

Connection: prescription_id -> clinic_prescriptions.id; medicine_id -> clinic_medicines.id.

### 7.3 Additional Planned Tables

These tables are planned and use row level security by clinic.

#### auth_password_codes

One-time email codes for password reset.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| user_id | UUID NOT NULL | FK auth_users.id |
| code_hash | TEXT NOT NULL | The code itself is not stored |
| expires_at | TIMESTAMPTZ NOT NULL | A few minutes after creation |
| attempts | INTEGER NOT NULL | Limited |
| used_at | TIMESTAMPTZ NULL | Set after one successful use |
| created_at | TIMESTAMPTZ | Automatic |

#### clinic_export_logs

Who downloaded patient data.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| user_id | UUID NOT NULL | FK auth_users.id |
| export_type | VARCHAR(30) NOT NULL | patient history or all patients |
| patient_id | UUID NULL | Set for a single-patient export |
| created_at | TIMESTAMPTZ | Automatic |

#### clinic_telemedicine_cases (deferred)

Remote ophthalmology, not in the first release.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; owning clinic |
| case_number | VARCHAR(20) NOT NULL | Unique per clinic |
| patient_id | UUID NOT NULL | FK clinic_patients |
| remote_user_id | UUID NOT NULL | FK auth_users.id |
| complaints | TEXT NOT NULL | With history |
| eye_photo_path, anterior_photo_path | TEXT NOT NULL | Private storage |
| status | VARCHAR(20) NOT NULL | new, prescribed or call_for_exam |
| decision | TEXT | Diagnosis, Rx and advice, or note |
| decided_by_user_id | UUID NULL | Main doctor |
| decided_at | TIMESTAMPTZ NULL | Decision time |
| created_at | TIMESTAMPTZ | Automatic |

Medicines are recorded as text. In the earlier table designs of section 7.2, medicine_name is stored on each line and medicine_id is optional.

### 7.4 Planned New Columns in Existing Tables

| Table | Column | Data type | Purpose / change |
| --- | --- | --- | --- |
| auth_users | email | VARCHAR(254) NULL | Verified email for password recovery (CH-11) |
| auth_users | qualification, speciality | VARCHAR(200) NULL | Doctor details for print (CH-09) |
| auth_users | registration_number | VARCHAR(50) NULL | Doctor registration for print (CH-09) |

### 7.5 Database Changes for CH-12 and CH-14

Both are built. CH-12: clinic_paper_formats and private file storage (section 7.1.3); saas_tenants.logo_base64 is kept, because the clinic logo stays. CH-14: no database change.

## 8. Database Design Rules

Every primary key is id. Clinic-owned rows carry tenant_id and child keys refer to a parent of the same clinic. Numbers and queue tokens are unique within a clinic. Clinical writes record the user and server time. Related writes (visit with queue, dispensing, billing) happen in one transaction.

### 8.1 Tenant Keys and Uniqueness

```text
clinic_patients: PK(id), FK(tenant_id -> saas_tenants.id),
  UNIQUE(tenant_id, id), UNIQUE(tenant_id, patient_number)
clinic_visits: FK(tenant_id, patient_id)
  -> clinic_patients(tenant_id, id)
clinic_queue_entries: UNIQUE(tenant_id, visit_id),
  UNIQUE(tenant_id, queue_date, queue_number)
clinic_bills: UNIQUE(tenant_id, visit_id), UNIQUE(tenant_id, bill_number)
```

Apply the same clinic-consistency rule to prescription/item/dispensing and catalogue-link relationships. Backend derives tenant_id and RLS must independently restrict business reads/writes. Service-role calls bypass RLS and therefore require explicit scoped authorization.

### 8.2 Planned integrity rules

- DOB/estimated year: avoid contradictory values. Derive age for the relevant date rather than persisting a changing age value.

- SQL 006 implements same-clinic/date visit/queue constraints and clinic/day advisory-lock allocation. Other write paths must preserve atomic numbering; an unprotected max()+1 is not permitted.

- Catalogue changes must not make past prescriptions unreadable. Prefer inactive catalogue flags to destructive deletion once referenced.

- Dispensing is recorded per prescription line with a request ID, so a repeated request cannot record the same supply twice.


- Bills: nonnegative Decimal amounts; total equals charges; paid state requires supported method and timestamp; unpaid has neither. Use backend decimal arithmetic; partial/split payments remain out of scope.

## 9. End-to-End Workflow and Flow Charts

The daily workflow that is built today. The figures are in section 5, in the same order.

```text
ONCE, when the clinic starts
  Doctor registers (Figure 1) -> logs in (Figure 2)
  -> Clinic settings: logo (Figure 4), prescription paper (Figure 20),
     diagnosis and Rx files (Figure 5)
  -> creates staff accounts (Figure 6)

EVERY DAY
  Staff logs in (Figure 7) -> Today's queue (Figure 9)
  -> new patient (Figure 10)   or returning patient (Figure 11)
  -> patient waits in the queue
  Doctor dashboard (Figure 3) -> Call -> opens the patient (Figure 16)
  -> returning patient: Last visit (Figure 17)
  -> Diagnosis (Figure 18) -> Rx and Advice (Figure 19) -> Save
  -> Print on A4 (Figure 21) -> Complete
```

### 9.1 Current authentication and clinic context

```text
User ID + password
  -> POST login
  -> Supabase password verification
  -> active profile + exactly one active clinic
  -> token
  -> GET /me
  -> role-specific doctor/staff workspace
  -> clinic name and separate saved-logo GET
```

### 9.2 Doctor creates a staff account

```text
Verified doctor
  -> full name / new User ID / initial password
  -> POST /api/staff
  -> fixed staff role + caller clinic
  -> Auth identity -> public profile -> membership
  -> confirmation + refreshed staff list
  -> staff can use /staff/login
```

### 9.3 Patient-to-billing workflow

```text
Staff finds or registers patient
  -> added to today's queue
  -> doctor calls, writes the prescription and prints
  -> staff dispenses the medicines
  -> staff makes the bill (full payment) and prints the receipt
```

### 9.4 Patient registration flow

```text
Staff clicks + New patient
  -> enters name, birth details, mobile, village (other fields optional) -> Save
  -> database checks for a duplicate
       duplicate and not confirmed -> search for that patient, or confirm a different person
       otherwise -> Patient ID created -> added to today's queue -> saved patient shown
```

### 9.5 Visit and queue flow

```text
Returning patient: staff types name, phone or Patient ID -> Find -> Add to queue
  -> still waiting or with doctor? -> show the number (completed: add again)
  -> otherwise Follow-up (or New consultation) -> visit and queue number saved together
Doctor, on the dashboard: Call -> waiting becomes called ("With doctor" for staff)
  called -> Complete -> completed
  called -> Back to waiting
  waiting or called -> Cancel
```

## 10. Development Plan

Built: login and registration, staff accounts and password controls, patient registration and search, visits and today's queue, doctor's list, Patient Intake with diagnosis, dose bar, editable phrases, fonts, second page and voice, prescription paper and printing, dispensing, billing, daily report, patient history, end of day and backup.

| Step | Work | Depends on |
| --- | --- | --- |
| 1 | Handwriting on the prescription; name and village suggestions at registration | Built parts |
| 2 | Follow-up and duplicate rules (CH-16, CH-17); doctor profile and email (CH-09, CH-11) | - |
| 3 | Phone layout; optical shop | Built parts |
| Later | Email OTP password recovery (5.17.1); more than one doctor per clinic; eye photos and remote ophthalmology (5.22, 5.23.8) | Future |

## 11. Document History

Only important changes are listed.

| Sr. no. | Version | Date | Modified By | Description |
| --- | --- | --- | --- | --- |
| 1 | 1.0 | 27-Dec-26 | Saurabh Agrahari | First complete design |
| 2 | 1.1 | 30-Dec-26 | Saurabh Agrahari | Requirements added from the source design; coding standards |
| 3 | 1.2 | 30-Dec-26 | Saurabh Agrahari | Built: patient registration and search, today's queue, doctor and staff dashboards |
| 4 | 1.3 | 30-Dec-26 | Saurabh Agrahari | Built: Patient Intake, prescription paper templates, A4 print |
| 5 | 1.4 | 31-Dec-26 | Saurabh Agrahari | Built: diagnosis with Rx and Advice, clinic diagnosis and Rx files, earlier visits |
| 6 | 1.5 | 31-Dec-26 | Saurabh Agrahari | Workflows put in order with screenshots; database section matched to the real database; a patient can come again the same day |
| 7 | 1.6 | 31-Dec-26 | Saurabh Agrahari | Built: dispense medicine (SQL 022) billing with receipt (SQL 024) and voice input |
| 8 | 1.7 | 2-Jan-27 | Saurabh Agrahari | Built: remove from queue, one search box, bill correction, reports, patient history, end of day, backup, password controls, dose bar, second page, fonts, editable phrases |
