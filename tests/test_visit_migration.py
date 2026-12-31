"""Exercise real patient isolation/transactions in temporary PostgreSQL, never Supabase."""

from pathlib import Path
import subprocess, tempfile, concurrent.futures

BIN = Path('/usr/lib/postgresql/16/bin')
SQL = (Path(__file__).resolve().parents[1] / 'db/migrations/004_clinic_patients.sql').read_text()
VISITS = (
    Path(__file__).resolve().parents[1] / 'db/migrations/006_clinic_visits_and_queue.sql'
).read_text()
UPGRADE = (
    Path(__file__).resolve().parents[1] / 'db/migrations/005_patient_duplicate_checks.sql'
).read_text()
A = '00000000-0000-4000-8000-000000000021'
B = '00000000-0000-4000-8000-000000000022'
SA = '00000000-0000-4000-8000-000000000011'
SB = '00000000-0000-4000-8000-000000000012'
DOC = '00000000-0000-4000-8000-000000000013'
with tempfile.TemporaryDirectory(prefix='eyenova-visits-db-') as directory:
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
        execute(SQL)
        execute(UPGRADE)
        execute(
            'CREATE TABLE public.clinic_visits(id integer); INSERT INTO public.clinic_visits VALUES(42);'
        )
        execute(VISITS, False)
        assert execute('SELECT id FROM public.clinic_visits;') == '42'
        execute('DROP TABLE public.clinic_visits;')
        execute(VISITS)
        execute(VISITS)
        import json

        def key(n):
            return f'00000000-0000-4000-8000-{n:012d}'

        def visit(pid, n, kind='new', uid=SA, tenant=A, ok=True):
            value = actor(
                uid,
                f"SELECT public.clinic_create_visit('{tenant}','{pid}','{kind}','{key(n)}');",
                ok,
            )
            return json.loads(value) if ok else None

        def status(q, value, version, uid=SA, tenant=A, ok=True):
            value = actor(
                uid,
                f"SELECT public.clinic_set_queue_status('{tenant}','{q}','{value}',{version});",
                ok,
            )
            return json.loads(value) if ok else None

        pid = register(SA, A, 1)
        foreign = register(SB, B, 2)
        visit(pid, 1, 'follow_up', ok=False)  # before SQL 017 an earlier visit is needed
        assert actor(SA, 'SELECT count(*) FROM public.clinic_visits;') == '0'
        v = visit(pid, 1)
        assert v['created'] and v['queue_entry']['queue_number'] == 1
        assert visit(pid, 1)['visit']['id'] == v['visit']['id']
        assert not visit(pid, 2)['created']
        visit(foreign, 3, ok=False)
        visit(pid, 3, uid=SB, ok=False)
        visit(pid, 3, uid=DOC, ok=False)
        assert actor(SB, 'SELECT count(*) FROM public.clinic_visits;') == '0'
        assert actor(DOC, 'SELECT count(*) FROM public.clinic_queue_entries;') == '0'
        execute('SET ROLE anon; SELECT * FROM public.clinic_visits;', False)
        actor(
            SA,
            f"UPDATE public.clinic_visits SET status='completed' WHERE id='{v['visit']['id']}';",
            False,
        )
        actor(SA, f"SELECT public.clinic_visit_result('{v['visit']['id']}',false);", False)
        # Foreign-clinic patient references are rejected even for a privileged SQL writer.
        execute(
            f"INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,creation_request_id,created_by_user_id,updated_by_user_id) VALUES ('{A}','{foreign}',CURRENT_DATE,'new',gen_random_uuid(),'{SA}','{SA}');",
            False,
        )
        q = v['queue_entry']['id']
        status(q, 'completed', 1, ok=False)
        called = status(q, 'called', 1)
        assert (
            called['visit']['status'] == 'in_consultation' and called['queue_entry']['version'] == 2
        )
        status(q, 'cancelled', 1, ok=False)
        status(q, 'waiting', 2, uid=SB, tenant=B, ok=False)
        back = status(q, 'waiting', 2)
        assert back['visit']['status'] == 'registered'
        status(q, 'called', 3)
        done = status(q, 'completed', 4)
        assert done['visit']['status'] == 'completed'
        status(q, 'waiting', 5, ok=False)
        assert status(q, 'completed', 5)['queue_entry']['version'] == 5
        assert not visit(pid, 10)['created']  # Completed visits still occupy this patient/day.
        # Earlier completed visits make a follow-up eligible; privileged fixture only.
        execute(
            f"UPDATE public.clinic_visits SET visit_date=timezone('Asia/Kolkata',now())::date-1 WHERE id='{v['visit']['id']}';",
            False,
        )  # queue date FK protects consistency
        execute('SET CONSTRAINTS ALL DEFERRED;')
        hist = register(SA, A, 11, name='History')
        execute(
            f"INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,status,creation_request_id,created_by_user_id,updated_by_user_id) VALUES ('{A}','{hist}',timezone('Asia/Kolkata',now())::date-1,'new','completed',gen_random_uuid(),'{SA}','{SA}');"
        )
        assert visit(hist, 12, 'follow_up')['visit']['visit_type'] == 'follow_up'
        # SQL 017: a registered patient without an earlier visit can be added as follow-up.
        anyone = register(SA, A, 17, name='Anyone')
        visit(anyone, 17, 'follow_up', ok=False)
        any_patient = (
            Path(__file__).resolve().parents[1] / 'db/migrations/017_follow_up_any_patient.sql'
        ).read_text()
        execute(any_patient)
        execute(any_patient)
        assert visit(anyone, 17, 'follow_up')['visit']['visit_type'] == 'follow_up'
        # Cancellation permits a replacement, with a fresh token and key; old retries stay old.
        cancelpid = register(SA, A, 13, name='Cancel')
        cv = visit(cancelpid, 13)
        status(cv['queue_entry']['id'], 'cancelled', 1)
        replacement = visit(cancelpid, 14)
        assert replacement['queue_entry']['queue_number'] > cv['queue_entry']['queue_number']
        assert visit(cancelpid, 13)['queue_entry']['status'] == 'cancelled'
        visit(hist, 14, ok=False)  # same retry key, changed payload
        # Parallel clicks for one patient create one visit; other patients get distinct tokens.
        racepid = register(SA, A, 15, name='Race')
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(lambda n: visit(racepid, n), [20, 21, 22, 23]))
        assert len({x['visit']['id'] for x in rows}) == 1 and sum(x['created'] for x in rows) == 1
        pids = [register(SA, A, 30 + i, name='Person' + str(i)) for i in range(4)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            rows = list(pool.map(lambda pair: visit(pair[1], 40 + pair[0]), enumerate(pids)))
        assert len({x['queue_entry']['queue_number'] for x in rows}) == 4
        # Force queue failure: the visit must roll back, too.
        broken = register(SA, A, 60, name='Rollback')
        execute(
            "CREATE FUNCTION public.reject_queue_test() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'test failure'; END $$; CREATE TRIGGER reject_queue_test BEFORE INSERT ON public.clinic_queue_entries FOR EACH ROW EXECUTE FUNCTION public.reject_queue_test();"
        )
        visit(broken, 60, ok=False)
        assert (
            actor(SA, f"SELECT count(*) FROM public.clinic_visits WHERE patient_id='{broken}';")
            == '0'
        )
        execute(
            'DROP TRIGGER reject_queue_test ON public.clinic_queue_entries; DROP FUNCTION public.reject_queue_test();'
        )
        # SQL 021: after a completed visit the same patient can be added again the same day.
        again = (
            Path(__file__).resolve().parents[1] / 'db/migrations/021_more_than_one_visit_a_day.sql'
        )
        twice = register(SA, A, 80, name='Twice')
        first = visit(twice, 80)
        for n, value in enumerate(('called', 'completed'), start=1):
            status(first['queue_entry']['id'], value, n)
        assert not visit(twice, 81)['created']  # before 021: one visit a day
        # Only the index and the visit function are applied here: notes are tested elsewhere.
        text = again.read_text()
        part = text[: text.index('-- As in 019;')] + 'COMMIT;'
        execute(part)
        execute(part)
        second = visit(twice, 82)
        assert second['created']
        assert second['queue_entry']['queue_number'] > first['queue_entry']['queue_number']
        assert not visit(twice, 83)['created']  # still only one open visit at a time
        # Clinic numbers restart independently; disabling membership immediately removes access.
        assert visit(foreign, 70, uid=SB, tenant=B)['queue_entry']['queue_number'] == 1
        execute(f"UPDATE public.auth_memberships SET is_active=false WHERE user_id='{SA}';")
        assert actor(SA, 'SELECT count(*) FROM public.clinic_visits;') == '0'
        visit(pid, 71, ok=False)
        print(
            'PASS PostgreSQL visits: migration rerun/preflight, RLS, clinic FKs, follow-up eligibility, atomic rollback, concurrent creation, unique queue numbers, retry payloads, cancellation/replacement, status/version checks and inactive access. Temporary DB only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
