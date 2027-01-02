# EyeNova: Code Walkthrough

How the system works, workflow by workflow, with the file, function and line number of each step. No code is copied here; open the file at the line.

## 1. The big picture

A click on a page runs a JavaScript function. It calls an address starting with /api. A Python (FastAPI) function receives it, checks who is asking, and reads or writes Supabase. The answer goes back and JavaScript updates the page.

Page (HTML) -> script (JavaScript) -> /api request -> route (Python) -> Supabase (login, tables, database functions)

| Folder | What is inside |
|---|---|
| frontend/pages | The five HTML pages |
| frontend/auth | Login, session, logout and shared screen helpers |
| frontend/staff, frontend/patients, frontend/visits | Staff screens |
| frontend/doctor | Doctor screens |
| backend | Python server: one folder for each feature |
| db/migrations | SQL files: tables, security rules and database functions |

### Six database words

| Word | Meaning here |
|---|---|
| Table | A collection of one kind of record, such as patients |
| Row | One patient, visit or staff member |
| Column | One detail, such as first_name |
| Primary key | The value that names one row, usually id |
| Foreign key | A column that points to a row in another table |
| Constraint | A rule the database enforces, such as one open visit per patient |

## 2. How the application starts

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | F5 in VS Code runs uvicorn with backend.main:app | "EyeNova backend" | [.vscode/launch.json:5](../.vscode/launch.json#L5) |
| 2 | Entry file only takes the app from app/main.py | app | [backend/main.py:3](../backend/main.py#L3) |
| 3 | The application is created and every feature's routes are added | include_router | [backend/app/main.py:27](../backend/app/main.py#L27) |
| 4 | Style and script folders are published under /assets | app.mount | [backend/app/main.py:48](../backend/app/main.py#L48) |
| 5 | Keys are read from backend/login/.env | setting | [backend/core/supabase_client.py:21](../backend/core/supabase_client.py#L21) |
| 6 | A Supabase client is made for each request | new_client | [backend/core/supabase_client.py:48](../backend/core/supabase_client.py#L48) |
| 7 | The address / or /login sends the doctor login page | doctor_login_page | [backend/app/main.py:138](../backend/app/main.py#L138) |

## 3. How every request is checked

This happens before any protected data is read or written. Explain it once, then refer back to it.

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | The browser sends the login token with the request | request | [frontend/auth/api.js:6](../frontend/auth/api.js#L6) |
| 2 | Server takes the token; a check done in the last 60 seconds is reused | get_current_user | [backend/core/dependencies.py:122](../backend/core/dependencies.py#L122) |
| 3 | Supabase confirms the token, and the profile must be active | fetch_account | [backend/core/dependencies.py:83](../backend/core/dependencies.py#L83) |
| 4 | The server finds the user's one clinic and role. The browser never sends a clinic ID | resolve_account_clinic | [backend/core/dependencies.py:44](../backend/core/dependencies.py#L44) |
| 5 | Doctor-only routes check the role | require_clinic_doctor | [backend/core/dependencies.py:159](../backend/core/dependencies.py#L159) |
| 6 | Staff-only routes check the role | get_staff_context | [backend/core/dependencies.py:144](../backend/core/dependencies.py#L144) |
| 7 | The database checks again with its own rules (Row Level Security and function checks) | clinic_can_manage_patients | [db/migrations/004_clinic_patients.sql:44](../db/migrations/004_clinic_patients.sql#L44) |

```mermaid
flowchart TD
  A[Doctor registers the clinic] --> B[Doctor sets logo, paper and files]
  B --> C[Doctor creates staff]
  C --> D[Staff signs in]
  D --> E{Patient known?}
  E -- No --> F[Register patient]
  E -- Yes --> G[Add to queue]
  F --> H[Today's queue]
  G --> H
  H --> I[Doctor calls the patient]
  I --> J[Write notes, diagnosis and Rx]
  J --> K[Save and print]
  K --> L[Complete]
```

## 4. Workflow 1: Doctor registration

```text
Create doctor account button
 → register.js checks passwords and logo
 → POST /api/auth/register
    → register()  checks size and fields
    → register_doctor()
       → create login in Supabase Auth
       → insert saas_tenants    (the clinic)
       → insert auth_users      (the person)
       → insert auth_memberships (role = doctor)
       → on any failure: cleanup_registration()
 → "Account created"
```

This creates a new clinic and its doctor. Page: /register.

*Doctor registration page*

![Doctor registration page](../lld_documnet/screenshots/registration.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor fills the form | register-form | [frontend/pages/doctor_register.html:39](../frontend/pages/doctor_register.html#L39) |
| 2 | Script checks that passwords match and the logo is a small picture | on submit | [frontend/auth/register.js:15](../frontend/auth/register.js#L15) |
| 3 | Sends POST /api/auth/register | fetch | [frontend/auth/register.js:50](../frontend/auth/register.js#L50) |
| 4 | Server limits the request size and checks every field | register | [backend/registration/routes.py:166](../backend/registration/routes.py#L166) |
| 5 | Field rules: clinic name, phone, User ID, password | RegistrationRequest | [backend/registration/routes.py:21](../backend/registration/routes.py#L21) |
| 6 | The logo is checked and made smaller | normalize_clinic_logo | [backend/clinic/routes.py:33](../backend/clinic/routes.py#L33) |
| 7 | Runs the steps: check, create the login, save the records | register_doctor | [backend/registration/routes.py:130](../backend/registration/routes.py#L130) |
| 8 | Stops early if the User ID is taken | check_can_register | [backend/registration/routes.py:79](../backend/registration/routes.py#L79) |
| 9 | Creates the login in Supabase Auth | create_login | [backend/staff/routes.py:115](../backend/staff/routes.py#L115) |
| 10 | Inserts the clinic, profile and doctor membership | create_clinic_records | [backend/registration/routes.py:86](../backend/registration/routes.py#L86) |
| 11 | If any step fails, what was already created is removed | cleanup_registration | [backend/registration/routes.py:54](../backend/registration/routes.py#L54) |

Tables written: saas_tenants (the clinic), auth_users (the person), auth_memberships (person, clinic, role = doctor). The password is kept only by Supabase Auth, never in our tables.

**Example rows** (short names instead of real IDs):

```text
saas_tenants:     id = CLINIC_A,  tenant_name = "Sample Eye Clinic"
auth_users:       id = DOCTOR_A,  login_id = "drsample"
auth_memberships: user_id = DOCTOR_A, tenant_id = CLINIC_A, role = doctor
```

## 5. Workflow 2: Login (doctor and staff use the same code)

```text
Sign in button
 → POST /api/auth/login
    → find login_id in auth_users
    → Supabase Auth checks the password
    → resolve_account_clinic()  finds clinic and role
 → token returned
 → GET /api/auth/me
 → save token for this tab
 → dashboard page → portal.js start() → screens of that role
```

*Doctor login page*

![Doctor login page](../lld_documnet/screenshots/login_doctor.png)

*Staff login page*

![Staff login page](../lld_documnet/screenshots/login_staff.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | User presses Sign in | on submit | [frontend/auth/login.js:17](../frontend/auth/login.js#L17) |
| 2 | Server receives the User ID and password | login | [backend/auth/routes.py:68](../backend/auth/routes.py#L68) |
| 3 | Finds the active profile for the User ID | find_login | [backend/auth/routes.py:25](../backend/auth/routes.py#L25) |
| 4 | Supabase checks the password | check_password | [backend/auth/routes.py:46](../backend/auth/routes.py#L46) |
| 5 | Clinic and role are added to the answer | resolve_account_clinic | [backend/auth/routes.py:77](../backend/auth/routes.py#L77) |
| 6 | Script asks for the account and refuses a staff account on the doctor page, and the reverse | get_my_account | [backend/auth/routes.py:93](../backend/auth/routes.py#L93) |
| 7 | The token is kept for this browser tab only | save | [frontend/auth/session.js:14](../frontend/auth/session.js#L14) |
| 8 | Dashboard page opens and checks the account again before showing anything | start | [frontend/auth/portal.js:79](../frontend/auth/portal.js#L79) |
| 9 | The scripts of that role are started | openWorkspace | [frontend/auth/portal.js:62](../frontend/auth/portal.js#L62) |
| 10 | Every later call carries the token; an ended session signs out | api | [frontend/auth/portal.js:31](../frontend/auth/portal.js#L31) |

## 6. Workflow 3: Doctor sets up the clinic (Clinic settings)

### 6.1 Clinic logo

*Clinic logo*

![Clinic logo](../lld_documnet/screenshots/clinic_logo.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor chooses a picture and saves | on submit | [frontend/doctor/workspace.js:169](../frontend/doctor/workspace.js#L169) |
| 2 | Server checks the request | upload_clinic_logo | [backend/clinic/routes.py:153](../backend/clinic/routes.py#L153) |
| 3 | Saved on the clinic's row | save_clinic_logo | [backend/clinic/routes.py:121](../backend/clinic/routes.py#L121) |
| 4 | Shown to doctor and staff | load | [frontend/auth/clinic_logo.js:43](../frontend/auth/clinic_logo.js#L43) |

### 6.2 Prescription paper

*Prescription paper set-up*

![Prescription paper set-up](../lld_documnet/screenshots/paper_setup.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor chooses the paper picture | on change | [frontend/doctor/paper/setup/setup.js:72](../frontend/doctor/paper/setup/setup.js#L72) |
| 2 | The browser finds the empty writing area | find | [frontend/doctor/paper/setup/blank_area.js:89](../frontend/doctor/paper/setup/blank_area.js#L89) |
| 3 | Or the doctor clicks a ready template | useTemplate | [frontend/doctor/paper/setup/setup.js:111](../frontend/doctor/paper/setup/setup.js#L111) |
| 4 | Items are dragged, resized or removed on the preview | place | [frontend/doctor/paper/setup/marks.js:100](../frontend/doctor/paper/setup/marks.js#L100) |
| 5 | A dragged label fits itself to the printed line | find | [frontend/doctor/paper/setup/snap.js:32](../frontend/doctor/paper/setup/snap.js#L32) |
| 6 | Doctor saves | on submit | [frontend/doctor/paper/setup/setup.js:138](../frontend/doctor/paper/setup/setup.js#L138) |
| 7 | Picture is checked and cleaned | clean_paper_image | [backend/prescription_paper/images.py:33](../backend/prescription_paper/images.py#L33) |
| 8 | Picture goes to private storage; positions go to clinic_paper_formats | save_paper | [backend/prescription_paper/routes.py:127](../backend/prescription_paper/routes.py#L127) |
| 9 | An earlier version can be used again | use_paper | [backend/prescription_paper/routes.py:248](../backend/prescription_paper/routes.py#L248) |

### 6.3 Diagnosis file and Rx file (Excel)

*Diagnosis file and Rx file*

![Diagnosis file and Rx file](../lld_documnet/screenshots/settings_files.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor uploads an Excel file | upload | [frontend/doctor/rule_files.js:119](../frontend/doctor/rule_files.js#L119) |
| 2 | Server reads the sheets and refuses wrong rows | read_rules | [backend/rule_files/excel.py:168](../backend/rule_files/excel.py#L168) |
| 3 | Only rows that are not in the clinic's file yet are added; the rest are listed as skipped | add_new_rows | [backend/rule_files/excel.py:252](../backend/rule_files/excel.py#L252) |
| 4 | The result is saved as a new version | save_version | [backend/rule_files/routes.py:143](../backend/rule_files/routes.py#L143) |
| 5 | Or the doctor types one entry on screen | add_entry | [backend/rule_files/routes.py:175](../backend/rule_files/routes.py#L175) |
| 6 | The entry is written into the Excel file itself | change_workbook | [backend/rule_files/excel.py:215](../backend/rule_files/excel.py#L215) |

## 7. Workflow 4: Doctor creates a staff account

```text
Create staff account button
 → POST /api/staff        (with the doctor's token)
    → get_current_user()      who is this?
    → require_clinic_doctor() must be a doctor
    → create login in Supabase Auth
    → insert auth_users
    → insert auth_memberships (tenant_id = doctor's clinic, role = staff)
```

*Doctor: staff accounts*

![Doctor: staff accounts](../lld_documnet/screenshots/staff_list.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor fills name, User ID and password | on submit | [frontend/doctor/workspace.js:213](../frontend/doctor/workspace.js#L213) |
| 2 | Server checks the fields | StaffCreateRequest | [backend/staff/routes.py:19](../backend/staff/routes.py#L19) |
| 3 | Only a doctor may continue; the clinic comes from the doctor's own account | create_staff | [backend/staff/routes.py:129](../backend/staff/routes.py#L129) |
| 4 | Creates the Supabase login, the profile and a membership with role = staff | create_staff | [backend/staff/routes.py:115](../backend/staff/routes.py#L115) |
| 5 | A half-made account is removed if something fails | cleanup_new_staff | [backend/staff/routes.py:93](../backend/staff/routes.py#L93) |
| 6 | The staff list is shown | loadStaff, list_staff | [backend/staff/routes.py:57](../backend/staff/routes.py#L57) |

```text
auth_users:       id = STAFF_A, login_id = "reception1"
auth_memberships: user_id = STAFF_A, tenant_id = CLINIC_A, role = staff
```

The clinic ID is taken from the signed-in doctor, so a doctor cannot create staff in another clinic.

## 8. Workflow 5: Staff work area

Staff sign in at /staff/login (same steps as Workflow 2).

*Staff: Today's queue*

![Staff: Today's queue](../lld_documnet/screenshots/staff_queue.png)

*Staff: My account*

![Staff: My account](../lld_documnet/screenshots/my_account.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | The sidebar switches between screens | select | [frontend/staff/workspace.js:42](../frontend/staff/workspace.js#L42) |
| 2 | Home screen is Today's queue | load | [frontend/staff/dashboard.js:137](../frontend/staff/dashboard.js#L137) |
| 3 | The list is drawn with its counts | show | [frontend/staff/dashboard.js:116](../frontend/staff/dashboard.js#L116) |
| 4 | It reads again every 30 seconds | REFRESH_EVERY | [frontend/staff/dashboard.js:183](../frontend/staff/dashboard.js#L183) |
| 5 | "Find" and the search box send what was typed; the server works out whether it is a number or words | search_filters | [backend/patients/routes.py:76](../backend/patients/routes.py#L76) |
| 6 | My account shows the staff member's details | show | [frontend/staff/account.js:18](../frontend/staff/account.js#L18) |
| 7 | A completed row has Dispense and Bill buttons | rowButton | [frontend/staff/dashboard.js:51](../frontend/staff/dashboard.js#L51) |
| 8 | The date box shows the list of any earlier day | dayPicker | [frontend/auth/ui.js:87](../frontend/auth/ui.js#L87) |

## 9. Workflow 6: Staff registers a patient

```text
Save patient button
 → formDetails()
 → POST /api/patients
    → PatientCreate checks every field
    → patient_context()  staff only
    → call clinic_register_patient(...)
       → staff allowed for this clinic?
       → same request sent twice? return the first patient
       → possible duplicate? refuse (409)
       → next number from clinic_daily_counters
       → insert clinic_patients
          → trigger clinic_queue_new_patient
             → clinic_create_visit(...)
                → insert clinic_visits
                → insert clinic_queue_entries
    → todays_queue_number()
 → pop-up with patient number and queue number
```

This is the best workflow to show in debug mode.

*Register a patient*

![Register a patient](../lld_documnet/screenshots/patient_register.png)

*Possible duplicate warning*

![Possible duplicate warning](../lld_documnet/screenshots/duplicate_patient.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | A blank form opens with a retry ID, so a repeated Save makes only one patient | create | [frontend/patients/patient_form.js:88](../frontend/patients/patient_form.js#L88) |
| 2 | Staff presses Save patient | on submit | [frontend/patients/patient_form.js:195](../frontend/patients/patient_form.js#L195) |
| 3 | The form is turned into data | formDetails | [frontend/patients/patient_form.js:172](../frontend/patients/patient_form.js#L172) |
| 4 | Server checks every field: names, mobile number, birth details, Aadhaar last 4 | PatientCreate | [backend/patients/schemas.py:13](../backend/patients/schemas.py#L13) |
| 5 | Only staff may continue; the staff member's own token is used | patient_context | [backend/patients/routes.py:28](../backend/patients/routes.py#L28) |
| 6 | Route calls the database function | create_patient | [backend/patients/routes.py:139](../backend/patients/routes.py#L139) |
| 7 | Database: checks access, repeat request and duplicate, makes the patient number, saves | clinic_register_patient | [db/migrations/020_remove_unused_columns.sql:28](../db/migrations/020_remove_unused_columns.sql#L28) |
| 8 | A trigger adds the new patient to today's queue in the same transaction | clinic_queue_new_patient | [db/migrations/009_new_patient_joins_queue.sql:7](../db/migrations/009_new_patient_joins_queue.sql#L7) |
| 9 | The queue number is read and returned | todays_queue_number | [backend/patients/routes.py:94](../backend/patients/routes.py#L94) |
| 10 | A pop-up shows patient number and queue number | savedText | [frontend/patients/patient_form.js:187](../frontend/patients/patient_form.js#L187) |

Patient number = date as ddmmyyyy followed by the day's count, for example 3112202601.

Duplicate rule: same first name and surname, and the same birth details or the same mobile number. Staff can tick "different person" and save.

All these inserts are one transaction: if the queue step fails, the patient is not saved either.

```text
clinic_patients:      id = PATIENT_A, tenant_id = CLINIC_A, patient_number = 3112202601
clinic_visits:        id = VISIT_A, patient_id = PATIENT_A, visit_type = new
clinic_queue_entries: visit_id = VISIT_A, queue_number = 1, status = waiting
```

The patient number is what people read. The other tables point to the patient's internal ID, not to the number.

## 10. Workflow 7: Staff searches and corrects a patient

*Search patients*

![Search patients](../lld_documnet/screenshots/patient_search.png)

*Edit patient*

![Edit patient](../lld_documnet/screenshots/patient_edit.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Staff types a name, village, mobile number or Patient ID in one box | search | [frontend/patients/patient_search.js:78](../frontend/patients/patient_search.js#L78) |
| 2 | Server searches only this clinic, 25 at a time | search_patients | [backend/patients/routes.py:113](../backend/patients/routes.py#L113) |
| 3 | Results table is drawn | render | [frontend/patients/patient_search.js:46](../frontend/patients/patient_search.js#L46) |
| 4 | View / edit loads one patient | edit | [frontend/patients/patient_form.js:115](../frontend/patients/patient_form.js#L115) |
| 5 | Saving is refused if another person changed the record meanwhile (version number) | update_patient | [backend/patients/routes.py:170](../backend/patients/routes.py#L170) |

## 11. Workflow 8: Staff adds a returning patient to the queue

```text
Add to queue button
 → GET /api/visits/patients/{id}/context
    → already Waiting or With doctor today? show that row and stop
 → staff confirms Follow-up or New consultation
 → POST /api/visits
    → call clinic_create_visit(...)
       → lock this clinic's day, so two staff cannot get the same number
       → insert clinic_visits
       → insert clinic_queue_entries (highest number + 1)
 → queue opens with the row marked
```

*Add to queue*

![Add to queue](../lld_documnet/screenshots/add_to_queue.png)

*Same patient twice in one day*

![Same patient twice in one day](../lld_documnet/screenshots/queue_second_visit.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Add to queue on a search result | openForPatient | [frontend/visits/visits.js:41](../frontend/visits/visits.js#L41) |
| 2 | Server reads the patient, the last visit and any open visit today | visit_context | [backend/visits/routes.py:51](../backend/visits/routes.py#L51) |
| 3 | Staff confirms Follow-up or New consultation | on submit | [frontend/visits/visits.js:82](../frontend/visits/visits.js#L82) |
| 4 | Route calls the database function | create_visit | [backend/visits/routes.py:115](../backend/visits/routes.py#L115) |
| 5 | Database saves the visit and the next queue number together | clinic_create_visit | [db/migrations/021_more_than_one_visit_a_day.sql:11](../db/migrations/021_more_than_one_visit_a_day.sql#L11) |
| 6 | The queue opens and marks the row | highlight | [frontend/staff/dashboard.js:188](../frontend/staff/dashboard.js#L188) |

A patient who is still Waiting or With doctor is not added twice. After Completed they can be added again with a new number.

No new patient row is made: a returning patient gets only a new visit and a new queue entry.

## 12. Workflow 9: Doctor's dashboard and queue

```text
Doctor presses Call / Complete / Cancel
 → PATCH /api/doctor/queue/{id}/status
    → require_clinic_doctor()
    → call clinic_set_queue_status(...)
       → today's entry? version unchanged? move allowed?
       → update clinic_visits status
       → update clinic_queue_entries status
```

*Doctor's dashboard*

![Doctor's dashboard](../lld_documnet/screenshots/doctor_dashboard.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor screens are started after login | openSession | [frontend/doctor/workspace.js:265](../frontend/doctor/workspace.js#L265) |
| 2 | Today's list is requested | load | [frontend/doctor/todays_opd.js:124](../frontend/doctor/todays_opd.js#L124) |
| 3 | Server checks the doctor and counts new and follow-up | todays_opd | [backend/visits/doctor_routes.py:19](../backend/visits/doctor_routes.py#L19) |
| 4 | Database returns today's patients of this clinic | clinic_todays_opd | [db/migrations/015_doctor_queue_actions.sql:28](../db/migrations/015_doctor_queue_actions.sql#L28) |
| 5 | One row is drawn for each patient | row | [frontend/doctor/todays_opd.js:60](../frontend/doctor/todays_opd.js#L60) |
| 6 | Call, Complete, Cancel | change | [frontend/doctor/todays_opd.js:25](../frontend/doctor/todays_opd.js#L25) |
| 7 | Server passes the change on | change_status | [backend/visits/doctor_routes.py:48](../backend/visits/doctor_routes.py#L48) |
| 8 | Database allows only valid changes and only for the doctor | clinic_set_queue_status | [db/migrations/015_doctor_queue_actions.sql:5](../db/migrations/015_doctor_queue_actions.sql#L5) |
| 9 | The list reads itself again every 30 seconds and on returning to the tab | inSight | [frontend/doctor/todays_opd.js:149](../frontend/doctor/todays_opd.js#L149) |
| 10 | The doctor can pick an earlier day: view only (SQL 023) | clinic_todays_opd | [db/migrations/023_day_wise_list.sql:7](../db/migrations/023_day_wise_list.sql#L7) |

Status moves: Waiting -> With doctor -> Completed. Waiting or With doctor can be Cancelled, and With doctor can go back to Waiting.

## 13. Workflow 10: Doctor writes the prescription (Patient Intake)

```text
Doctor clicks a patient
 → GET /api/doctor/visits/{visit_id}/consultation
    → call clinic_open_consultation(...)
 → fill() writes notes and patient details
 → paper_sheet places each box on the clinic paper
Doctor presses Save
 → PUT /api/doctor/visits/{visit_id}/consultation   (notes + version)
    → call clinic_save_consultation(...)
       → version still the same? else refuse (409)
       → insert or update clinic_consultations, version + 1
```

*Patient Intake*

![Patient Intake](../lld_documnet/screenshots/intake.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Doctor clicks a patient; unsaved notes are asked about first | open | [frontend/doctor/intake.js:103](../frontend/doctor/intake.js#L103) |
| 2 | Server returns the patient and the saved notes | open_consultation | [backend/consultations/routes.py:37](../backend/consultations/routes.py#L37) |
| 3 | Database reads them | clinic_open_consultation | [db/migrations/012_prescription_notes.sql:58](../db/migrations/012_prescription_notes.sql#L58) |
| 4 | Notes are put on the sheet | fill | [frontend/doctor/intake.js:62](../frontend/doctor/intake.js#L62) |
| 5 | The clinic's paper is placed behind the sheet | show | [frontend/doctor/paper/paper_sheet.js:91](../frontend/doctor/paper/paper_sheet.js#L91) |
| 6 | Each box and patient detail goes to its saved position | arrange | [frontend/doctor/paper/paper_sheet.js:43](../frontend/doctor/paper/paper_sheet.js#L43) |
| 7 | A phrase button writes into its box, never twice | addPhrase | [frontend/doctor/intake.js:150](../frontend/doctor/intake.js#L150) |
| 8 | Notes save themselves two seconds after typing stops; Save does it at once | saveSoon | [frontend/doctor/intake.js:236](../frontend/doctor/intake.js#L236) |
| 9 | Before another patient or log out, anything unsaved is saved | savedFirst | [frontend/doctor/intake.js:252](../frontend/doctor/intake.js#L252) |
| 10 | Server checks the 24 fields | save_consultation | [backend/consultations/routes.py:44](../backend/consultations/routes.py#L44) |
| 11 | Database saves; an older copy cannot overwrite a newer one | clinic_save_consultation | [db/migrations/020_remove_unused_columns.sql:99](../db/migrations/020_remove_unused_columns.sql#L99) |

```text
clinic_consultations: visit_id = VISIT_A, chief_complaints = "...", rx = "...", version = 1
```

There is one row of notes per visit. Saving again updates it; it does not add another.

## 14. Workflow 11: Possible diagnosis, Rx and Advice

```text
Diagnosis button
 → load()  starter list + the clinic's own Excel rows
 → rank()  scores chief complaints and history
 → doctor ticks diagnoses
 → Final diagnosis → Impressions, then Rx and Advice lines
 → doctor clicks the lines wanted
 → Save (Workflow 10)
```

The system only suggests. The doctor decides.

*Possible diagnosis*

![Possible diagnosis](../lld_documnet/screenshots/diagnosis.png)

*Rx and Advice*

![Rx and Advice](../lld_documnet/screenshots/rx_advice.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Diagnosis button opens the panel | open | [frontend/doctor/diagnosis.js:86](../frontend/doctor/diagnosis.js#L86) |
| 2 | Starter list is read, replaced by the clinic's own files where uploaded | load | [frontend/doctor/diagnosis.js:19](../frontend/doctor/diagnosis.js#L19) |
| 3 | Complaints and history are scored; the ten most likely are listed | rank | [frontend/doctor/diagnosis_rank.js:157](../frontend/doctor/diagnosis_rank.js#L157) |
| 4 | "No pain" is not counted as a complaint | written | [frontend/doctor/diagnosis_rank.js:85](../frontend/doctor/diagnosis_rank.js#L85) |
| 5 | Final diagnosis writes Impressions and shows Rx and Advice lines | finalDiagnosis | [frontend/doctor/diagnosis.js:187](../frontend/doctor/diagnosis.js#L187) |
| 6 | A click adds a line; a second click removes it | toggleLine | [frontend/doctor/diagnosis.js:119](../frontend/doctor/diagnosis.js#L119) |

## 15. Workflow 12: Returning patient's last visit

*Last visit*

![Last visit](../lld_documnet/screenshots/earlier_visits.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Earlier visits are requested when a patient is opened | load | [frontend/doctor/history.js:115](../frontend/doctor/history.js#L115) |
| 2 | Server route | previous_visits | [backend/consultations/routes.py:58](../backend/consultations/routes.py#L58) |
| 3 | Database returns up to 20 earlier visits | clinic_previous_consultations | [db/migrations/021_more_than_one_visit_a_day.sql:41](../db/migrations/021_more_than_one_visit_a_day.sql#L41) |
| 4 | A date square for each visit; a click shows it | show | [frontend/auth/visit_tiles.js:43](../frontend/auth/visit_tiles.js#L43) |
| 5 | Staff see the same squares under View / edit, with medicines only | show | [frontend/staff/visit_history.js:52](../frontend/staff/visit_history.js#L52) |
| 6 | Old values are copied only into empty boxes | copy | [frontend/doctor/history.js:50](../frontend/doctor/history.js#L50) |
| 7 | Their own address for the staff list | visit_history | [backend/visits/history.py:26](../backend/visits/history.py#L26) |

## 16. Workflow 13: Print and log out

*Printed A4 page*

![Printed A4 page](../lld_documnet/screenshots/printed_page.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Print saves first, so the record matches the paper | on click | [frontend/doctor/intake.js:261](../frontend/doctor/intake.js#L261) |
| 2 | Notes are placed on the A4 page | placeOnPaper | [frontend/doctor/print.js:49](../frontend/doctor/print.js#L49) |
| 3 | Long text is made smaller until it fits | fit | [frontend/doctor/print.js:66](../frontend/doctor/print.js#L66) |
| 4 | The browser's print window opens | print | [frontend/doctor/print.js:173](../frontend/doctor/print.js#L173) |
| 5 | Log out clears patient data from the screen and forgets the token | signOut | [frontend/auth/portal.js:15](../frontend/auth/portal.js#L15) |

## 17. Workflow 14: Staff dispenses medicine

```text
Dispense button on a search result
 → GET /api/dispensing/patients/{id}
    → call clinic_dispensing_record(...)   Rx box only, not the doctor's other notes
    → medicine_lines()  splits the Rx text into medicines
 → staff ticks medicines and types quantities
 → POST /api/dispensing
    → call clinic_dispense(...)
       → medicine written on the prescription?
       → insert clinic_dispensings (all ticked lines, or none)
```

*Dispense medicine*

![Dispense medicine](../lld_documnet/screenshots/dispense.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Staff opens a patient's prescription | openForPatient | [frontend/staff/dispense.js:164](../frontend/staff/dispense.js#L164) |
| 2 | Server reads the prescriptions and history | patient_record | [backend/dispensing/routes.py:59](../backend/dispensing/routes.py#L59) |
| 3 | The Rx text is split into medicine and dosage | medicine_lines | [backend/dispensing/rx_lines.py:12](../backend/dispensing/rx_lines.py#L12) |
| 4 | Database returns only this clinic's records | clinic_dispensing_record | [db/migrations/022_dispense_medicine.sql:22](../db/migrations/022_dispense_medicine.sql#L22) |
| 5 | Ticked lines and quantities are checked on screen | tickedItems | [frontend/staff/dispense.js:117](../frontend/staff/dispense.js#L117) |
| 6 | Route passes them on | dispense | [backend/dispensing/routes.py:72](../backend/dispensing/routes.py#L72) |
| 7 | Database saves them, once for each prescription line | clinic_dispense | [db/migrations/022_dispense_medicine.sql:66](../db/migrations/022_dispense_medicine.sql#L66) |

## 18. Workflow 15: Staff bills a patient

```text
Bill button (search result or completed row)
 → GET /api/billing/patients/{id}
    → call clinic_patient_bills(...)   patient, clinic details, earlier bills
 → staff types consulting, procedure and medicine charges
 → POST /api/billing
    → call clinic_create_bill(...)
       → same request sent twice? return the first bill
       → next number from clinic_daily_counters
       → insert clinic_bills
 → receipt on screen → Print receipt
```

*Bill patient*

![Bill patient](../lld_documnet/screenshots/bill.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Staff opens a patient's bill | openForPatient | [frontend/staff/billing.js:289](../frontend/staff/billing.js#L289) |
| 2 | Server reads the patient, clinic and earlier bills | patient_bills | [backend/billing/routes.py:41](../backend/billing/routes.py#L41) |
| 3 | Amounts are checked on screen and on the server | NewBill | [backend/billing/schemas.py:28](../backend/billing/schemas.py#L28) |
| 4 | Route passes the bill on | create_bill | [backend/billing/routes.py:48](../backend/billing/routes.py#L48) |
| 5 | Database gives the number of the day and saves | clinic_create_bill | [db/migrations/024_bill_patient.sql:75](../db/migrations/024_bill_patient.sql#L75) |
| 6 | Receipt is drawn and printed | showReceipt | [frontend/staff/billing.js:76](../frontend/staff/billing.js#L76) |

## 19. Workflow 16: Doctor speaks instead of clicking

```text
Click a box on the paper → Speak
 → vocabulary()  the phrases of that box, without words the model does not have
 → Vosk listens only for these, inside the browser
 → find()  turns the words heard into phrases; a denied one is left out
 → showHeard()  writes them into the box; the patient bar says what was written
 → wrong? Undo
```

*Speak*

![Speak](../lld_documnet/screenshots/voice.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | The limited list is built | vocabulary | [frontend/doctor/voice/voice.js:75](../frontend/doctor/voice/voice.js#L75) |
| 2 | The library and model are loaded once | load | [frontend/doctor/voice/engine.js:32](../frontend/doctor/voice/engine.js#L32) |
| 3 | The microphone is listened to | listen | [frontend/doctor/voice/engine.js:58](../frontend/doctor/voice/engine.js#L58) |
| 4 | Words heard become phrases; a denied one is left out; unclear ones are marked | find | [frontend/doctor/voice/match.js:66](../frontend/doctor/voice/match.js#L66) |
| 5 | The phrases are written into the box | showHeard | [frontend/doctor/voice/voice.js:101](../frontend/doctor/voice/voice.js#L101) |
| 6 | The last writing can be taken back | undo | [frontend/doctor/voice/voice.js:123](../frontend/doctor/voice/voice.js#L123) |
| 7 | While typing, matching phrases are offered | matching | [frontend/doctor/typing.js:39](../frontend/doctor/typing.js#L39) |
| 8 | Tab or a click takes one | take | [frontend/doctor/typing.js:90](../frontend/doctor/typing.js#L90) |

## 20. Workflow 17: Remove from the queue; correct or delete a bill

```text
Remove (waiting row) → confirm → POST /api/visits/queue/{id}/remove
 → call clinic_remove_from_queue(...)  refused if workup, medicine, bill, or already called
 → marked cancelled; nothing is erased

Edit or Delete (earlier bill) → PUT /api/billing/{number}  or  POST .../delete
 → the old amounts or the deletion are kept with who and when
```

*Today's queue with Remove*

![Today's queue with Remove](../lld_documnet/screenshots/staff_queue.png)

*A corrected and a deleted bill*

![A corrected and a deleted bill](../lld_documnet/screenshots/bill.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Staff presses Remove and confirms | remove | [frontend/staff/dashboard.js:61](../frontend/staff/dashboard.js#L61) |
| 2 | Server passes it on and explains a refusal | remove_from_queue | [backend/visits/routes.py:173](../backend/visits/routes.py#L173) |
| 3 | Database checks and marks it cancelled | clinic_remove_from_queue | [db/migrations/026_remove_from_queue.sql:6](../db/migrations/026_remove_from_queue.sql#L6) |
| 4 | Edit fills the three boxes with the bill | startCorrection | [frontend/staff/billing.js:136](../frontend/staff/billing.js#L136) |
| 5 | The correction is sent | save | [frontend/staff/billing.js:218](../frontend/staff/billing.js#L218) |
| 6 | Database keeps the amounts before | clinic_correct_bill | [db/migrations/025_correct_and_delete_bills.sql:52](../db/migrations/025_correct_and_delete_bills.sql#L52) |
| 7 | A deleted bill is only marked | clinic_delete_bill | [db/migrations/025_correct_and_delete_bills.sql:78](../db/migrations/025_correct_and_delete_bills.sql#L78) |

## 21. Workflow 18: Daily report, patient history, end of day, backup

```text
Staff: Daily report → GET /api/reports/day → call clinic_daily_report(...)
Doctor: Patient history / End of day → GET /api/records/... → call clinic_records(...)
Excel → the server builds the file with openpyxl → the browser saves it
```

*Daily report*

![Daily report](../lld_documnet/screenshots/daily_report.png)

*Patient history*

![Patient history](../lld_documnet/screenshots/patient_history.png)

*End of day*

![End of day](../lld_documnet/screenshots/end_of_day.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Staff opens the day | load | [frontend/staff/daily_report.js:75](../frontend/staff/daily_report.js#L75) |
| 2 | Doctor finds a patient | find | [frontend/doctor/patient_history.js:59](../frontend/doctor/patient_history.js#L59) |
| 3 | Every visit and bill is drawn | open | [frontend/doctor/patient_history.js:128](../frontend/doctor/patient_history.js#L128) |
| 4 | The day is counted and checked | showDay | [frontend/doctor/end_of_day.js:27](../frontend/doctor/end_of_day.js#L27) |
| 5 | Backup saves one file of all records | backup | [frontend/doctor/end_of_day.js:114](../frontend/doctor/end_of_day.js#L114) |
| 6 | Server routes | records_file | [backend/reports/routes.py:112](../backend/reports/routes.py#L112) |
| 7 | Records become Excel sheets | workbook | [backend/reports/excel.py:155](../backend/reports/excel.py#L155) |
| 8 | Database reads them, doctor only | clinic_records | [db/migrations/027_records_and_reports.sql:65](../db/migrations/027_records_and_reports.sql#L65) |

## 22. Workflow 19: Passwords and staff accounts

```text
My account → current password checked → Supabase Auth gets the new one
Doctor → Clinic staff → Reset password, Disable, Enable (own clinic only)
Forgot (doctor) → User ID + recovery code → new password and a new code
```

*Staff accounts*

![Staff accounts](../lld_documnet/screenshots/staff_accounts.png)

*My account*

![My account](../lld_documnet/screenshots/my_password.png)

*Forgot password*

![Forgot password](../lld_documnet/screenshots/forgot_password.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | Own password is changed | change_password | [backend/accounts/routes.py:81](../backend/accounts/routes.py#L81) |
| 2 | A recovery code is made; only its hash is stored | recovery_code | [backend/accounts/routes.py:93](../backend/accounts/routes.py#L93) |
| 3 | Forgot password, same answer for every failure | forgot_password | [backend/accounts/routes.py:128](../backend/accounts/routes.py#L128) |
| 4 | Doctor saves a new staff password | saveReset | [frontend/doctor/workspace.js:79](../frontend/doctor/workspace.js#L79) |
| 5 | Doctor disables or enables | set_staff_active | [backend/staff/routes.py:215](../backend/staff/routes.py#L215) |

## 23. Workflow 20: Dose bar, fonts, second page, editing phrases

```text
Rx line typed → read() finds the medicine → the bar → write() rewrites that line
Print → layOut() → what does not fit in Rx or Advice → secondPage()
Edit phrases → PUT /api/doctor/phrases/{box} → call clinic_save_phrases(...)
```

*Dose bar*

![Dose bar](../lld_documnet/screenshots/dose_bar.png)

*Fonts*

![Fonts](../lld_documnet/screenshots/fonts.png)

*Second page*

![Second page](../lld_documnet/screenshots/second_page.png)

*Editing phrases*

![Editing phrases](../lld_documnet/screenshots/edit_phrases.png)

| Step | What happens | Function | File and line |
|---|---|---|---|
| 1 | A medicine line is understood | read | [frontend/doctor/dose_bar.js:35](../frontend/doctor/dose_bar.js#L35) |
| 2 | The choice is written into the line | write | [frontend/doctor/dose_bar.js:104](../frontend/doctor/dose_bar.js#L104) |
| 3 | The chosen fonts are applied | apply | [frontend/doctor/fonts.js:24](../frontend/doctor/fonts.js#L24) |
| 4 | Every printed box is fitted | layOut | [frontend/doctor/print.js:151](../frontend/doctor/print.js#L151) |
| 5 | Words that do not fit are cut off page 1 | cutToFit | [frontend/doctor/print.js:80](../frontend/doctor/print.js#L80) |
| 6 | Page 2 is written | secondPage | [frontend/doctor/print.js:135](../frontend/doctor/print.js#L135) |
| 7 | The phrase buttons are drawn | draw | [frontend/doctor/phrases.js:30](../frontend/doctor/phrases.js#L30) |
| 8 | A change is saved for the clinic | save | [frontend/doctor/phrases.js:43](../frontend/doctor/phrases.js#L43) |
| 9 | Server route | save_phrases | [backend/phrases/routes.py:50](../backend/phrases/routes.py#L50) |

## 24. Database

| Table | What it stores | Made in |
|---|---|---|
| saas_tenants | One row for each clinic, with address, phone and logo | 000; logo in 002, details in 003 |
| auth_users | Each person's User ID and name (no password) | 000 |
| auth_memberships | Which person belongs to which clinic, as doctor or staff | 000; one clinic rule in 001 |
| clinic_patients | Patients | [db/migrations/004_clinic_patients.sql:12](../db/migrations/004_clinic_patients.sql#L12) |
| clinic_visits | One row for each visit | [db/migrations/006_clinic_visits_and_queue.sql:12](../db/migrations/006_clinic_visits_and_queue.sql#L12) |
| clinic_queue_entries | Queue number and status of a visit | [db/migrations/006_clinic_visits_and_queue.sql:30](../db/migrations/006_clinic_visits_and_queue.sql#L30) |
| clinic_daily_counters | Last patient number used each day | [db/migrations/008_patient_aadhaar_number.sql:17](../db/migrations/008_patient_aadhaar_number.sql#L17) |
| clinic_paper_formats | Versions of the prescription paper and item positions | [db/migrations/010_prescription_paper.sql:10](../db/migrations/010_prescription_paper.sql#L10) |
| clinic_consultations | The prescription notes of a visit | [db/migrations/012_prescription_notes.sql:4](../db/migrations/012_prescription_notes.sql#L4) |
| clinic_rule_files | Versions of the diagnosis and Rx files | [db/migrations/018_rule_files.sql:5](../db/migrations/018_rule_files.sql#L5) |
| clinic_bills | Bills with their three charges | [db/migrations/024_bill_patient.sql:4](../db/migrations/024_bill_patient.sql#L4) |
| clinic_dispensings | Medicines given from a prescription, by whom and when | [db/migrations/022_dispense_medicine.sql:4](../db/migrations/022_dispense_medicine.sql#L4) |
| clinic_recovery_codes | Hash of the doctor's recovery code | [db/migrations/028_recovery_codes.sql:5](../db/migrations/028_recovery_codes.sql#L5) |
| clinic_phrases | Phrase buttons a clinic has changed | [db/migrations/029_clinic_phrases.sql:5](../db/migrations/029_clinic_phrases.sql#L5) |

```mermaid
erDiagram
  saas_tenants ||--o{ auth_memberships : has
  auth_users ||--|| auth_memberships : belongs
  saas_tenants ||--o{ clinic_patients : owns
  clinic_patients ||--o{ clinic_visits : makes
  clinic_visits ||--|| clinic_queue_entries : waits
  clinic_visits ||--o| clinic_consultations : notes
  clinic_visits ||--o{ clinic_dispensings : given
  clinic_patients ||--o{ clinic_bills : pays
  saas_tenants ||--o{ clinic_paper_formats : owns
  saas_tenants ||--o{ clinic_rule_files : owns
  saas_tenants ||--o{ clinic_daily_counters : counts
  auth_users ||--o| clinic_recovery_codes : recovers
  saas_tenants ||--o{ clinic_phrases : owns
```

### Every column

#### saas_tenants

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

#### auth_users

| Column | Type | Constraint / purpose |
| --- | --- | --- |
| id | UUID | PK and FK -> auth.users.id, ON DELETE CASCADE |
| login_id | VARCHAR(30) | Globally unique lowercase visible User ID |
| full_name | VARCHAR(150) | Required nonblank display name |
| is_active | BOOLEAN | Default true; application access check |
| created_at | TIMESTAMPTZ | Creation timestamp |

#### auth_memberships

| Column | Type | Constraint / purpose |
| --- | --- | --- |
| id | UUID | PK |
| tenant_id | UUID | FK -> saas_tenants.id |
| user_id | UUID | FK -> auth_users.id; UNIQUE after migration 001 |
| role | VARCHAR(20) | doctor or staff; server fixes staff during staff creation |
| is_active | BOOLEAN | Default true; assignment must be active |
| created_at | TIMESTAMPTZ | Creation timestamp |

#### clinic_patients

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

#### clinic_visits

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

#### clinic_queue_entries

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

#### clinic_consultations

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

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| tenant_id | UUID NOT NULL | FK saas_tenants.id |
| counter_kind | VARCHAR(20) NOT NULL | patient or bill |
| counter_date | DATE NOT NULL | Asia/Kolkata date |
| last_number | INTEGER NOT NULL | Increased inside the same transaction as the record |

#### clinic_dispensings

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

| Column | Data type | Purpose / constraint |
| --- | --- | --- |
| user_id | UUID | PK; FK auth_users.id |
| code_hash | CHAR(64) NOT NULL | Hash of the code; the code itself is not stored |
| created_at | TIMESTAMPTZ | Time the code was made |

#### clinic_phrases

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


Every clinic table has tenant_id (the clinic). This is what keeps one clinic's data away from another. Column by column details are in section 7 of the Low Level Design document.

The SQL files are run once each, in number order. A later file can replace a function from an earlier one; this guide points to the latest version. All latest versions are also together in db/current_functions.sql.

## 25. Showing it in debug mode

1. Press F5 in VS Code and choose "EyeNova backend".
2. Click left of a line number to set a red breakpoint.
3. Do the action in the browser. VS Code stops on that line.
4. F10 runs one line, F11 goes into a function, F5 continues. Shift+F11 comes out.

| Action in the browser | Put the breakpoint on | File and line |
|---|---|---|
| Doctor registration | register_doctor | [backend/registration/routes.py:132](../backend/registration/routes.py#L132) |
| Login | login | [backend/auth/routes.py:71](../backend/auth/routes.py#L71) |
| Create staff | create_staff | [backend/staff/routes.py:161](../backend/staff/routes.py#L161) |
| Save patient | create_patient | [backend/patients/routes.py:141](../backend/patients/routes.py#L141) |
| Add to queue | create_visit | [backend/visits/routes.py:118](../backend/visits/routes.py#L118) |
| Call or Complete | change_status | [backend/visits/doctor_routes.py:22](../backend/visits/doctor_routes.py#L22) |
| Save prescription | save_consultation | [backend/consultations/routes.py:50](../backend/consultations/routes.py#L50) |

The debugger stops only in Python. For JavaScript, open the browser's developer tools (F12), go to Sources, and click a line number. Database functions run inside Supabase and cannot be stepped through; explain them from the SQL file.

## 26. Every file in one line

| File | Its job |
|---|---|
| backend/main.py | Entry point for the server |
| backend/app/main.py | Creates the app, adds routes, serves pages |
| backend/core/dependencies.py | Checks the token, clinic and role |
| backend/core/supabase_client.py | Reads keys and connects to Supabase |
| backend/core/dates.py | Today's date in India |
| backend/core/requests.py | Reads a picture upload within its size limit |
| backend/login/login.py | Old start command, kept so that it still works |
| backend/registration/routes.py | Doctor and clinic sign-up |
| backend/auth/routes.py | Login and "who am I" |
| backend/staff/routes.py | Create, list, disable and reset staff |
| backend/accounts/routes.py, schemas.py | Own password, recovery code, forgot password |
| backend/billing/routes.py, schemas.py | Bills: make, correct, delete |
| backend/reports/routes.py, excel.py | Daily report, history, end of day, backup |
| backend/phrases/routes.py | The clinic's phrase buttons |
| backend/clinic/routes.py | Clinic logo |
| backend/patients/routes.py, schemas.py | Patient search, register, edit; field rules |
| backend/visits/routes.py, schemas.py | Add to queue, today's queue |
| backend/visits/doctor_routes.py | Doctor's list and queue status |
| backend/consultations/routes.py, schemas.py | Prescription notes and earlier visits |
| backend/prescription_paper/routes.py, images.py | Prescription paper upload and versions |
| backend/rule_files/routes.py, excel.py | Diagnosis and Rx Excel files |
| frontend/pages/*.html | Doctor login, doctor register, doctor dashboard, staff login, staff dashboard |
| frontend/auth/api.js | One function for every server call |
| frontend/auth/session.js | Keeps the login for this tab |
| frontend/auth/login.js, register.js | Sign in and sign up |
| frontend/auth/portal.js | Starts a dashboard and handles log out |
| frontend/auth/ui.js, menu.js | Messages, pop-ups, buttons; folding sidebar |
| frontend/auth/clinic_logo.js, hospital_name.js | Shows the clinic's logo and name |
| frontend/auth/portal.css, theme.css | Common styling |
| frontend/staff/workspace.js, dashboard.js, account.js | Staff menu, today's queue, my account |
| frontend/patients/patient_search.js, patient_form.js | Search; register and edit |
| frontend/visits/visits.js | Add to queue |
| frontend/staff/dispense.js | Dispense medicine screen |
| frontend/staff/billing.js, backend/billing/ | Bill patient and receipt |
| backend/dispensing/routes.py, rx_lines.py, schemas.py | Prescriptions for dispensing, and what was given |
| frontend/doctor/workspace.js | Doctor menu, staff accounts, logo |
| frontend/doctor/todays_opd.js | Doctor's list with Call, Complete, Cancel |
| frontend/doctor/intake.js | The prescription sheet: open, type, save |
| frontend/doctor/paper/ | The prescription paper: see README.md in that folder |
| frontend/doctor/paper/setup/ | The set-up screen: templates, upload, drag, save |
| frontend/doctor/diagnosis.js, diagnosis_rank.js, diagnosis_rules.json | Diagnosis panel, scoring, starter list |
| frontend/doctor/rule_files.js | Clinic's diagnosis and Rx files |
| frontend/doctor/history.js | Last visit panel |
| frontend/doctor/voice/ | Speak: panel, word matching and speech engine |
| frontend/vendor/vosk/, scripts/get_voice_model.py | Speech library and model |
| frontend/auth/visit_tiles.js, visit_tiles.css | Date squares for earlier visits (doctor and staff) |
| frontend/staff/visit_history.js, backend/visits/history.py | Earlier visits for staff |
| frontend/doctor/print.js | A4 print, second page |
| frontend/doctor/dose_bar.js, fonts.js, phrases.js | Dose bar, fonts, editing phrases |
| frontend/doctor/patient_history.js, end_of_day.js | Doctor's records screens |
| frontend/staff/daily_report.js, billing.js | Staff's daily report and bills |
| frontend/auth/password.js, forgot.js, records.js | Passwords; tables and file saving |
| frontend/doctor/paper/templates/ | Pictures and item positions of the three ready templates |
| frontend/doctor/*.css, frontend/staff, patients and visits *.css | Styling of each screen |
| db/migrations/000 to 029 | Database changes, run in order |
| db/current_functions.sql | The latest version of every database function, for reading only |

## 27. Read the code in this order

1. backend/app/main.py: what the server offers.
2. backend/core/dependencies.py: how a request is checked.
3. frontend/auth/api.js and portal.js: how the page talks to the server.
4. One full workflow: patient_form.js, patients/routes.py, then the SQL function.
5. The other workflows in the order of this guide.

## 28. A small exercise before the demonstration

Use a made-up patient.

1. Before registering, say which tables will change.
2. Register: expect new rows in clinic_patients, clinic_visits and clinic_queue_entries.
3. Call the patient: both statuses change.
4. Save notes: one row appears in clinic_consultations.
5. Save again: the same row changes and its version goes up.
6. Complete, then Add to queue again: a second visit and number, but no second patient.

For every button ask: who can press it, which request is sent, what is read, what is written, and which IDs connect the result.
