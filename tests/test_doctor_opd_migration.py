"""Checks migration 011 (doctor reads today\x27s OPD) in a temporary PostgreSQL, never Supabase."""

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
MORE = {
    name: (Path(__file__).resolve().parents[1] / 'db/migrations' / name).read_text()
    for name in (
        '006_clinic_visits_and_queue.sql',
        '009_new_patient_joins_queue.sql',
        '011_doctor_todays_opd.sql',
        '012_prescription_notes.sql',
        '015_doctor_queue_actions.sql',
    )
}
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
                '55447',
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
                f"-h '' -k {base} -p 55447",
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
        execute(MORE['006_clinic_visits_and_queue.sql'])
        execute(NEW)
        execute(LAST)
        execute(MORE['009_new_patient_joins_queue.sql'])
        execute(MORE['009_new_patient_joins_queue.sql'])

        execute(MORE['011_doctor_todays_opd.sql'])
        execute(MORE['011_doctor_todays_opd.sql'])
        actor(
            SA,
            f"SELECT id FROM public.clinic_register_patient('{A}','00000000-0000-4000-8000-000000000001','Asha','Sharma','1990-01-01',NULL,'9876543210','Road','Amgaon');",
        )
        opd = f"SELECT queue_number||':'||patient_name||':'||visit_type||':'||status FROM public.clinic_todays_opd('{A}');"
        assert actor(DOC, opd) == '1:Asha Sharma:new:waiting'
        actor(SA, opd, False)
        actor(SB, opd, False)
        actor(DOC, f"SELECT * FROM public.clinic_todays_opd('{B}');", False)
        assert actor(DOC, 'SELECT count(*) FROM public.clinic_patients;') == '0'
        # 015: only the doctor changes the status.
        execute(MORE['012_prescription_notes.sql'])
        execute(MORE['015_doctor_queue_actions.sql'])
        execute(MORE['015_doctor_queue_actions.sql'])
        entry = actor(
            DOC, f"SELECT queue_id||' '||queue_version FROM public.clinic_todays_opd('{A}');"
        )
        queue_id, version = entry.split()
        change = "SELECT public.clinic_set_queue_status('{}','{}','{}',{});"
        actor(SA, change.format(A, queue_id, 'called', version), False)
        actor(DOC, change.format(A, queue_id, 'called', version))
        actor(DOC, change.format(A, queue_id, 'completed', int(version) + 1))
        assert actor(DOC, opd) == '1:Asha Sharma:new:completed'
        # 023: the list of any day; without a day it is still today's.
        day_wise = (
            Path(__file__).resolve().parents[1] / 'db/migrations/023_day_wise_list.sql'
        ).read_text()
        execute(day_wise)
        execute(day_wise)
        assert actor(DOC, opd) == '1:Asha Sharma:new:completed'
        today = "(now() AT TIME ZONE 'Asia/Kolkata')::date"
        on = "SELECT count(*) FROM public.clinic_todays_opd('{}',{});"
        assert actor(DOC, on.format(A, today)) == '1'
        assert actor(DOC, on.format(A, today + ' - 1')) == '0'
        actor(SA, on.format(A, today), False)
        execute("UPDATE public.clinic_queue_entries SET status='cancelled';")
        assert actor(DOC, opd) == ''
        print(
            'PASS migration 011: doctor of the clinic reads today only; staff and other clinics refused; no table access. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
