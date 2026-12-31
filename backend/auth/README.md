# Authentication

`routes.py` handles POST `/api/auth/login` and GET `/api/auth/me` for doctors and staff. Shared verification/permissions come from `backend/core/dependencies.py`; database clients come from `backend/core/supabase_client.py`. Password checks are delegated to Supabase Auth.
