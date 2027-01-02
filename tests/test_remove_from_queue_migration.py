"""Removing from today's queue, in temporary PostgreSQL, never Supabase."""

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
with tempfile.TemporaryDirectory(prefix='eyenova-queue-db-') as directory:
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
        for name in ('004', '005', '006', '007', '008', '012', '015', '021', '022', '024', '025', '026'):
            path = next(MIGRATIONS.glob(name + '_*.sql'))
            execute(path.read_text())
            if name == '026':
                execute(path.read_text())  # safe to run twice

        def register(uid, tenant, n):
            return actor(
                uid,
                f"SELECT id FROM public.clinic_register_patient(p_tenant_id=>'{tenant}',"
                f"p_registration_request_id=>'00000000-0000-4000-8000-{n:012d}',p_first_name=>'Test{n}',"
                "p_surname=>'Patient',p_date_of_birth=>'1990-01-01',p_estimated_birth_year=>NULL,"
                "p_phone_number=>'9000000001',p_address=>NULL,p_village=>'Village');",
            )

        def add(patient):
            return json.loads(
                actor(
                    SA,
                    f"SELECT public.clinic_create_visit('{A}','{patient}','new',gen_random_uuid());",
                )
            )

        def remove(entry, uid=SA, tenant=A, version=None, ok=True):
            version = entry['queue_entry']['version'] if version is None else version
            value = actor(
                uid,
                f"SELECT public.clinic_remove_from_queue('{tenant}',"
                f"'{entry['queue_entry']['id']}',{version});",
                ok,
            )
            return json.loads(value) if ok else None

        patient = register(SA, A, 1)
        register(SB, B, 2)

        # Added by mistake: removed, and the patient can be added again with a new number.
        first = add(patient)
        remove(first, uid=DOC, ok=False)
        remove(first, uid=SB, tenant=B, ok=False)  # another clinic's queue
        remove(first, version=9, ok=False)
        done = remove(first)
        assert done['visit']['status'] == done['queue_entry']['status'] == 'cancelled'
        assert remove(first)['queue_entry']['status'] == 'cancelled'  # same request twice
        again = add(patient)
        assert again['queue_entry']['queue_number'] == 2

        # A saved workup keeps the patient in the queue.
        visit = again['visit']['id']
        actor(DOC, f"SELECT public.clinic_save_consultation('{A}','{visit}','{{\"rx\":\"Ed. Alpha\"}}',0);")
        remove(again, ok=False)

        def fresh(n):
            return add(register(SA, A, n))

        billed = fresh(3)
        actor(
            SA,
            f"SELECT public.clinic_create_bill('{A}','{billed['visit']['patient_id']}',"
            "gen_random_uuid(),100,0,0);",
        )
        remove(billed, ok=False)

        # A bill of an earlier visit does not block a later one.
        execute(
            f"UPDATE public.clinic_bills SET created_at = created_at - interval '1 day';"
        )
        remove(billed)

        called = fresh(4)
        status = json.loads(
            actor(
                DOC,
                f"SELECT public.clinic_set_queue_status('{A}','{called['queue_entry']['id']}','called',1);",
            )
        )
        remove(status, ok=False)
        assert (
            execute("SELECT count(*) FROM public.clinic_queue_entries WHERE status='cancelled';")
            == '2'
        )
        print(
            'PASS PostgreSQL remove from queue: staff only, own clinic, waiting only, refused after '
            'workup or bill. Temporary DB only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
