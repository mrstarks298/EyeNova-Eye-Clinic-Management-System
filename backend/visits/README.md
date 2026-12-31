# Staff visits and queue

`schemas.py` validates request bodies. `routes.py` exposes four small endpoints; the shared staff dependency derives clinic identity and uses the verified user token. SQL migration `006_clinic_visits_and_queue.sql` owns atomic writes and RLS. No admin secret is used for clinical data.

1. Apply migrations 004, 005, then 006 in Supabase SQL Editor. 006 is transactional and rerunnable for its own schema. An older incompatible table requires a separate reviewed migration.
2. Restart/reload FastAPI. Sign in as staff, search/register a patient, choose **Create visit**, then confirm the type.
3. Today’s queue is in the left menu. Refresh retrieves current state; there is no polling.

Follow-up requires an earlier completed visit. Registration alone does not qualify. A new consultation is always the default. Each patient has at most one non-cancelled visit per clinic/day. Date is server-derived Asia/Kolkata. A cancelled visit can be replaced using a new request UUID; its queue number stays reserved. The same retry UUID returns the original visit, even after cancellation. Never change a request payload under the same UUID.

Queue: waiting → called/cancelled; called → waiting/completed/cancelled. Final states cannot reopen. Expected version prevents stale updates. Visit/queue status and audit fields update together. Staff only; doctor consultation UI, previous-visit linking, multiple same-day consultations, appointments, and billing remain future work.

Files under frontend/visits contain native-form interactions and styles. HTML stays in staff_login.html. Route contracts and 4-layer mappings are in the living LLD. Do not run integration tests against real patient records.
