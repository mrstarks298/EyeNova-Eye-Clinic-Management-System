# EyeNova progress

Last updated: 2 January 2027. Target design and features: `resources/eyenova_prescription_printonlynotes (2).html` (the "source file").

## 1. Built

| Feature | Note |
| --- | --- |
| Doctor and clinic registration; doctor and staff login | |
| Doctor creates and views staff | |
| Patient registration, search, edit | Sex, village, mobile, surname, Aadhaar last 4, date-based patient number |
| Today's queue | New patients are added automatically; follow-up through Add to queue. Staff see the list; the doctor calls, completes and cancels (run SQL 015) |
| Today's OPD (doctor): total, new, follow-up | Run SQL 011. Counts and patient list shown on the doctor dashboard; patient cards on phones |
| Patient Intake, part 1: open a patient, phrase buttons, sheet, save | Run SQL 012 |
| Diagnosis suggestions in Patient Intake (starter list of the source file) | No SQL needed |
| Intake sheet drawn on the uploaded Rx paper, as in the source file | No SQL needed |
| Built-in sample paper with spaces already set, until the clinic uploads its own; file drag and drop | No SQL needed |
| Notes template of the source file on screen, print and paper preview; one-click complete sample layout | No SQL needed |
| Three A4 templates; every item can be moved, resized, removed and added back | Positions saved with the paper (SQL 013) |
| Final diagnosis: Rx and Advice lines of the chosen diagnoses | Starter list has lines for few diagnoses |
| Diagnosis and Rx Excel files: upload, download, versions, add or change one entry | Run SQL 018 |
| Follow-up for any registered patient | Run SQL 017 |
| Staff home is Today's queue: counts as filters, updates every 30 seconds | No SQL needed |
| Earlier visits of a returning patient, copy into today's empty boxes | Run SQL 019 |
| A patient can come again the same day after a completed visit | Run SQL 021 |
| Print / Save PDF on A4, inside the paper's empty area | Second page for long Rx and Advice; saves before printing |
| Drag a label onto the printed line or cell of the paper; it fits by itself (details, notes, eye readings) | Run SQL 013 |
| Prescription paper upload (doctor) | Empty area found; versions saved |
| Separate login and dashboard pages; refresh stays signed in for that tab | |
| Dashboard and top bar in the source file's design | Sidebar for navigation; dashboards show today's counts and list |
| Dispense medicine: tick, quantity, history; opened from a searched patient or a completed row of the queue | Run SQL 022 |
| Doctor's list refreshes every 30 seconds | No SQL needed |
| Earlier visits as date squares for doctor (Last visit) and staff (View / edit) | Staff view needs SQL 022 |
| Day-wise patient list and count for staff and doctor (date box; earlier days are view only) | Doctor needs SQL 023 |
| Bill patient: three charges, numbered receipt, earlier bills | Run SQL 024 |
| Speak: six boxes by voice, inside the browser, tap to confirm (most medicine names cannot be heard) | Run scripts/get_voice_model.py once |
| Clinic logo | Kept; asked at registration, shown on login pages (remembered on that computer) |
| Remove a waiting patient from today's queue | Run SQL 026 |
| One search box: name, village, mobile, Patient ID | No SQL needed |
| Correct or delete a bill, with a record | Run SQL 025 |
| Daily report (staff); patient history, end of day, backup (doctor) | Run SQL 027 |
| Change password, recovery code, reset and disable staff | Run SQL 028 |
| Dose bar, fonts, editable phrases | Run SQL 029 for phrases |
| Suggestions while typing in the prescription | No SQL needed |

## 2. To build

1. Finish the common design (section 3)
2. Name suggestions at registration; handwriting on the prescription
3. Phone layout; optical shop
4. Later: eye photos, remote doctor, email recovery code

## 3. UI: where we differ from the source file

| No. | What is wrong or missing | What the source file has |
| --- | --- | --- |
| 1 | Login pages use our own two-part layout | One centred card with the eye logo |
| 2 | Registration is a long two-column form | Tabs "New patient" and "Follow-up patient"; short wide form; button "Create Patient ID" |
| 3 | Search patients has its own layout | Search by name, surname, village and mobile together |
| 4 | Today's queue has its own columns and buttons | No., Patient ID, Patient, Type, Added, By |
| 5 | Staff account, create staff and clinic settings screens keep old spacing and fields | Same card and field style as the rest |
| 6 | Paper upload screen is one column | Preview on the left; numbers and saved formats on the right |
| 7 | Top bar shows only the hospital name | Eye logo, app name and version |

Kept on purpose: each clinic's own hospital name, doctor name and paper instead of the fixed "Eye Nova Hospital".

Kept different on purpose: a left sidebar (the source file has none); doctor and staff dashboards are separate; the source file shows both on one screen. Shared by both roles: today's queue (doctor view only). Patient search and history: to be decided.

## 4. Improvements needed (code and behaviour)

- Paper upload does not cut the sheet out of a photo taken on a table.
- A file with the wrong extension (for example WebP named .png) is refused only when saving.
- Version control: git was started on 31 December 2026. `.backups` is no longer needed for new changes.
