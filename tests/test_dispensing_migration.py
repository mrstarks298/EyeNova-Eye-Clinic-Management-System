"""Dispensing rules in temporary PostgreSQL, never Supabase."""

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
with tempfile.TemporaryDirectory(prefix='eyenova-dispensing-db-') as directory:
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
        for name in ('004', '005', '006', '012', '022'):
            path = next(MIGRATIONS.glob(name + '_*.sql'))
            execute(path.read_text())
            if name == '022':
                execute(path.read_text())  # safe to run twice

        def register(uid, tenant, n):
            return actor(
                uid,
                f"SELECT id FROM public.clinic_register_patient('{tenant}',"
                f"'00000000-0000-4000-8000-{n:012d}','Test{n}','Patient','1990-01-01',NULL,"
                "'9000000001',NULL,false);",
            )

        patient = register(SA, A, 1)
        other = register(SB, B, 2)
        visit = json.loads(
            actor(
                SA, f"SELECT public.clinic_create_visit('{A}','{patient}','new',gen_random_uuid());"
            )
        )['visit']['id']
        notes = json.dumps({'rx': 'Ed. Alpha - BD\nEd. Beta', 'impressions': 'private note'})
        actor(DOC, f"SELECT public.clinic_save_consultation('{A}','{visit}','{notes}',0);")

        def record(uid=SA, tenant=A, who=patient, ok=True):
            value = actor(uid, f"SELECT public.clinic_dispensing_record('{tenant}','{who}');", ok)
            return json.loads(value) if ok else value

        def give(items, uid=SA, tenant=A, ok=True):
            actor(
                uid,
                f"SELECT public.clinic_dispense('{tenant}','{visit}','{json.dumps(items)}');",
                ok,
            )

        alpha = {'medicine': 'Ed. Alpha', 'dose': 'BD', 'quantity': 2}
        beta = {'medicine': 'Ed. Beta', 'dose': '', 'quantity': 1}
        seen = record()
        assert seen['prescriptions'][0]['rx'].startswith('Ed. Alpha') and seen['dispensed'] == []
        assert 'private note' not in json.dumps(seen)  # only the Rx box reaches staff
        record(uid=DOC, ok=False)
        record(uid=SB, tenant=B, ok=False)  # another clinic cannot read this patient
        record(who=other, ok=False)
        give([alpha], uid=DOC, ok=False)
        give([alpha], uid=SB, tenant=B, ok=False)
        give([], ok=False)
        give([alpha | {'quantity': 0}], ok=False)
        give([beta, {'medicine': 'Not written', 'quantity': 1}], ok=False)  # all or nothing
        assert execute('SELECT count(*) FROM public.clinic_dispensings;') == '0'
        give([alpha])
        give([alpha], ok=False)  # the same line cannot be given twice
        give([beta])
        seen = record()
        assert len(seen['dispensed']) == 2 and seen['dispensed'][0]['by'] == 'Test Staff'
        actor(SA, 'SELECT * FROM public.clinic_dispensings;', False)  # no direct access
        execute('SET ROLE anon; SELECT * FROM public.clinic_dispensings;', False)
        print(
            'PASS PostgreSQL dispensing: staff only, own clinic, Rx only, once per line. Temporary DB only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
