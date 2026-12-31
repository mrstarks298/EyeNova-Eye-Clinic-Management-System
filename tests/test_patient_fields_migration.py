"""Checks migration 007 (sex and village) in a temporary PostgreSQL, never Supabase."""

from pathlib import Path
import subprocess, tempfile, concurrent.futures

BIN = Path('/usr/lib/postgresql/16/bin')
SQL = (Path(__file__).resolve().parents[1] / 'db/migrations/004_clinic_patients.sql').read_text()
UPGRADE = (
    Path(__file__).resolve().parents[1] / 'db/migrations/005_patient_duplicate_checks.sql'
).read_text()
NEW = (
    Path(__file__).resolve().parents[1] / 'db/migrations/007_patient_sex_village.sql'
).read_text()
A = '00000000-0000-4000-8000-000000000021'
B = '00000000-0000-4000-8000-000000000022'
SA = '00000000-0000-4000-8000-000000000011'
SB = '00000000-0000-4000-8000-000000000012'
DOC = '00000000-0000-4000-8000-000000000013'
with tempfile.TemporaryDirectory(prefix='eyenova-patients-db-') as directory:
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
                '55443',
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

    def register(uid, tenant, key, name='Priya', allow=False, ok=True):
        return actor(
            uid,
            f"SELECT id FROM public.clinic_register_patient('{tenant}','00000000-0000-4000-8000-{key:012d}','{name}','Sharma','1990-01-01',NULL,'9876543210','Test Road',{str(allow).lower()});",
            ok,
        )

    try:
        subprocess.run(
            [
                str(BIN / 'pg_ctl'),
                '-D',
                str(data),
                '-l',
                str(base / 'server.log'),
                '-o',
                f"-h '' -k {base} -p 55443",
                '-w',
                'start',
            ],
            check=True,
            capture_output=True,
        )
        started = True
        execute('''CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role;
   CREATE SCHEMA auth; GRANT USAGE ON SCHEMA auth TO authenticated;
   CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$ SELECT nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
   CREATE TABLE public.saas_tenants(id uuid PRIMARY KEY,is_active boolean NOT NULL);
   CREATE TABLE public.auth_users(id uuid PRIMARY KEY,is_active boolean NOT NULL);
   CREATE TABLE public.auth_memberships(id uuid PRIMARY KEY DEFAULT gen_random_uuid(),user_id uuid,tenant_id uuid,role text,is_active boolean);
  ''')
        execute(
            f"INSERT INTO public.saas_tenants VALUES ('{A}',true),('{B}',true); INSERT INTO public.auth_users VALUES ('{SA}',true),('{SB}',true),('{DOC}',true); INSERT INTO public.auth_memberships(user_id,tenant_id,role,is_active) VALUES ('{SA}','{A}','staff',true),('{SB}','{B}','staff',true),('{DOC}','{A}','doctor',true);"
        )
        execute(SQL)
        execute(UPGRADE)
        before = register(SA, A, 1)
        execute(NEW)
        execute(NEW)
        # The patient saved before the change is kept, with the new values empty.
        assert (
            execute(
                f"SELECT coalesce(village,'-')||coalesce(gender,'-') FROM public.clinic_patients WHERE id='{before}';"
            )
            == '--'
        )

        def add(key, name, village='Amgaon', gender="'female'", allow='false', ok=True):
            return actor(
                SA,
                f"SELECT id FROM public.clinic_register_patient('{A}','00000000-0000-4000-8000-{key:012d}','{name}','Sharma','1990-01-01',NULL,'9876543210','Test Road','{village}',{gender},{allow});",
                ok,
            )

        pid = add(2, 'Asha', village=' Amgaon ')
        assert (
            execute(f"SELECT village||':'||gender FROM public.clinic_patients WHERE id='{pid}';")
            == 'Amgaon:female'
        )
        assert add(2, 'Asha') == pid
        add(3, 'Asha', ok=False)
        assert add(4, 'Asha', allow='true') != pid
        add(5, 'Blank', village='  ', ok=False)
        add(6, 'Wrong', gender="'unknown'", ok=False)
        assert add(7, 'NoSex', gender='NULL')
        actor(
            SA,
            f"UPDATE public.clinic_patients SET village='Salekasa', gender='other' WHERE id='{before}';",
        )
        assert (
            execute(f"SELECT village||':'||gender FROM public.clinic_patients WHERE id='{before}';")
            == 'Salekasa:other'
        )
        print(
            'PASS migration 007: rerun, old patients kept, sex and village saved and edited, blank and wrong values refused, duplicate check. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
