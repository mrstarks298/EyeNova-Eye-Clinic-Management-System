"""Exercise real patient isolation/transactions in temporary PostgreSQL, never Supabase."""

from pathlib import Path
import subprocess, tempfile, concurrent.futures

BIN = Path('/usr/lib/postgresql/16/bin')
SQL = (Path(__file__).resolve().parents[1] / 'db/migrations/004_clinic_patients.sql').read_text()
UPGRADE = (
    Path(__file__).resolve().parents[1] / 'db/migrations/005_patient_duplicate_checks.sql'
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
                '55441',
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
                f"-h '' -k {base} -p 55441",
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
        # An old unscoped table must fail without changing/deleting its data.
        execute(
            'CREATE TABLE public.clinic_patients(id integer); INSERT INTO public.clinic_patients VALUES(42);'
        )
        execute(SQL, False)
        assert execute('SELECT id FROM public.clinic_patients;') == '42'
        execute('DROP TABLE public.clinic_patients;')
        execute(SQL)
        execute(SQL)
        execute(UPGRADE)
        execute(UPGRADE)
        pid = register(SA, A, 1)
        assert register(SA, A, 1) == pid
        assert (
            actor(
                SA,
                f"SELECT created_by_user_id||':'||version FROM public.clinic_patients WHERE id='{pid}';",
            )
            == SA + ':1'
        )
        assert actor(SB, f"SELECT count(*) FROM public.clinic_patients WHERE id='{pid}';") == '0'
        assert actor(DOC, 'SELECT count(*) FROM public.clinic_patients;') == '0'
        register(SB, A, 3, ok=False)
        register(DOC, A, 4, ok=False)
        execute("SET ROLE anon; SELECT * FROM public.clinic_patients;", False)
        register(SA, A, 2, ok=False)
        actor(
            SA,
            f"SELECT id FROM public.clinic_register_patient('{A}','00000000-0000-4000-8000-000000000006','Priya','Sharma','1991-02-01',NULL,'9876543210','Test Road',false);",
            False,
        )
        separate = register(SA, A, 2, allow=True)
        assert separate != pid
        assert register(SB, B, 3)  # Same name/phone is valid in another clinic.
        assert register(SA, A, 5, name='Family')  # Shared phone is valid within the clinic.
        actor(
            SA,
            f"UPDATE public.clinic_patients SET address='Corrected' WHERE id='{pid}' AND version=1;",
        )
        assert (
            actor(
                SA,
                f"SELECT version||':'||updated_by_user_id FROM public.clinic_patients WHERE id='{pid}';",
            )
            == '2:' + SA
        )
        assert (
            actor(
                SA,
                f"WITH changed AS (UPDATE public.clinic_patients SET address='Stale' WHERE id='{pid}' AND version=1 RETURNING id) SELECT count(*) FROM changed;",
            )
            == '0'
        )
        assert (
            actor(
                SB,
                f"WITH changed AS (UPDATE public.clinic_patients SET address='Attack' WHERE id='{pid}' RETURNING id) SELECT count(*) FROM changed;",
            )
            == '0'
        )
        for column, value in [
            ('tenant_id', f"'{B}'"),
            ('created_by_user_id', f"'{SB}'"),
            ('patient_number', "'OVERRIDE'"),
            ('version', '99'),
        ]:
            actor(
                SA, f"UPDATE public.clinic_patients SET {column}={value} WHERE id='{pid}';", False
            )
        actor(SA, f"DELETE FROM public.clinic_patients WHERE id='{pid}';", False)
        actor(
            SA,
            f"UPDATE public.clinic_patients SET date_of_birth=NULL,estimated_birth_year=NULL WHERE id='{pid}';",
            False,
        )
        actor(
            SA,
            f"UPDATE public.clinic_patients SET date_of_birth='2999-01-01' WHERE id='{pid}';",
            False,
        )
        # Multiple concurrent request IDs for one exact candidate: one succeeds, the other is warned.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:

            def concurrent_create(key):
                try:
                    return register(SA, A, key, name='Concurrent')
                except AssertionError:
                    return 'duplicate'

            results = list(pool.map(concurrent_create, [7, 8]))
        assert results.count('duplicate') == 1, results
        assert (
            actor(SA, "SELECT count(*) FROM public.clinic_patients WHERE first_name='Concurrent';")
            == '1'
        )
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            same = list(pool.map(lambda _: register(SA, A, 9, name='Retry'), [1, 2]))
        assert same[0] == same[1]
        # Same full name and phone serialize even when birth details differ.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:

            def phone_race(key):
                try:
                    return actor(
                        SA,
                        f"SELECT id FROM public.clinic_register_patient('{A}','00000000-0000-4000-8000-{key:012d}','PhoneRace','Person','{1980 + key}-01-01',NULL,'9876543210','Test Road',false);",
                    )
                except AssertionError:
                    return 'duplicate'

            results = list(pool.map(phone_race, [20, 21]))
        assert results.count('duplicate') == 1, results
        execute(f"UPDATE public.auth_memberships SET is_active=false WHERE user_id='{SA}';")
        assert actor(SA, 'SELECT count(*) FROM public.clinic_patients;') == '0'
        register(SA, A, 10, name='Denied', ok=False)
        execute(
            f"UPDATE public.auth_memberships SET is_active=true WHERE user_id='{SA}'; INSERT INTO public.auth_memberships(user_id,tenant_id,role,is_active) VALUES ('{SA}','{B}','staff',false);"
        )
        assert actor(SA, 'SELECT count(*) FROM public.clinic_patients;') == '0'
        print(
            'PASS PostgreSQL: rerun/preflight, clinic RLS, staff-only access, inactive/ambiguous denial, duplicate warning/confirmation, shared phones, concurrent retries/candidates, audit, immutable identity and optimistic edits. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
