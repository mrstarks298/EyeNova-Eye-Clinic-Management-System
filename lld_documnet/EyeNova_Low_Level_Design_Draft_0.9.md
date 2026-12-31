# EyeNova — Low Level Design Document

Draft 0.9 · 27 December 2026 · Pending senior review

## 1. Introduction

This Low Level Design describes the EyeNova multi-tenant clinic SaaS, implemented features and planned extensions. Draft 0.9 adds staff Create visit and Today’s queue, preserving direct patient registration and typing matches. It includes controls, use cases, four-layer mappings, API contracts, database relationships, E2E/error paths and evidence. Local implementation does not establish live Supabase deployment.

Version: Draft 0.9 | Review date: 27 December 2026 (Asia/Kolkata). Prepared by: EyeNova project team. Senior reviewer and approval date: to be confirmed. This is a review draft, not a declaration that every planned feature or table is deployed.

| Version | Date | Description | Approval |
| --- | --- | --- | --- |
| Draft 0.1 | 26-Dec-2026 | Initial EyeNova auth/staff/logo design and review of the 14-table clinical schema. | Pending senior review |
| Draft 0.2 | 26-Dec-2026 | Removed fixed images from active sign-in pages; workspace header and clinic summary render only the saved hospital logo. Recorded verified test-clinic/account reset. | Pending senior review |
| Draft 0.3 | 27-Dec-2026 | Implemented doctor registration page/API, clinic contacts and optional Base64 logo; prepared migration 003. Registration is locally tested; live schema update remains pending. | Pending senior review |
| Draft 0.4 | 27-Dec-2026 | Standalone EyeNova report; grouped backend into app/auth/registration/staff/clinic/core folders, preserving routes and startup commands. | Pending review |
| Draft 0.5 | 27-Dec-2026 | Added staff patient search/register/edit, migration 004 with clinic RLS, audit and safe concurrent writes; clinical workflows beyond patients remain planned. | Pending review |
| Draft 0.6 | 27-Dec-2026 | Doctor left navigation with one visible feature panel, active item/breadcrumb/title, mobile Menu toggle and unchanged APIs. | Pending review |
| Draft 0.7 | 27-Dec-2026 | Structured staff left menu: Patients default, My account separate; patient search/editor views, headings, active items, mobile navigation and preserved session/draft behavior. | Pending review |
| Draft 0.8 | 27-Dec-2026 | Direct patient registration, advisory typing matches, existing-person selection, explicit separate-person confirmation and migration 005 save-time name/birth-or-phone check. | Pending review |
| Draft 0.9 | 27-Dec-2026 | Staff visit creation and daily queue; atomic clinic-scoped SQL 006, retry protection, statuses and UI. | Pending senior review |

### 1.0 Latest corrections and environment status

Confirmed requirement: hospital logos are uploaded by the clinic doctor, stored as a bounded Base64 data URL in public.saas_tenants.logo_base64, and retrieved for that authenticated clinic. Active login pages have no fixed logo image. Workspace headers and clinic summaries use the same retrieved logo. With no saved logo, header image elements remain hidden; no sample image is substituted. EyeNova text is the application name, not a hospital logo.

Before authentication the clinic is unknown because login uses globally unique User ID/password without clinic selection. Therefore no hospital logo is fetched or shown on the generic login screen. A clinic-specific public login logo would require a separately designed clinic-discovery route, not exposure of private clinic settings.

At the user’s explicit request on 26 December 2026, the EyeNova test clinic (slug eyenova) and doctor01/staff1 were removed. Managed Auth identity deletion, profile/membership cascade and clinic-row deletion were verified. The saved clinic logo was removed with its clinic row; database tables were preserved. Earlier successful login examples are historical test evidence, not currently available accounts.

Doctor registration is implemented in Draft 0.3 at GET /register and POST /api/auth/register. The reset clinic/accounts have not been recreated automatically. Live column inspection found address and phone_number missing: run additive migration 003 in Supabase SQL Editor before the new form can save a clinic. No live registration or end-to-end Supabase provisioning was performed by the assistant.

### 1.1 Evidence and status labels

| Label | Meaning |
| --- | --- |
| Implemented | Present in the inspected local source code. Does not itself prove live deployment or all production checks. |
| Locally tested | Passed the recorded mock, browser, startup or temporary PostgreSQL checks. Live Supabase was not mutated by those tests. |
| User verified | The user supplied a successful response/screenshot or explicitly reported completion. Scope is stated. |
| Planned / proposed | Discussed or recommended, but not implemented/approved as a final schema. |
| Pending screenshot | A real application screenshot will be inserted when supplied. No sample-client or mocked screenshot is presented as live evidence. |

### 1.2 Documentation Scope and Implementation Evidence

| EyeNova artifact | Design coverage |
| --- | --- |
| db/EyeNova_db_updated.pdf | Clinical schema baseline: 14 clinical/business table designs. It is not evidence that all tables are deployed. |
| backend/app/, auth/, registration/, staff/, clinic/, core/ | Current Python/FastAPI modules and shared infrastructure. |
| Doctor/staff portal HTML, doctor_register.html and frontend/auth/ | Direct HTML forms, controls, CSS, API calls and essential interactions. |
| db/migrations/001–003 | One-clinic uniqueness, bounded Base64 logo and optional clinic address/phone. Live application status is stated separately. |
| Local verification and user-provided results | Test evidence, earlier successful login/account responses and outstanding deployment verification. |
| backend/visits/; frontend/visits/; staff_login.html | Visit/queue request validation, routes, native HTML forms and essential interactions. |
| db/migrations/004–006 | Patient storage/duplicate checks plus visit/queue integrity and RLS; supplied and locally tested; live execution not claimed. |

A targeted live Supabase REST-schema inspection during the authorized reset exposed only saas_tenants, auth_users and auth_memberships. This was not a full PostgreSQL catalog inspection. The existing clinical-schema PDF remains the baseline for planned clinical features. No credentials, passwords, bearer tokens or patient records are included.

## 2. About EyeNova and Requirement Scope

EyeNova is intended to serve multiple independent clinics through one SaaS product. One clinic is one tenant/customer. That clinic has its own doctor account, staff, facilities and eventual patient/business records. Every account belongs to exactly one clinic; users do not choose between clinics after login.

```text
SaaS platform
  Clinic A -> Doctor A -> Staff A1, Staff A2, facilities and clinic records
  Clinic B -> Doctor B -> Staff B1, Staff B2, facilities and clinic records

One account -> one clinic. Many accounts/facilities -> the same clinic.
```

### 2.1 Current increment and planned modules

| Module | Current state | Next extension |
| --- | --- | --- |
| Shared doctor/staff authentication | Implemented; doctor login and /me user verified; mock tests cover both roles. | Production session lifecycle, throttling and recovery. |
| Doctor team access | Staff creation/listing implemented; active staff account shown by user. | Password change/reset, staff disable policy and audit design. |
| Staff login/workspace | Search patients default; Register patient, Today’s queue and My account left menu implemented. | Doctor consultation workflow remains future work. |
| Clinic logo | Implemented bounded Base64 storage/upload; user reports SQL setup done. Live logo save not independently verified. | Reuse in future clinic profile/prescription/report screens. |
| Doctor signup and clinic onboarding | Implemented and locally tested; live readiness requires migration 003. | Apply SQL, register clinic/doctor; production abuse prevention, recovery and idempotency remain future work. |
| Clinical, dispensing and billing modules | Patient registration and staff visits/queue implemented locally. | Apply migrations 004–006 and verify test-clinic flow; doctor intake/prescriptions/dispensing/billing remain future work. |
| Facilities | Concept confirmed; definition and data model pending. | Clarify whether facilities mean departments, rooms, service units or locations. |

### 2.2 Explicit scope boundaries

- Current frontend uses plain HTML/CSS with JavaScript for API requests, returned data and essential session/form interactions. Forms are not generated from database metadata.

- The old prescription bodies remain inactive templates inside the original HTML files. Their browser-only accounts and clinical scripts are not the new SaaS backend.

- Current clinical APIs cover staff patient search/registration/correction, visit creation and today’s queue. Facility selection, doctor intake/prescriptions, inventory, dispensing and billing remain future increments.

- The PDF uses a simple stock balance. Batch/expiry stock management and a separate movement ledger remain excluded from the agreed initial design.

- Bills currently plan full cash/UPI payment only; split/partial payment and a separate payments table remain deferred. Previous-document/OCR intake also remains deferred.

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

| Backend file | Responsibility |
| --- | --- |
| backend/app/main.py | FastAPI setup, router registration, health, sanitized errors and allowlisted pages/assets. |
| backend/auth/routes.py | Shared doctor/staff login and /api/auth/me. |
| backend/registration/routes.py | Public doctor/clinic registration, validation and compensation of its own partial records. |
| backend/staff/routes.py | Doctor-only staff listing/creation and provisioning cleanup. |
| backend/clinic/routes.py | Bounded image validation, WebP normalization and own-clinic logo reads/writes. |
| backend/patients/routes.py and schemas.py | Staff-only clinic-scoped patient APIs, validation, user-token client, version conflicts and RPC provisioning. |
| backend/core/dependencies.py | Verified identity, exactly-one-clinic resolution and doctor permission checks. |
| backend/core/supabase_client.py | Environment loading from backend/login/.env, SDK compatibility and fresh Supabase clients. |
| backend/main.py | Thin compatibility entry point; exports backend.app.main.app for the standard startup command. |
| backend/login/login.py | Thin compatibility entry point for the earlier --app-dir backend/login startup command. |
| backend/<feature>/__init__.py | Marks each folder as a Python package; no business logic. |

### 3.1.1 Backend Folder Structure and Import Flow

```text
backend/
  main.py                 # stable entry point only
  app/main.py             # FastAPI application composition
  auth/routes.py          # shared doctor/staff authentication
  registration/routes.py  # create doctor and new clinic
  staff/routes.py         # doctor-managed staff accounts
  clinic/routes.py        # own-clinic hospital logo
  patients/routes.py      # clinic-scoped patient APIs
  patients/schemas.py     # patient field validation
  visits/routes.py        # staff visit and queue endpoints
  visits/schemas.py       # visit/status request validation
  core/dates.py           # Asia/Kolkata clinic date
  core/dependencies.py    # authentication and permission checks
  core/supabase_client.py # configuration and database clients
  login/login.py          # earlier entry point compatibility
  login/.env              # private; unchanged location
  login/requirements.txt  # dependency list
  <each package>/__init__.py
```

Feature code lives in its own folder. Shared verification/configuration lives in core; app composes feature routers. Feature packages contain README guides. Package markers and the root main.py entry point contain no business implementation. Existing startup command remains python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000. The earlier login:app --app-dir backend/login command also works. No database migration is required for this organisation.

### 3.2 Naming rules and current exceptions

| Item | Convention / current decision |
| --- | --- |
| Tables and identifiers | Plural lowercase snake_case with module prefix; PK id; logical FK names such as patient_id reference clinic_patients.id. |
| Screens | scr_<table>_<action>, with documented auth screen names such as scr_auth_login and scr_auth_staff_login. |
| Inputs/buttons | ctrl_<column> and btn_<action>. Staff inputs use unique DOM IDs ctrl_staff_login_id/ctrl_staff_password while name/data-control-name retain their bindings. |
| Transient fields | Password, password confirmation and the chosen logo file are not public-table password columns. Their request/persistence mapping is stated explicitly. |
| Metadata UI | Earlier constitution/spec drafts requested app_screens/app_controls-driven rendering. User later requested direct HTML; those metadata tables are not implemented. Reconcile the constitution/specs before claiming metadata compliance. |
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
| Search/register patients; create visits; read/update today’s queue | No in this increment | Own active clinic; user-token RLS |

Role and tenant checks run on the backend. UI visibility is presentation only. Account status, exactly one membership (including inactive rows when counting), membership activity and clinic activity are checked before protected operations. Application records with zero or multiple memberships are rejected.

### 3.4 Session and configuration behavior

- Visible login is User ID + password. Backend resolves the internal managed Auth email using the profile UUID, then Supabase verifies the unchanged password.

- Token is held in JavaScript memory only. Reload/navigation requires login. Expiry or a protected 401 returns the frontend to sign-in.

- Local sign-out clears UI/token state; it does not revoke every previously issued access token. Refresh-token delivery, durable logout, recent-auth requirements and production cookie/CSRF policy remain pending.

- Backend configuration stays in backend/login/.env and is excluded from Git. Publishable/secret clients are separate; privileged SDK operations require explicit server authorization.

- Staff Auth identities use a non-deliverable internal email alias. Ordinary email recovery is unavailable for these aliases; doctor-mediated reset is still to be implemented.

## 4. Screen and Control Register

| Screen | Route / area | Status |
| --- | --- | --- |
| scr_auth_login | /login; doctor login | Implemented |
| scr_auth_register | /register; public doctor/clinic registration | Implemented; database migration 003 pending |
| scr_auth_staff_login | /staff/login; staff login | Implemented |
| scr_auth_users_create | Doctor workspace / Create staff account menu; only selected panel visible | Implemented |
| scr_auth_users_list | Doctor workspace / Clinic staff menu; default after login | Implemented |
| scr_saas_tenants_logo_update | Doctor workspace / Clinic settings menu; hospital logo form | Implemented |
| staff-workspace | /staff/login; Search patients default; Register patient, Today’s queue, My account | Implemented; one top-level panel visible |
| scr_clinic_patients_list | Staff / Patients: search/results view | Implemented; migration 004 required |
| scr_clinic_patients_create | Staff / Register patient; opens directly without search | Implemented; base migration 004 and upgraded duplicate-check migration 005 required |
| scr_clinic_patients_edit | Staff / Patients: view/edit form; search hidden | Implemented; migration 004 required |
| Dispensing/bill screens | Future clinical features | Planned |
| staff-account-panel | Staff / My account; own identity, clinic and Refresh account | Implemented |
| scr_clinic_visits_create | Staff / selected patient / Create visit | Implemented; SQL 006 required |
| scr_clinic_queue_entries_list | Staff / Today’s queue | Implemented; SQL 006 required |

For each future screen, add use case, direct HTML control table, happy/error paths, four-layer mapping, API/schema impact, screenshot and validation evidence in the same module structure used below.

## 5. Module-Level Low Level Design

### 5.0 Doctor Workspace Navigation

| Use case | Value |
| --- | --- |
| ID | UC-NAV-001 |
| Actor | Authenticated doctor in one active clinic |
| Default | Clinic staff list after successful login |
| Sections | Clinic staff; Create staff account; Clinic settings |
| Postcondition | Exactly one feature panel is visible, the selected item is highlighted and heading/breadcrumb match the section. |

E2E: doctor signs in -> Clinic staff list opens -> choose Create staff account -> direct HTML registration form appears -> create account using the existing API -> confirmation stays with the form and the list refreshes in the background -> select Clinic staff to view it. Choose Clinic settings to upload the hospital logo through the existing API. Clinic name/logo and Sign out stay in the top bar/context area. Clinic settings currently supports the saved logo; editing address/phone/name is not added by this UI change.

Mobile: Menu button shows/collapses the navigation above the content. Selecting an item closes the menu and moves focus to the section title. Escape collapses an expanded menu and returns focus to Menu. The selected item uses aria-current=page; Menu exposes aria-expanded and aria-controls. This inline mobile menu is not a modal and does not trap keyboard focus.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_nav_list; button; Clinic staff | Default after login; mark active; hide the two other doctor panels | Click shows scr_auth_users_list; no new endpoint. Existing GET /api/staff on login/Refresh supplies rows. | No navigation write; existing own-clinic auth_users/auth_memberships read path |
| btn_nav_create; button; Create staff account | Show only the staff form; preserve current authenticated session | Click shows scr_auth_users_create; form still POST /api/staff | No navigation write; unchanged staff provisioning schema |
| btn_nav_settings; button; Clinic settings | Show only logo settings; no new clinic profile edit claims | Click shows scr_saas_tenants_logo_update; existing GET/PUT /api/clinic/logo | No navigation write; unchanged saas_tenants.logo_base64 |
| btn_doctor_menu; button; Menu | Mobile-only; expanded state synchronized; Escape/selection closes | Click toggles doctor-sidebar visibility; client-only | None |
| doctor-section-title / doctor-breadcrumb; read-only text | Reflect selected menu item; section heading is a keyboard focus target | Client textContent and hidden attributes; no route reload | None |

Forms remain in both doctor HTML sources. Shared portal.js handles essential panel/menu interactions; portal.css supplies active/hover/mobile presentation. No framework, metadata renderer, new API or database migration is introduced. Navigation remains within the authenticated page so memory-only tokens are not moved into URL/storage. Successful staff creation does not automatically switch sections. Sign-out/expiry clears account/form data and resets the next login to Clinic staff.

**SS-08 — Screenshot pending:** Doctor left menu with selected Clinic staff/Create staff account/Clinic settings; mobile Menu expanded/collapsed. Pending user screenshots.

### 5.1 Doctor Login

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

Cross-screen navigation: Staff sign-in link opens /staff/login. Success opens doctor team access in the same page. Failure stays at sign-in. No foreign-key lookup dropdown appears here.

**SS-01 — Screenshot pending:** Doctor login page: User ID/password, Sign in, Staff sign-in link; hide real credentials.

### 5.1.1 Staff Workspace Navigation

| Use case | Value |
| --- | --- |
| ID | UC-NAV-002 |
| Actor | Staff authenticated in one active clinic |
| Default | Search patients after successful login |
| Navigation | Search patients; Register patient; Today’s queue; My account |
| Postcondition | Exactly one top-level section visible, matching title/breadcrumb and aria-current selection; mobile menu collapsed after selection. |

Staff E2E: sign in -> Search patients opens -> use Search patients or choose Register patient immediately from the left menu. Registration shows advisory matching records while details are entered. Select an existing person to load their record without inserting a patient, or explicitly confirm a different person. Save checks again in the database; success returns to the saved row in Search patients. My account remains a separate menu item.

State/lifecycle: the menu has Search patients, Register patient, Today’s queue and My account. An unsaved registration can be revisited through Register patient during the same session. Selecting a match starts a fresh authorized read of that existing patient and creates no record. Search/account navigation invalidates pending matching responses; logout/expiry/denial clears all patient/account data. Tokens and patient data remain out of localStorage/sessionStorage and URLs; the new matching API uses a JSON POST body.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_staff_nav_patients; button; Search patients | Default section; show search/results; hide account/editor | Click opens Search patients; API query remains explicit | No navigation write; unchanged clinic-scoped patient APIs |
| btn_staff_nav_account; button; My account | Show own profile/clinic only; hide patient panel | Click shows staff-account-panel using existing verified account state | No new read/write; existing /me supplies profile/membership |
| btn_verify_staff_session; button; Refresh account | Verify same staff role and clinic; invalid/changed access signs out | Existing GET /api/auth/me -> update account labels and inline status | Existing user/profile/membership reads only |
| btn_staff_menu; button; Menu | Mobile-only, aria-expanded/controls; Escape/selection closes | Toggle inline staff-sidebar; no modal/focus trap | None |
| staff-section-title / staff-breadcrumb; read-only text | Reflect selected section and search/register/edit context | Client textContent; focusable heading after menu selection | None |
| btn_patient_back_search / btn_cancel_patient; buttons | Clear unsaved editor; invalidate late responses; show search/results | Client panel transition; no API request | No write; already accepted writes may still complete |

Frontend structure: frontend/staff/workspace.js and workspace.css own staff navigation/presentation. frontend/patients/ owns patient API/form logic. All forms are in staff_login.html. FastAPI adds only the public /assets/staff static mount; business endpoints, database tables and migrations are unchanged by this layout work.

**SS-09 — Screenshot pending:** Staff sidebar with Patients/My account, patient search vs editor and mobile Menu. Pending user screenshots.

### 5.2 Staff Login and My Account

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

**SS-02 — Screenshot pending:** Staff login, Patients default view and My account panel; pending user screenshot.

### 5.3 Doctor Creates and Lists Staff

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

Cross-screen/FK links: auth_users.id = auth.users.id; auth_memberships.user_id -> auth_users.id; auth_memberships.tenant_id -> saas_tenants.id. Initial password is shared privately outside the response/document. Password-reset/disable screens are not yet implemented.

**SS-03 — Screenshot pending:** Doctor team-access page showing a created test staff account; remove any visible password.

### 5.4 Clinic Logo Upload and Reuse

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

**SS-04 — Screenshot pending:** Doctor logo upload and saved logo; a second staff screenshot may confirm shared display.

### 5.5 Doctor Registration and Clinic Onboarding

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

Database naming: physical PostgreSQL database name was not inspected. All application relations above are in the configured Supabase project public schema; managed credentials are in auth. tenant_slug is generated as clinic_<32 hexadecimal characters>; clinic name is not globally unique and does not select an existing tenant.

Compensation: after a returned Auth identity exists, any later write failure attempts deletion of only that newly created Auth user (cascades profile/membership), then the generated clinic. If cleanup fails, log generated identifiers only and attempt deactivation. This is not an atomic transaction across services; uncertain provider responses, crash recovery, durable reconciliation and request idempotency remain future work. Public admin-based registration still needs production abuse prevention and operational monitoring before deployment.

Schema/application boundary: migration 003 is additive and rerunnable, adding only optional address/phone columns. It was not applied remotely by the assistant. Startup loads the registration route even while the migration is pending; submissions return an actionable 503 until the columns exist. Staff cannot use registration to join an existing clinic because tenant/role overrides are forbidden.

**SS-06 — Screenshot pending:** Doctor create-account page and successful registration confirmation; pending user screenshot. Local browser checks use mocked APIs and are not live provisioning evidence.

### 5.6 Staff Patient Search, Registration and Correction

| Use case | Value |
| --- | --- |
| IDs | UC-PAT-001 Search; UC-PAT-002 Register; UC-PAT-003 View/edit |
| Actor | Staff assigned to one active clinic. Doctor patient workflow is a future feature. |
| Preconditions | Login and /me verified; migrations 001–004 ready; patient RLS/functions installed. |
| Postconditions | Matching clinic records shown, or one permanent patient created/updated; no visit, queue entry, prescription or bill is created. |

Search happy path: sign in as staff -> Patients opens by default -> select name/phone/patient number -> enter >=2 characters -> search -> view up to 25 matching own-clinic rows -> use View / edit or register a new person after checking the results. Previous/More buttons reuse the last search. No empty full-clinic listing is offered.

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

Screen layout: forms stay in staff_login.html. Left-menu items are Search patients, Register patient and My account. Search/results or the patient editor is visible at a time. Register patient is always available, including before any search and if search fails. Back/Cancel returns to search. workspace.js controls navigation; patients.js controls forms/API, 350ms debounced matching, stale-response guards and choice handling. API-backed data is added as text nodes, never interpolated HTML.

Cross-screen flow: staff membership -> saas_tenants.id -> clinic_patients.tenant_id; selecting Create visit passes only patient UUID. SQL 006 enforces clinic_visits(tenant_id,patient_id) -> clinic_patients(tenant_id,id). Patient registration Save alone creates no visit/queue.

**SS-07 — Screenshot pending:** Staff patient search, registration with DOB/approximate age, duplicate confirmation and edit conflict; pending user application screenshots. Local browser tests use mocked data.

### 5.7 Direct Registration and Advisory Patient Matching

| Use case | Value |
| --- | --- |
| ID | UC-PAT-004 |
| Actor | Authenticated clinic staff |
| Trigger | Choose Register patient directly and begin entering identifying details |
| Preconditions | Active one-clinic staff access; patient table/RLS ready. No prior search required. |
| Postconditions | Possible records shown; user selects an existing patient without an insert, or confirms a separate person and submits. Save remains the final database check. |

Typing workflow: after 350ms without another change, call the matching API if first name has at least two characters or normalized phone at least seven digits. Optional surname and birth details narrow/rank suggestions. At most three own-clinic queries run, each limited to nine rows. Match IDs are deduplicated and up to eight records are returned. Rank by similar name + exact DOB (100), similar name + exact estimated birth year (90), same normalized phone (60), then similar name (20). These are deterministic display priorities, not probability/confidence scores.

Choice/error workflow: returned cards show patient number, name, birth details, phone and plain-language match reasons. Use existing patient performs GET /api/patients/{id}, opens the existing record and explicitly creates no new patient. A separate-person checkbox enables saving when suggestions are present; identity-input changes reset it. If matching is unavailable, the UI says so and does not claim no matches. Save still calls the authoritative database RPC. Empty preview results never guarantee identity uniqueness. Backend 409 supports explicit separate-person confirmation for newly introduced/raced candidates.

Request/response: POST /api/patients/matches with JSON partial first_name, surname, date_of_birth or estimated_birth_year, phone_number. Response {matches:[{patient:{id,patient_number,first_name,surname,date_of_birth,estimated_birth_year,phone_number},reasons:[text]}],checked:boolean,has_more:boolean}. No clinic override is allowed. No address or actor data is returned in this summary. All queries use the verified user-token client and tenant filter. Empty/too-short details return checked:false without a database query. Search terms are literal single-column filters, never raw OR expressions.

| Layer 1: UI | Layer 2: business rule | Layer 3: trigger / action | Layer 4: persistence |
| --- | --- | --- | --- |
| btn_staff_nav_register; button; Register patient | Always available; no search prerequisite; resumes a current unsaved registration or starts a new one | Client-only form opening; no insert until Save | New client registration_request_id UUID for a new form; no DB write |
| Name, birth and phone inputs | 350ms debounce; bound lengths; ignore older details/closed editors/logout responses; skip preview while editing an existing patient | POST /api/patients/matches with partial form JSON | Read-only own-clinic clinic_patients fields; no schema change for the preview API |
| patient-matches / patient-matches-list; read-only advisory cards | Do not interpret same phone/name as conclusive identity; show reasons; safe text rendering | Render at most 8 summary candidates; has_more suggests narrowing search | Summary SELECT fields only; no patient update/merge |
| Use existing patient; candidate button | Explicit selection only; reload fresh own-clinic record/version; discard new-registration draft | GET /api/patients/{id}; show existing record; no POST create | Own patient SELECT; no new row or queue entry |
| ctrl_allow_possible_duplicate; checkbox; different-person confirmation | Required in UI when preview suggests records, or after a save conflict; cleared on identifying input change | POST create allow_possible_duplicate true only after explicit choice | Transient flag; RPC can allow a confirmed distinct person, not move/merge clinics |
| btn_save_patient; submit; Save patient | Atomic final check independent of UI preview; shared phone alone allowed; retain retry key | Existing POST /api/patients -> clinic_register_patient | Migration 005 updates only RPC: exact full name and (same birth details OR same nonblank normalized phone), serialized per clinic/full name |

SQL change: run db/migrations/005_patient_duplicate_checks.sql after 004. It replaces only the existing registration RPC and grants/reloads its signature. No table/column changes, backfill, patient deletion or automatic merges occur. Live migration application is pending user action. Keep 004 as the baseline; reapplying the old 004 function alone after 005 would revert the upgraded rule.

**SS-10 — Screenshot pending:** Staff Register patient opened directly; possible matches and explicit existing/separate-person choices. Pending user screenshot.

### 5.8 Staff Create Visit

| Use case | Value |
| --- | --- |
| ID / name | UC-VIS-001 / Create today’s visit and queue entry |
| Actor | Active staff in exactly one active clinic |
| Preconditions | Authenticated staff; existing permanent patient in own clinic; migrations 004/005/006 installed. |
| Postconditions | One visit plus one queue entry committed together; token returned, or existing non-cancelled today’s visit returned without a new row. |
| Screen / entry | scr_clinic_visits_create; Create visit on patient search result or existing patient editor; stays under /staff/login. |
| Foreign-key navigation | Patient UUID -> own-clinic context -> visit -> queue; Back to patient search and View today’s queue. No user-supplied tenant. |

Happy path: search or register patient -> choose Create visit -> GET authorized context -> show identity, server date and last prior completed visit -> default New consultation -> staff confirms a type -> submit stable UUID -> RPC atomically creates visit and token -> display Today’s queue and the assigned number. Saving patient details alone does not create attendance.

Returning-patient rule: a permanent registration does not imply follow-up. Only a completed visit dated earlier than today enables Follow-up; cancelled, waiting and called entries do not qualify. Eligible returning patients may choose either type. New consultation is always the initial selection. This is an explicit current product rule; consultation-episode linkage and configurable follow-up periods are deferred.

Error/alternate paths: foreign/missing patient 404; no earlier completed visit plus follow_up 422; missing migration 503; existing today’s non-cancelled visit returns existing token/type/status and hides the create form. Same request UUID/payload returns the original record even if now cancelled. Changed payload under that UUID is 409. On uncertain response, preserve the original UUID/type, retry without automatic duplication, or reopen patient context to inspect saved state. Access loss/expiry clears private UI state.

| Layer 1: UI | Layer 2: business logic | Layer 3: trigger / API / JSON | Layer 4: database |
| --- | --- | --- | --- |
| Create visit row button; btn_patient_create_visit in editor; button; label Create visit; no placeholder | Own-clinic persisted patient only; no auto-visit on registration | Click GET /api/visits/patients/{patient_id}/context -> {patient,visit_date,has_previous_visits,last_completed_visit,default_visit_type,today_visit} | Configured Supabase public.clinic_patients.id UUID; clinic_visits.patient_id UUID; tenant filter on all reads. Physical DB name unverified. |
| ctrl_visit_type; select; Visit type; options New consultation/Follow-up; no placeholder | Required enum new/follow_up; follow_up disabled unless earlier completed visit; server revalidates | Change stores form choice only. Submit sends visit_type with patient_id and stable creation_request_id | public.clinic_visits.visit_type VARCHAR(20) NOT NULL CHECK(new,follow_up); history uses patient_id UUID, visit_date DATE, status VARCHAR(25). |
| btn_create_visit; submit; Create visit and add to queue; no placeholder | Staff permission; one non-cancelled visit per patient/clinic/day; disable while sending; stable retry payload | onSubmit POST /api/visits {patient_id,visit_type,creation_request_id} -> 201 {created,visit,queue_entry} | RPC clinic_create_visit; clinic_visits UUID PK, tenant/patient FK, request UUID; queue UUID PK, tenant/visit/date FK, positive integer token; audit UUID/timestamps. All writes one transaction. |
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

### 5.9 Staff Today’s Queue

| Use case | Value |
| --- | --- |
| ID / name | UC-QUE-001 / Read today’s queue; UC-QUE-002 / Change queue status |
| Actor | Own-clinic staff; doctor queue/clinical UI is future work. |
| Preconditions | Verified staff; SQL 006 installed; queue row exists for updates. |
| Postconditions | Filtered clinic/day rows shown, or visit and queue statuses/audit/version updated together. |
| Screen | scr_clinic_queue_entries_list; Today’s queue left menu; client panel under /staff/login. |

Happy path: open Today’s queue -> fetch fresh rows by ascending token -> Call waiting patient -> Called -> after consultation is confirmed, Complete. Return to waiting is available from Called. Cancel is available from Waiting or Called. Refresh explicitly retrieves current state; there is no background polling or live push.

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

Error/alternate paths: unauthorized 401; lost clinic access 403 signs out; own-clinic missing queue 404; stale version or historical-day edit 409; invalid transition 422; missing storage/unavailable service 503. After an uncertain PATCH, do not automatically repeat it; refresh queue to inspect current state. Terminal rows show Closed, with no update buttons. Only today’s queue is editable. Cancelled entries remain visible in All/Cancelled; a replacement visit uses a fresh retry UUID and higher token, never reusing the old number.

| Layer 1: UI | Layer 2: business logic | Layer 3: trigger / API / JSON | Layer 4: database |
| --- | --- | --- | --- |
| btn_staff_nav_queue; button; Today’s queue | Staff only; one panel and active menu item | Click GET /api/visits/queue?status=all&page=0 -> {queue,queue_date,page,has_more} | Own-clinic/day SELECT clinic_queue_entries + clinic_visits + clinic_patients, user-token RLS. |
| ctrl_queue_status; select; Show; All visits/Waiting/Called/Completed/Cancelled; no placeholder | Enum only; changing filter resets page to zero | onChange GET /api/visits/queue?status=<enum>&page=0; JSON queue response | Filter public.clinic_queue_entries.status VARCHAR(20), queue_date DATE, tenant_id UUID. |
| btn_refresh_queue; button; Refresh queue | Refresh before uncertain/stale retry; disable during read | Click GET /api/visits/queue?status=<enum>&page=<n> -> current rows | Read only; 25 records + one lookahead; ascending queue_number INTEGER. |
| btn_queue_previous / btn_queue_next; buttons; Previous page / Next page | Page bounded 0–400; next only when has_more | Click GET same endpoint with page changed by one; same JSON shape | Read range(page*25,page*25+25) inclusive lookahead; no write. |
| Row Call / Return to waiting / Complete / Cancel buttons; no placeholder; aria-label includes queue number | Only allowed transitions exposed; one update in flight; expected_version required; doctor denied | Click PATCH /api/visits/queue/{queue_id}/status {status:"called"/"waiting"/"completed"/"cancelled",expected_version:1} -> {created:false,visit,queue_entry}; then GET queue | RPC clinic_set_queue_status; row lock; both tables status VARCHAR and version BIGINT; updated_at TIMESTAMPTZ and updated_by_user_id UUID FK auth_users.id. |
| btn_queue_find_patient; button; Find patient to create visit | Select existing registration first | Client navigation Search patients; no write | No insert until explicit Create visit submission. |

Queue response exact structure: {queue:[{queue_entry:{id,queue_date,queue_number,status,version},visit:{id,patient_id,visit_date,visit_type,status,version},patient:{id,patient_number,first_name,surname}}],queue_date:"YYYY-MM-DD",page:0,has_more:false}. No address, DOB, phone or actor details are returned to the queue table.

Frontend modules: staff_login.html contains static forms/panels. frontend/staff/workspace.js handles sidebar navigation; frontend/patients/patients.js supplies patient-selection entry points; frontend/visits/visits.js handles requests/session state and safe text rendering; visits.css provides responsive table scrolling. API access tokens remain in memory; logout/expiry/denial resets visit identity, retry key and queue rows. Earlier/session responses are discarded.

## 6. REST API Contracts and Backend Responsibilities

| Method / endpoint | Request | Success | Permission |
| --- | --- | --- | --- |
| POST /api/patients/matches | Partial {first_name?,surname?,date_of_birth?,estimated_birth_year?,phone_number?}; extra fields forbidden | 200 {matches:[{patient,reasons}],checked,has_more}; max 8 | Own-clinic active staff; user-token RLS + explicit tenant filters; read only |
| POST /api/auth/register | {full_name,login_id,password,clinic_name,clinic_address?,clinic_phone_number?,logo_base64?}; extra fields rejected | 201: message,user,clinic,role:doctor; sign in separately | Public; creates a new clinic and its doctor only; no caller role or tenant accepted |
| POST /api/auth/login | {login_id,password} | 200: access_token, token_type, expires_in, user, clinic, role, one legacy membership entry | Active account; credentials verified by Supabase |
| GET /api/auth/me | Authorization: Bearer <token> | 200: user, clinic, role, one membership entry | Active own account + exactly one active clinic |
| GET /api/staff | Bearer only; tenant_id query rejected | 200: {staff:[...]} | Clinic doctor only |
| POST /api/staff | {full_name,login_id,password}; extra fields forbidden | 201: {user,tenant_id,role:staff} | Clinic doctor only; tenant_id derived server-side |
| GET /api/clinic/logo | Bearer | 200: {logo_base64:null or data URL} | Own clinic doctor/staff |
| PUT /api/clinic/logo | JSON {logo_base64}; streamed body bounded | 200: normalized {logo_base64} | Own clinic doctor only |
| GET /health/db | No input | 200: connected, or 503 | Local prototype health endpoint; reads one ID from three tables |
| GET /api/patients | Bearer; q 2–100 chars, search_by name/phone/patient_number, page 0–400 | 200 {patients:[...],page,has_more}; 25 rows/page | Active staff in exactly one clinic; user-token RLS + explicit tenant filter |
| POST /api/patients | Bearer; patient fields, registration_request_id UUID, allow_possible_duplicate false by default | 201 {patient}; replaying same key returns original row | Same-clinic staff; database RPC authorizes tenant and performs locked duplicate/retry checks |
| GET /api/patients/{patient_id} | Bearer; UUID path | 200 {patient}; 404 if foreign/missing | Own-clinic staff only |
| PUT /api/patients/{patient_id} | Full editable fields + expected_version positive integer | 200 {patient}; 409 if stale; 404 if foreign/missing | Own-clinic staff; identity/audit/request fields cannot be supplied |
| GET /api/visits/patients/{patient_id}/context | Bearer; patient UUID; no tenant/body | 200 {patient,visit_date,has_previous_visits,last_completed_visit,default_visit_type:"new",today_visit}; 404 foreign/missing | Active same-clinic staff |
| POST /api/visits | {patient_id,visit_type:"new"/"follow_up",creation_request_id:UUID} | 201 {created:boolean,visit,queue_entry}; existing returns created:false | Active same-clinic staff; atomic authorized RPC |
| GET /api/visits/queue | Bearer; status all/waiting/called/completed/cancelled, page 0–400 | 200 {queue:[{queue_entry,visit,patient}],queue_date,page,has_more}; 25 rows/page | Active same-clinic staff; explicit tenant/date + RLS |
| PATCH /api/visits/queue/{queue_id}/status | {status,expected_version:positive strict integer} | 200 {created:false,visit,queue_entry}; stale/historical 409 | Active same-clinic staff; atomic authorized RPC |

Database target: the configured Supabase project, public application schema plus managed auth schema. Physical database name and live clinical catalog have not been independently inspected. No API key or actual access token is reproduced here.

### 6.1 Common error handling

| HTTP | Meaning |
| --- | --- |
| 400 | Caller attempts clinic selection in staff-list query. |
| 401 | Missing/invalid/expired token or generic login credential failure. |
| 403 | Wrong role, inactive clinic/account/membership, zero/multiple clinic assignments or unavailable own clinic. |
| 409 | Globally duplicate User ID. |
| 413 / 415 | Logo/body size or request media-type rejection. |
| 422 | Input validation; rejected input is stripped from error payloads so passwords/images are not echoed. |
| 429 / 503 | Provider throttling or sanitized dependency/storage/configuration failure. |

## 7. Database Tables and Relationships

This chapter separates current SQL-defined identity/patient/visit/queue designs from the historical 14-table PDF baseline. SQL 004–006 are supplied and locally tested; live application is not claimed. Current sections supersede the corresponding baseline patient/visit/queue fields.

### 7.1 Current identity and clinic schema

#### public.saas_tenants

One clinic/customer; existing name/slug/status plus the bounded logo extension.

| Column | Type | Constraint / purpose |
| --- | --- | --- |
| id | UUID | PK; generated clinic ID |
| tenant_name | VARCHAR(150) | Required nonblank clinic name |
| tenant_slug | VARCHAR(40) | Unique lowercase organization code; current 3–40 character rule |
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

Migration 004 supplies public.clinic_patients, access helper, RLS policies, audit trigger and clinic_register_patient RPC. It is supplied and tested locally; live Supabase application is not claimed. Existing unscoped patient tables cause a safe abort rather than automatic backfill, reassignment or deletion.

| Column / constraint | Type | Purpose |
| --- | --- | --- |
| id | UUID | PK; generated permanent internal patient ID |
| tenant_id | UUID NOT NULL | FK saas_tenants.id; restrictive delete; verified clinic ownership |
| patient_number | VARCHAR(30) | Generated P- plus 16 uppercase hexadecimal characters; UNIQUE(tenant_id,patient_number) |
| first_name / surname | VARCHAR(100) | First required/nonblank; surname optional |
| date_of_birth | DATE NULL | Exact DOB, or estimated birth year; future/invalid range rejected |
| estimated_birth_year | SMALLINT NULL | Approximate year, or exact DOB; age not stored |
| phone_number | VARCHAR(15) NULL | 7–15 normalized digits; families may share; not unique |
| address | VARCHAR(1000) NULL | Optional address |
| search_name | TEXT generated | Lowercase first name + surname, used for search; not editable |
| registration_request_id | UUID NOT NULL | Generated client retry key; UNIQUE(tenant_id,registration_request_id); immutable |
| version | BIGINT NOT NULL | Starts at 1; trigger increments; API edits require expected_version |
| created_at / updated_at | TIMESTAMPTZ | DB stamps creation/latest correction time |
| created_by_user_id / updated_by_user_id | UUID NOT NULL | FK public.auth_users.id ON DELETE RESTRICT; DB stamps authenticated staff identity |
| Composite identity | UNIQUE(tenant_id,id) | Same-clinic child FK target for clinic_visits. |

RLS/access: helper clinic_can_manage_patients checks auth.uid(), active profile/clinic/membership, staff role and exactly one membership including inactive rows. Only own-clinic SELECT and UPDATE are allowed to authenticated staff. Anonymous access and direct INSERT/DELETE are revoked. INSERT is through the narrowly granted SECURITY DEFINER RPC with explicit authorization; it uses a fixed empty search_path. Backend searches/reads/updates use the verified user-token client, so RLS remains effective alongside explicit tenant filters. Service-role APIs are not used for patient CRUD.

Transactions/integrity: migration 005 changes the candidate lock to clinic + normalized full name, then checks exact birth details OR nonblank same phone under that lock. Retry-key checks run first. A candidate produces P0002/HTTP 409 unless explicitly confirmed separate. Migration 004 still owns the table/RLS/audit infrastructure; apply 004 before 005, not afterward alone. Both scripts were tested in temporary PostgreSQL, not executed against live Supabase by the assistant.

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
| visit_type | VARCHAR(20) NOT NULL | CHECK new/follow_up; prior-completed follow-up check in RPC |
| status | VARCHAR(25) NOT NULL default registered | CHECK registered/in_consultation/completed/cancelled |
| creation_request_id | UUID NOT NULL | UNIQUE(tenant_id,creation_request_id); retry payload checked |
| version | BIGINT NOT NULL default 1 | Positive; incremented during status updates |
| created_at / updated_at | TIMESTAMPTZ NOT NULL default now() | RPC updates latest-change time |
| created_by_user_id / updated_by_user_id | UUID NOT NULL | FK auth_users.id ON DELETE RESTRICT; actor auth.uid() |
| Composite keys | UNIQUE(tenant_id,id); UNIQUE(tenant_id,id,visit_date) | Queue same-tenant/date FK target |
| One patient/day | Partial UNIQUE(tenant_id,patient_id,visit_date) | WHERE status <> cancelled; includes completed |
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

Implementation limits: one non-cancelled visit per patient/day; one clinic-wide queue; no facility/doctor assignment; India timezone fixed; returning eligibility uses earlier completed visits, not medical episode classification. Doctor consultation and historical imports require a later reviewed workflow. Staff must confirm actual consultation completion; this flag does not record a diagnosis or prescription.

### 7.2 Clinical schema from the eight-page PDF

The following summarizes every table in the PDF as a historical design baseline. Current patient and visit/queue sections above supersede baseline fields for those three tables. Other tables remain planned. Explanatory IDs such as P101/M001 are labels, not UUID values.

#### 1. clinic_patients

PDF baseline only. For the current patient implementation use section 7.1.1 and migration 004, which add tenant isolation, audit, retry identity, search and concurrency fields. Other PDF tables are still planned.

Permanent patient details.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| patient_number | VARCHAR(30) | Readable identifier, generated/unique |
| first_name | VARCHAR(100) | Required |
| surname | VARCHAR(100) | Optional; single-name patients supported |
| date_of_birth | DATE | Exact date if known |
| estimated_birth_year | SMALLINT | Alternative when approximate age only |
| phone_number | VARCHAR(16) | Text; shared family numbers allowed |
| address | TEXT | Optional |
| created_at | TIMESTAMPTZ | Automatic |

Example: P101 / PAT-001 / Ravi Kumar.

Connection: One patient has many visits; clinic_visits.patient_id -> id.

#### 2. clinic_visits

Each clinic attendance.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| patient_id | UUID | Required FK -> clinic_patients.id |
| visit_date | DATE | Required attendance date |
| visit_type | VARCHAR(20) | new or follow_up |
| status | VARCHAR(25) | registered/in_consultation/completed/cancelled |
| created_at | TIMESTAMPTZ | Automatic |

Example: V201 / patient P101 / new visit.

Connection: patient_id -> clinic_patients.id; queue, prescription and bill reference visit.

#### 3. clinic_queue_entries

Waiting order for a visit.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK; PDF wording incorrectly calls this FK |
| visit_id | UUID | FK; unique visit in initial design |
| status | VARCHAR(20) | waiting/called/completed/skipped/cancelled |
| queue_date | DATE | Must match visit date |
| queue_number | INTEGER | Positive generated daily token |
| added_at | TIMESTAMPTZ | Entry time |

Example: Q301 / V201 / date 2026-12-25 / token 7.

Connection: visit_id -> clinic_visits.id -> patient.

#### 4. clinic_medicines

Doctor-maintained medicine catalogue.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| medicine_code | VARCHAR(30) | Required readable unique catalogue code |
| generic_name | VARCHAR(150) | Required salt/generic name |
| brand_name | VARCHAR(150) | Optional brand |
| strength | VARCHAR(50) | Required concentration/strength |
| dosage_form | VARCHAR(30) | Drops/tablets/ointment etc. |
| stock_unit | VARCHAR(20) | bottle/tablet/tube counted by stock |
| is_active | BOOLEAN | Default true; inactive excluded from new selection |
| created_at | TIMESTAMPTZ | Automatic |

Example: M001 / Medicine A / Salt A / bottle.

Connection: Referenced by prescription items, stock and disease-medicine links.

#### 5. clinic_diseases

Disease/diagnosis catalogue.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| disease_name | VARCHAR(200) | Required diagnosis name |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMPTZ | Automatic |

Example: D001 / Disease A.

Connection: Referenced by disease-symptom and disease-medicine links.

#### 6. clinic_symptoms

Symptom catalogue.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| symptom_name | VARCHAR(200) | Required; prevent duplicate names |
| is_active | BOOLEAN | Default true |
| created_at | TIMESTAMPTZ | Automatic |

Example: S001 / Burning.

Connection: Referenced by synonyms and disease-symptom links.

#### 7. clinic_symptom_synonyms

Alternative words for a symptom.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| symptom_id | UUID | FK -> clinic_symptoms.id |
| synonym | VARCHAR(200) | Prevent repeated synonym for the same symptom |

Example: SS001 / S001 / burning eyes.

Connection: symptom_id -> clinic_symptoms.id.

#### 8. clinic_disease_symptoms

Many-to-many symptom/disease associations.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| symptom_id | UUID | FK |
| disease_id | UUID | FK |
| context | VARCHAR(250) | Default General; part of association uniqueness |
| display_order | INTEGER | Positive doctor-maintained order |
| created_at | TIMESTAMPTZ | Automatic |

Example: S001 -> D001 / General / display order 1.

Connection: symptom_id -> clinic_symptoms.id; disease_id -> clinic_diseases.id.

#### 9. clinic_disease_medicines

Many-to-many disease/medicine catalogue links.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| disease_id | UUID | Required FK |
| medicine_id | UUID | Required FK |
| created_at | TIMESTAMPTZ | Automatic; pair should be unique |

Example: D001 -> M001 and M002; D002 -> M001.

Connection: FK disease_id -> clinic_diseases.id; medicine_id -> clinic_medicines.id. Not a patient prescription.

#### 10. clinic_prescriptions

Prescription header for one visit.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| visit_id | UUID | Required FK |
| prescription_number | VARCHAR(30) | Readable unique number |
| status | VARCHAR(20) | draft/finalized/cancelled |
| created_at | TIMESTAMPTZ | Automatic |
| finalized_at | TIMESTAMPTZ | Nullable until finalized |

Example: PR001 / V201 / RX-0001 / finalized.

Connection: visit_id -> clinic_visits.id; items reference this id.

#### 11. clinic_prescription_items

Individual prescribed medicines.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| prescription_id | UUID | Required FK |
| medicine_id | UUID | Required FK |
| dose | VARCHAR(100) | Doctor-entered amount + unit |
| frequency | VARCHAR(100) | Doctor-entered frequency |
| route | VARCHAR(50) | Doctor-entered route |
| affected_eye | VARCHAR(20) | Optional right/left/both where applicable |
| duration | VARCHAR(100) | Doctor-entered duration |
| quantity_prescribed | INTEGER | Positive supply quantity in stock_unit |
| instructions | TEXT | Optional directions |
| created_at | TIMESTAMPTZ | Automatic |

Example: PI001 / PR001 / M001 / quantity 2.

Connection: prescription_id -> clinic_prescriptions.id; medicine_id -> clinic_medicines.id.

#### 12. clinic_medicine_stocks

One current balance per medicine.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| medicine_id | UUID | FK; unique per clinic medicine |
| quantity_available | INTEGER | Default 0; cannot be negative |
| updated_at | TIMESTAMPTZ | Last balance change |

Example: M001: 20 bottles before; 2 given; 18 left.

Connection: medicine_id -> clinic_medicines.id; one balance per medicine in the clinic.

#### 13. clinic_dispensings

Actual supply events, including partial supplies.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| prescription_item_id | UUID | FK -> clinic_prescription_items.id |
| quantity_dispensed | INTEGER | Positive supplied quantity |
| dispensed_at | TIMESTAMPTZ | Supply time |
| dispensed_by | VARCHAR(100) | Staff name snapshot in PDF; stable actor FK proposed |

Example: DS001 / PI001 / quantity 2 / Staff A.

Connection: prescription_item_id -> prescription item -> medicine, prescription, visit and patient.

#### 14. clinic_bills

Visit bill and simple full payment.

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| id | UUID | PK |
| visit_id | UUID | FK -> clinic_visits.id |
| bill_number | VARCHAR(30) | Readable unique generated number |
| consultation_charge | DECIMAL(12,2) | Default 0; nonnegative |
| procedure_charge | DECIMAL(12,2) | Default 0; nonnegative |
| medicine_charge | DECIMAL(12,2) | Default 0; nonnegative |
| total_amount | DECIMAL(12,2) | Calculated sum |
| payment_status | VARCHAR(20) | unpaid or paid; default unpaid |
| payment_method | VARCHAR(20) | cash or upi; null until paid |
| paid_at | TIMESTAMPTZ | Null until full payment confirmed |
| created_at | TIMESTAMPTZ | Automatic |
| billed_by | VARCHAR(100) | Staff name snapshot in PDF; stable actor FK proposed |

Example: Consultation 300 + procedure 100 + medicine 150 = INR 550.

Connection: visit_id -> clinic_visits.id -> patient; one bill per visit is recommended.

## 8. Database Review and Proposed Change Register

Migrations 004/005 implement patient ownership/duplicate checks; 006 implements visits and queue. They are supplied and tested locally, not applied remotely by the assistant. Remaining clinical modules need separate reviewed migrations; no existing data is assigned or deleted.

| ID | Finding | Proposed action | State / priority |
| --- | --- | --- | --- |
| DB-01 | Missing tenant ownership in all 14 clinical tables | Propose tenant_id UUID NOT NULL -> saas_tenants.id on every clinic-owned table; backfill existing data only after ownership is established. | Patient tenant ownership in 004; visit/queue ownership in 006. Live readiness unverified; other modules proposed. |
| DB-02 | PDF PK/FK wording | Correct clinical_patients.is to clinic_patients.id. clinic_queue_entries.id is PK; visit_id is FK. | Documentation correction only |
| DB-03 | Cross-clinic relationships | Retain PK id; add UNIQUE(tenant_id,id) where composite references need it. Child FK (tenant_id,parent_id) must reference parent (tenant_id,id). | Same-clinic patient/visit/queue FKs defined in 004/006; remaining modules proposed. |
| DB-04 | Number/name uniqueness currently appears global | Scope patient_number, queue daily token, medicine_code, prescription_number and bill_number to tenant_id. Scope catalogue/synonym/link uniqueness likewise. Phone is not unique. | Patient number scoped in 004; daily token and one non-cancelled patient/day scoped in 006; others proposed. |
| DB-05 | Authentication/tenant tables absent from PDF | Add current saas_tenants/auth_users/auth_memberships to the consolidated design; keep managed auth.users separate. | Implemented backend dependency; full live catalog not inspected |
| DB-06 | One clinic/account and logo extensions | Track migration 001 UNIQUE(user_id) and migration 002 logo_base64 bounds. User reports logo SQL completed; 001 live application not explicitly confirmed. | Saved/tested migrations; do not claim independent remote verification |
| DB-07 | Actor names are not stable identifiers | Before dispensing/billing, consider dispensed_by_user_id / billed_by_user_id UUID references with same-clinic authorization; optional name snapshots for printed history. | Proposed; preserve existing audit meaning during any migration |
| DB-08 | Clinic signup/profile fields missing | Migration 003 adds nullable address VARCHAR(1000) and phone_number VARCHAR(25). Registration creates a new clinic/doctor/membership, with cleanup of its own partial records. | Implemented locally; contact columns confirmed absent remotely; SQL application pending |
| DB-09 | Facilities not defined | Confirm the business meaning and whether visits/queues/stock need facility scope. A future clinic_facilities table would belong to one tenant. | Decision required; no multi-clinic account dropdown |
| DB-10 | PDF medicine introduction mentions a stock batch | Remove that obsolete statement for the approved simple-stock design. No batch/expiry or movement table exists in the PDF balance model. | Documentation correction; batch feature remains deferred |
| DB-11 | Clinical intake data not represented | Define storage for complaints/duration/examination/allergies/current medicines and visit diagnosis when doctor intake is built; catalogue links are not patient findings. | Planned design; no hidden new table added now |
| DB-12 | Consistency/concurrent writes | Specify nonnegative quantities/charges, same-date queue/visit checks, one bill per visit, valid status transitions, atomic dispensing+stock updates and billing arithmetic. | Proposed constraints/transactions for future modules |

### 8.1 Tenant key and uniqueness examples — proposed

```text
clinic_patients: PK(id), FK(tenant_id -> saas_tenants.id),
  UNIQUE(tenant_id, id), UNIQUE(tenant_id, patient_number)
clinic_visits: FK(tenant_id, patient_id)
  -> clinic_patients(tenant_id, id)
clinic_queue_entries: UNIQUE(tenant_id, visit_id),
  UNIQUE(tenant_id, queue_date, queue_number)
clinic_medicine_stocks: UNIQUE(tenant_id, medicine_id)
clinic_bills: UNIQUE(tenant_id, visit_id), UNIQUE(tenant_id, bill_number)
```

These are review examples, not executable migration SQL. Apply the same clinic-consistency rule to prescription/item/dispensing and catalogue-link relationships. Backend derives tenant_id and RLS must independently restrict business reads/writes. Service-role calls bypass RLS and therefore require explicit scoped authorization.

### 8.2 Planned integrity rules

- DOB/estimated year: avoid contradictory values; decide whether one is mandatory. Derive age for the relevant date rather than persisting a changing age value.

- SQL 006 implements same-clinic/date visit/queue constraints and clinic/day advisory-lock allocation. Other write paths must preserve atomic numbering; an unprotected max()+1 is not permitted.

- Catalogue changes must not make past prescriptions unreadable. Prefer inactive catalogue flags to destructive deletion once referenced.

- Dispensing supply is recorded per prescription item; cumulative quantity must not exceed the allowed prescription balance or current stock. Save event and decrement stock together with concurrency/idempotency controls.

- Simple stock means no automatic batch/expiry tracking; direct balance adjustments lack a movement history by the user’s chosen initial scope.

- Bills: nonnegative Decimal amounts; total equals charges; paid state requires supported method and timestamp; unpaid has neither. Use backend decimal arithmetic; partial/split payments remain out of scope.

## 9. End-to-End Workflow and Flow Charts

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

### 9.3 Planned patient-to-billing workflow

```text
Staff finds or registers patient
  -> create visit and queue entry
  -> doctor reviews and records consultation
  -> doctor finalizes prescription + items
  -> staff supplies medicines (possibly partial) + updates simple stock
  -> create visit bill -> confirm full cash/UPI payment
```

Staff finds/registers patient -> creates visit and queue is implemented locally. Doctor consultation through billing remains planned. Catalogue disease/medicine/symptom associations remain separate from patient-specific findings.

## 10. EyeNova Screenshots and Evidence Register

Screenshots will be supplied by the user and inserted here as the application evolves. Capture the actual current local page, identify the scenario and date, and remove passwords, tokens, secret keys and patient identifiers. Use EyeNova screenshots only; do not label mocked test images as live system evidence.

| ID | Required capture | State |
| --- | --- | --- |
| SS-01 | Doctor sign-in page | Pending user image |
| SS-02 | Staff sign-in, Patients default and My account section | Pending user image |
| SS-03 | Doctor Clinic staff list and Create staff account menu panels | Pending user image |
| SS-04 | Doctor Clinic settings logo panel and saved clinic display | Pending user image |
| SS-05 | Staff Create visit and Today’s queue | Implemented locally; pending real user screenshots |
| SS-06 | Doctor registration and success confirmation | Pending user image; locally browser-tested with mocked API |
| SS-07 | Staff patient search, new registration, edit and conflict/duplicate examples | Pending user images; browser checks are mocked, not live patient evidence |
| SS-08 | Doctor desktop left menu and mobile expanded/collapsed menu | Pending user image; mock test captures are not live clinical evidence |
| SS-09 | Staff desktop sidebar, patient search/editor and mobile Menu/My account | Pending user screenshots; test captures use mock APIs |
| SS-10 | Direct Register patient menu, match suggestions, Use existing patient and separate-person choice | Pending user images; test captures are mocked |

**SS-05 — Screenshot pending:** Staff Create visit and Today’s queue. Insert supplied application screenshots without patient-sensitive details.

## 11. Verification and Current Evidence

| Evidence | Result / limit |
| --- | --- |
| Doctor login and GET /me | User supplied successful responses with doctor role and active clinic; no actual tokens reproduced. |
| Staff account creation | User screenshot shows an active staff account in the doctor clinic list. |
| Logo setup | User reported completion of the logo SQL step; live image upload roundtrip not independently checked. |
| Account tests | 19 mocked backend tests passed before and after module split. |
| Logo tests | 12 tests passed using actual image validation and mocked storage, including the project virtual environment. |
| Startup tests | 2 real localhost startup tests passed for new/legacy entry points; no live Supabase calls. |
| Browser regression | Desktop/mobile login, roles, staff creation/listing, logo upload/reuse, direct HTML, expiry/logout and tenant-request rejection passed with mocked account/storage APIs. |
| Migration tests | One-clinic and Base64 constraints tested in isolated temporary PostgreSQL 16 clusters; no live migration execution by the assistant. |
| Refactor compatibility | Before/after public OpenAPI schema exactly matched. |
| Clinical schema | PDF reviewed; live deployed clinical tables/policies and clinical workflows not verified. |
| Registration backend | 8 isolated tests passed: provisioning, cleanup on each insert failure, missing schema, duplicates, role/tenant rejection, validation, body bounds and credential sanitization. |
| Registration browser | Real HTML/CSS/JS, mocked API: doctor login link, static forms without JavaScript, password confirmation, duplicate retry, success clearing, desktop/mobile and no fixed logo passed. |
| Registration live readiness | REST schema confirmed address/phone_number absent; migration 003 not applied. No new remote accounts created. |
| Backend folder organisation | 19 account + 12 logo + 8 registration + 2 startup checks passed after moves; full OpenAPI contract unchanged. Browser checks use mocked remote APIs. |
| Patient backend | 10 tests passed with mocked clients: validation, staff/user-token context, scoped search/read/create/update, version conflicts, sanitized errors and forbidden identity overrides. |
| Patient PostgreSQL | Temporary PostgreSQL 16 exercised real RLS, blocked cross-clinic reads/writes, anonymous/doctor/inactive/ambiguous accounts, duplicate confirmation, concurrent candidate/retry locks, audit, immutable identity and stale edits. No remote clinical records used. |
| Patient browser | Real staff page and mocked APIs exercised search-before-create, duplicate confirmation/retry key, correction conflict/reopen, save, approximate age, safe text rendering, mobile, logout reset and denied access. |
| Live deployment boundary | Migration 004 is supplied, not executed against Supabase. Patient endpoints return actionable 503 while storage/functions are missing. Existing schema compatibility must be reviewed if an older unscoped patient table exists. |
| Doctor sidebar UI | Browser checks passed default staff list, one visible panel, active navigation item, title changes, logo and staff account actions, both doctor HTML entries, mobile menu/Escape and reset after login/logout. APIs mocked; no backend/DB changes. |
| Staff navigation UI | Patient and doctor/staff browser suites passed after structure change; both startup entry points passed. Checked default Patients, account refresh/access changes, one top-level panel, search/editor separation, draft preservation across menu sections, mobile selection/Escape and logout reset. APIs mocked; no remote writes. |
| Direct-registration matching increment | 13 patient API tests and both startup checks passed. Temporary PostgreSQL passed full-name + birth-or-phone duplication, differing-birth concurrent requests, retry and clinic/RLS checks. Browser passed direct menu access, debounce, selection, confirmation, outage/save fallback, stale responses, mobile and logout; APIs mocked. Migration 005 was not applied remotely. |
| Visit API | 8 mock-client tests passed: staff-only user-token context, tenant scoping, context, input rejection, bounded queue, status version and sanitized errors. |
| Visit PostgreSQL | Real temporary PostgreSQL 16 passed migration/preflight/rerun, RLS/FKs, follow-up eligibility, concurrent duplicate/token allocation, uncertain retry keys, cancellation/replacement, atomic rollback and status/version rules. No Supabase writes. |
| Visit browser | Real staff HTML/CSS/JS with mocked APIs passed create/retry/existing visit, follow-up choice, call/complete/cancel, stale conflict, filters, mobile and denied-access cleanup. Not live integration evidence. |
| Visit deployment boundary | Run SQL 006 after 004/005. Missing storage/RPC returns actionable 503. Assistant did not apply live SQL or generate live clinical data. |

Local patient/visit/queue tests exercise real temporary PostgreSQL RLS, cross-clinic constraints, inactive access and concurrent writes. Future rollout acceptance still requires two dedicated Supabase test-clinic accounts, real user-token API roundtrips and live migration verification. Doctor/stock/billing acceptance remains future work.

## 12. Assumptions, Risks and Open Decisions

| ID | Item | Next decision / control |
| --- | --- | --- |
| A-01 | One account, one clinic | Confirmed. Existing ambiguous memberships fail closed; do not silently choose one. |
| A-02 | Global User ID uniqueness | Current implementation requires globally unique IDs. If clinics need the same staff ID, tenant discovery/login context must be designed first. |
| A-03 | Plain HTML exception | Confirmed current preference; reconcile earlier metadata-driven constitution/specs. |
| R-01 | Clinical tenant columns/RLS absent from PDF | Resolve DB-01/03/04 before building business APIs. |
| R-02 | Session/recovery/abuse controls incomplete | Specify refresh/logout/revocation, password reset, throttling and operational monitoring before rollout. |
| R-03 | Cross-service staff provisioning can partially fail | Current compensation exists; durable retry/idempotency/reconciliation remains pending. |
| R-04 | Facility meaning and queue scope unclear | Clarify facility definition before introducing facility FKs or per-facility queues. |
| R-05 | Existing user-entered clinical data may need migration | Inspect actual catalog/ownership before schema changes; no assumed backfill or destructive cleanup. |
| R-06 | Name-only audit values | Review stable actor IDs before dispensing/billing are implemented. |
| R-07 | Logo payload growth | Original/upload/storage/DB caps implemented; reuse separate GET and avoid copying image text into every record. |
| R-08 | Clinical catalogue scope/ownership | Decide clinic-owned vs shared read-only seed catalogues. Recommendation here is clinic-owned for doctor-customizable data. |

## 13. Living Document Update Procedure

- Keep this Word file as the senior-review LLD and the Markdown companion as a searchable editable mirror. Technical execution history remains in backend/login/README.md.

- For a new feature, extend the module register and add: use case ID, actor/preconditions, full happy/error paths, screen/controls, field/UI/DB table, four-layer mapping, APIs, schema impact, screenshot and tests.

- Record proposed DB changes with a DB/change ID first. Review ownership, constraints, existing data and migration/rollback before executing SQL.

- When a decision changes, update the current-state text rather than accumulating contradictory active specifications; retain its revision entry and previous-file backup.

- Insert user screenshots in SS slots with captions. Avoid real credentials or sensitive patient content.

- Bump the draft version after a reviewed increment. Approval names/dates remain blank until the senior actually reviews them.

### 13.1 Suggested next increment

Apply pending migrations in order (003 clinic details, 004 patients, 005 duplicate-check upgrade, 006 visits/queue). Use dedicated test-clinic accounts to verify patient -> Create visit -> Today’s queue. Next discuss doctor consultation/intake fields and permissions before implementing prescriptions, inventory or billing.

## 14. Acronyms

| Term | Meaning |
| --- | --- |
| LLD | Low Level Design |
| SaaS | Software as a Service |
| Tenant | One independent clinic/customer |
| PK / FK | Primary key / foreign key |
| RLS | Row Level Security |
| UUID | Universally unique identifier |
| API / REST | Application interface / HTTP resource endpoints |
| E2E | End-to-end |
| OCR | Optical character recognition; deferred |
| MiB / KiB | 1,048,576 / 1,024 bytes |
| Base64 | Text encoding used here for a bounded clinic image |
| UPI | Unified Payments Interface; planned bill payment method |

End of Draft 0.9 — open for senior review and incremental updates.
