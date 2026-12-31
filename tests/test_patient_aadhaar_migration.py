"""Checks migration 008 (Aadhaar and patient number) in a temporary PostgreSQL, never Supabase."""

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
LAST = (
    Path(__file__).resolve().parents[1] / 'db/migrations/008_patient_aadhaar_number.sql'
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
                '55444',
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
                f"-h '' -k {base} -p 55444",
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
        execute(NEW)
        execute(LAST)
        execute(LAST)
        today = execute("SELECT to_char(now() AT TIME ZONE 'Asia/Kolkata','DDMMYYYY');")

        def add(uid, tenant, key, name, aadhaar=None, allow='false', ok=True):
            extra = f",'9012','{aadhaar}'" if aadhaar else ''
            return actor(
                uid,
                f"SELECT patient_number FROM public.clinic_register_patient('{tenant}','00000000-0000-4000-8000-{key:012d}','{name}','Sharma','1990-01-01',NULL,'9876543210','Road','Amgaon',NULL,{allow}{extra});",
                ok,
            )

        assert add(SA, A, 1, 'Asha', 'hash-one') == today + '01'
        assert add(SA, A, 1, 'Asha', 'hash-one') == today + '01'
        add(SA, A, 2, 'Other', 'hash-one', allow='true', ok=False)
        assert add(SA, A, 3, 'Bina') == today + '02'
        assert add(SB, B, 4, 'Asha', 'hash-one') == today + '01'
        execute(f"UPDATE public.clinic_daily_counters SET last_number=99 WHERE tenant_id='{A}';")
        assert add(SA, A, 5, 'Hundred') == today + '100'
        actor(SA, 'SELECT * FROM public.clinic_daily_counters;', False)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            numbers = list(pool.map(lambda key: add(SA, A, key, f'Person{key}'), range(10, 18)))
        assert len(set(numbers)) == 8
        print(
            'PASS migration 008: daily numbers per clinic, retries, concurrent numbering, one Aadhaar per clinic, counters closed to staff. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
