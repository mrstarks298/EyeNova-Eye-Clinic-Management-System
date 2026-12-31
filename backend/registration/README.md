# Doctor registration

`routes.py` validates a new doctor/clinic request, normalizes an optional hospital logo, creates the Auth identity/clinic/profile/doctor membership and compensates its own partial writes on failure. The route is POST `/api/auth/register`; page GET `/register`. Apply migration 003 before live registration. Caller-supplied roles and existing clinic IDs are rejected.
