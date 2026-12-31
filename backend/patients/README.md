# Patient registration

- `schemas.py`: checks the patient details. Surname and a 10-digit mobile number are required.
- `routes.py`: staff-only search, view, registration and edit, always limited to the staff member's clinic.

There is no search while registering. Use Search patients to find an existing person. On Save, the database function checks for duplicates (same full name with the same birth details or phone). Staff can confirm a separate person. Saving the same form twice creates one patient.

Apply SQL migrations 004, 005, 007 and 008 in order (007 adds sex and village; 008 adds Aadhaar and the date-based patient number; 020 removes the unused Aadhaar hash). Only the last 4 Aadhaar digits are entered and saved; the `aadhaar_hash` column from 008 is not used. SQL 009 adds each newly registered patient to today's queue. Screen code is in `frontend/pages/staff_login.html` and `frontend/patients/`.
