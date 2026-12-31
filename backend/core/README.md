# Shared infrastructure

- `dependencies.py`: validates bearer identity, active profile, exactly one assigned clinic and role permissions.
- `supabase_client.py`: reads the existing `backend/login/.env`, validates required settings and creates fresh Supabase clients.

Keep credentials private. The folder move does not require changing the `.env` file.
