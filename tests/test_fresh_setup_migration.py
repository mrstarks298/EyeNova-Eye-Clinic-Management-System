"""A new database built from db/migrations alone, in temporary PostgreSQL, never Supabase."""

import json
from pathlib import Path
import subprocess, tempfile

MIGRATIONS = Path(__file__).resolve().parents[1] / 'db/migrations'
BIN = Path('/usr/lib/postgresql/16/bin')
A = '00000000-0000-4000-8000-000000000021'
B = '00000000-0000-4000-8000-000000000022'
SA = '00000000-0000-4000-8000-000000000011'
SB = '00000000-0000-4000-8000-000000000012'
DOC = '00000000-0000-4000-8000-000000000013'
with tempfile.TemporaryDirectory(prefix='eyenova-fresh-db-') as directory:
    base = Path(directory)
    data = base / 'data'
    subprocess.run(
        [str(BIN / 'initdb'), '-D', str(data), '-A', 'trust', '--no-locale', '-U', 'testowner'],
        check=True,
        capture_output=True,
    )
    started = False

    def execute(sql, ok=True):
        r = subprocess.run(
            [
                str(BIN / 'psql'),
                '-h',
                str(base),
                '-p',
                '55442',
                '-U',
                'testowner',
                '-d',
                'postgres',
                '-v',
                'ON_ERROR_STOP=1',
                '-Atq',
            ],
            input=sql,
            text=True,
            capture_output=True,
        )
        if ok:
            assert r.returncode == 0, r.stderr
        else:
            assert r.returncode != 0, 'Expected rejection: ' + sql[:100]
        return r.stdout.strip()

    def actor(uid, sql, ok=True):
        return execute(f"SET ROLE authenticated; SET request.jwt.claim.sub='{uid}'; " + sql, ok)

    try:
        subprocess.run(
            [
                str(BIN / 'pg_ctl'),
                '-D',
                str(data),
                '-l',
                str(base / 'server.log'),
                '-o',
                f"-h '' -k {base} -p 55442",
                '-w',
                'start',
            ],
            check=True,
            capture_output=True,
        )
        started = True
        # Only what Supabase itself provides: its roles and the Auth schema.
        execute("""CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role BYPASSRLS;
          CREATE SCHEMA auth; GRANT USAGE ON SCHEMA auth TO authenticated;
          CREATE TABLE auth.users(id uuid PRIMARY KEY);
          CREATE SCHEMA storage; CREATE TABLE storage.buckets(id text PRIMARY KEY, name text, public boolean);
          GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
          CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE
            AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;""")
        files = sorted(MIGRATIONS.glob('0*.sql'))
        assert files[0].name == '000_base_tables.sql'
        for path in files:
            execute(path.read_text())
        execute(files[0].read_text())  # safe on a database that has the tables

        # The app's own first steps work on it: a clinic, its doctor and a patient list.
        execute(f"INSERT INTO auth.users VALUES ('{DOC}'), ('{SA}');")
        execute(f"""SET ROLE service_role;
          INSERT INTO public.saas_tenants(id, tenant_name, tenant_slug) VALUES ('{A}', 'Clinic', 'clinic_a');
          INSERT INTO public.auth_users(id, login_id, full_name) VALUES ('{DOC}', 'doctor01', 'Doctor'), ('{SA}', 'staff01', 'Staff');
          INSERT INTO public.auth_memberships(tenant_id, user_id, role) VALUES ('{A}', '{DOC}', 'doctor'), ('{A}', '{SA}', 'staff');""")
        assert actor(DOC, 'SELECT login_id FROM public.auth_users;') == 'doctor01'  # own row only
        actor(DOC, 'SELECT * FROM public.auth_memberships;', False)
        actor(SA, f"SELECT public.clinic_register_patient(p_tenant_id=>'{A}',"
              "p_registration_request_id=>gen_random_uuid(),p_first_name=>'Test',p_surname=>'Patient',"
              "p_date_of_birth=>'1990-01-01',p_estimated_birth_year=>NULL,p_phone_number=>'9000000001',"
              "p_address=>NULL,p_village=>'Village');")
        assert len(json.loads(actor(DOC, f"SELECT public.clinic_records('{A}');"))['patients']) == 1
        print(f'PASS fresh database: {len(files)} migration files from nothing. Temporary DB only.')
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
