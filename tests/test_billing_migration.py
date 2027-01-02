"""Billing rules in temporary PostgreSQL, never Supabase."""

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
with tempfile.TemporaryDirectory(prefix='eyenova-billing-db-') as directory:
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
        execute(
            'ALTER TABLE public.saas_tenants ADD COLUMN tenant_name text, ADD COLUMN address text, ADD COLUMN phone_number text;'
        )
        execute("UPDATE public.auth_users SET full_name='Test Staff';")
        execute("UPDATE public.saas_tenants SET tenant_name='Test Clinic', address='Sample Road';")
        for name in ('004', '005', '006', '007', '008', '024', '025'):
            path = next(MIGRATIONS.glob(name + '_*.sql'))
            execute(path.read_text())
            if name in ('024', '025'):
                execute(path.read_text())  # safe to run twice

        def register(uid, tenant, n):
            return actor(
                uid,
                f"SELECT id FROM public.clinic_register_patient(p_tenant_id=>'{tenant}',"
                f"p_registration_request_id=>'00000000-0000-4000-8000-{n:012d}',p_first_name=>'Test{n}',"
                "p_surname=>'Patient',p_date_of_birth=>'1990-01-01',p_estimated_birth_year=>NULL,"
                "p_phone_number=>'9000000001',p_address=>NULL,p_village=>'Village');",
            )

        patient = register(SA, A, 1)
        other = register(SB, B, 2)

        def bill(n, amounts='500,0,250.50', uid=SA, tenant=A, who=patient, ok=True):
            value = actor(
                uid,
                f"SELECT public.clinic_create_bill('{tenant}','{who}',"
                f"'00000000-0000-4000-8000-{n:012d}',{amounts});",
                ok,
            )
            return json.loads(value) if ok else None

        first = bill(100)
        assert first['total'] == 750.5 and first['by'] == 'Test Staff'
        assert first['bill_number'].startswith('BILL-') and first['bill_number'].endswith('-0001')
        assert bill(100)['bill_number'] == first['bill_number']  # same request, one bill
        assert bill(101)['bill_number'].endswith('-0002')
        assert bill(200, uid=SB, tenant=B, who=other)['bill_number'].endswith('-0001')  # per clinic
        bill(102, uid=DOC, ok=False)
        bill(103, uid=SB, tenant=B, ok=False)  # another clinic cannot bill this patient
        bill(104, who=other, ok=False)
        bill(105, amounts='0,0,0', ok=False)
        bill(106, amounts='-1,0,5', ok=False)
        seen = json.loads(actor(SA, f"SELECT public.clinic_patient_bills('{A}','{patient}');"))
        assert len(seen['bills']) == 2 and seen['clinic']['name'] == 'Test Clinic'
        actor(DOC, f"SELECT public.clinic_patient_bills('{A}','{patient}');", False)
        actor(SA, 'SELECT * FROM public.clinic_bills;', False)  # no direct access

        def change(call, uid=SA, tenant=A, ok=True):
            value = actor(uid, f"SELECT public.{call.format(tenant=tenant)};", ok)
            return json.loads(value) if ok else None

        number = first['bill_number']
        correct = f"clinic_correct_bill('{{tenant}}','{number}',0,300,0,0)"
        change(correct, uid=DOC, ok=False)
        actor(SB, f"SELECT public.clinic_correct_bill('{A}','{number}',0,300,0,0);", False)  # not their clinic
        change(f"clinic_bill_to_change('{{tenant}}','{number}',0)", ok=False)  # internal only
        change(f"clinic_correct_bill('{{tenant}}','{number}',0,0,0,0)", ok=False)
        fixed = change(correct)
        assert fixed['total'] == 300 and fixed['version'] == 1
        assert fixed['edits'][0]['total'] == 750.5 and fixed['edits'][0]['by'] == 'Test Staff'
        change(correct, ok=False)  # the bill changed since it was shown
        change(f"clinic_delete_bill('{{tenant}}','{number}',0)", ok=False)
        gone = change(f"clinic_delete_bill('{{tenant}}','{number}',1)")
        assert gone['deleted_by'] == 'Test Staff' and gone['deleted_at']
        change(f"clinic_correct_bill('{{tenant}}','{number}',1,100,0,0)", ok=False)
        assert execute('SELECT count(*) FROM public.clinic_bills;') == '3'  # nothing is erased
        print(
            'PASS PostgreSQL billing: staff only, own clinic, numbers per clinic and day, one bill per request, corrections and deletions recorded. Temporary DB only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
