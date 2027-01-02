"""Records and reports, in temporary PostgreSQL, never Supabase."""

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
with tempfile.TemporaryDirectory(prefix='eyenova-records-db-') as directory:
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
        execute('ALTER TABLE public.auth_users ADD COLUMN full_name text;')
        execute("UPDATE public.auth_users SET full_name='Test Staff';")
        execute('ALTER TABLE public.saas_tenants ADD COLUMN tenant_name text;')
        for name in ('004', '005', '006', '007', '008', '012', '015', '021', '022', '024', '025', '026', '027', '028', '029'):
            path = next(MIGRATIONS.glob(name + '_*.sql'))
            execute(path.read_text())
            if name in ('027', '028', '029'):
                execute(path.read_text())  # safe to run twice

        def register(uid, tenant, n, first):
            return actor(
                uid,
                f"SELECT id FROM public.clinic_register_patient(p_tenant_id=>'{tenant}',"
                f"p_registration_request_id=>'00000000-0000-4000-8000-{n:012d}',p_first_name=>'{first}',"
                "p_surname=>'Patient',p_date_of_birth=>'1990-01-01',p_estimated_birth_year=>NULL,"
                "p_phone_number=>'9000000001',p_address=>NULL,p_village=>'Gondia');",
            )

        def read(uid, call, ok=True):
            value = actor(uid, f'SELECT public.{call};', ok)
            return json.loads(value) if ok else None

        patient = register(SA, A, 1, 'Asha')
        register(SA, A, 2, 'Ravi')
        register(SB, B, 3, 'Other')
        visit = json.loads(
            actor(SA, f"SELECT public.clinic_create_visit('{A}','{patient}','new',gen_random_uuid());")
        )['visit']['id']
        notes = json.dumps({'rx': 'Ed. Alpha - BD', 'impressions': 'private note'})
        actor(DOC, f"SELECT public.clinic_save_consultation('{A}','{visit}','{notes}',0);")
        item = json.dumps([{'medicine': 'Ed. Alpha', 'dose': 'BD', 'quantity': 2}])
        actor(SA, f"SELECT public.clinic_dispense('{A}','{visit}','{item}');")
        actor(SA, f"SELECT public.clinic_create_bill('{A}','{patient}',gen_random_uuid(),100,0,50);")

        day = execute("SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date;")
        report = read(SA, f"clinic_daily_report('{A}','{day}')")
        assert report['bills'][0]['total'] == 150 and report['dispensed'][0]['quantity'] == 2
        assert 'private note' not in json.dumps(report)  # staff never get the doctor's notes
        assert read(SB, f"clinic_daily_report('{B}','{day}')") == {'dispensed': [], 'bills': []}
        read(DOC, f"clinic_daily_report('{A}','{day}')", False)

        records = read(DOC, f"clinic_records('{A}')")
        assert len(records['patients']) == 2 and len(records['visits']) == 1
        assert records['visits'][0]['notes']['impressions'] == 'private note'
        assert records['visits'][0]['doctor'] == 'Test Staff'
        one = read(DOC, f"clinic_records('{A}',NULL,NULL,'{patient}')")
        assert len(one['patients']) == 1 and one['bills'][0]['name'] == 'Asha Patient'
        past = read(DOC, f"clinic_records('{A}','2000-01-01','2000-01-01')")
        assert past == {'patients': [], 'visits': [], 'dispensed': [], 'bills': []}
        read(SA, f"clinic_records('{A}')", False)  # staff cannot read the doctor's records
        read(DOC, f"clinic_records('{B}')", False)  # nor can a doctor read another clinic

        assert [p['name'] for p in read(DOC, f"clinic_doctor_find_patients('{A}','ash')")] == ['Asha Patient']
        assert len(read(DOC, f"clinic_doctor_find_patients('{A}','gondia')")) == 2
        assert read(DOC, f"clinic_doctor_find_patients('{A}','%%')") == []
        read(SA, f"clinic_doctor_find_patients('{A}','ash')", False)
        for helper in ('clinic_dispensed_rows', 'clinic_bill_rows'):
            read(SA, f"{helper}('{A}',NULL,NULL,NULL)", False)
        # Phrases: doctor only, own clinic, and back to the starter list.
        save = f"clinic_save_phrases('{A}','rx','{json.dumps(['Ed. Alpha'])}')"
        actor(SA, f'SELECT public.{save};', False)
        actor(DOC, f'SELECT public.{save};')
        assert read(DOC, f"clinic_get_phrases('{A}')") == {'rx': ['Ed. Alpha']}
        actor(DOC, f"SELECT public.clinic_save_phrases('{A}','rx');")
        assert read(DOC, f"clinic_get_phrases('{A}')") == {}
        read(DOC, f"clinic_get_phrases('{B}')", False)
        actor(DOC, 'SELECT * FROM public.clinic_phrases;', False)
        # Recovery codes: only the server reads them.
        actor(DOC, 'SELECT * FROM public.clinic_recovery_codes;', False)
        execute('SET ROLE anon; SELECT * FROM public.clinic_recovery_codes;', False)
        print('PASS PostgreSQL records: doctor reads all of own clinic, staff only the day report. Temporary DB only.')
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
