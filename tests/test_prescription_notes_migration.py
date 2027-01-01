"""Checks migration 011 (doctor reads today\x27s OPD) in a temporary PostgreSQL, never Supabase."""

import concurrent.futures
import json
import subprocess
import tempfile
from pathlib import Path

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
        '014_near_vision_pd_lens.sql',
        '019_previous_visits.sql',
        '010_prescription_paper.sql',
        '013_paper_field_positions.sql',
        '016_paper_layout.sql',
        '020_remove_unused_columns.sql',
        '017_follow_up_any_patient.sql',
        '021_more_than_one_visit_a_day.sql',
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
                '55448',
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
                f"-h '' -k {base} -p 55448",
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
        execute(MORE['012_prescription_notes.sql'])
        execute(MORE['012_prescription_notes.sql'])
        actor(
            SA,
            f"SELECT id FROM public.clinic_register_patient('{A}','00000000-0000-4000-8000-000000000001','Asha','Sharma','1990-01-01',NULL,'9876543210','Road','Amgaon');",
        )
        visit = actor(DOC, f"SELECT visit_id FROM public.clinic_todays_opd('{A}');")
        open_it = f"SELECT public.clinic_open_consultation('{A}','{visit}');"
        opened = json.loads(actor(DOC, open_it))
        assert opened["patient"]["name"] == "Asha Sharma" and opened["notes"] is None

        def save(uid, version, rx, ok=True, tenant=A):
            notes = json.dumps({'rx': rx})
            return actor(
                uid,
                f"SELECT public.clinic_save_consultation('{tenant}','{visit}','{notes}',{version});",
                ok,
            )

        assert save(DOC, 0, 'First') == '1'
        assert save(DOC, 1, 'Second') == '2'
        save(DOC, 1, 'Stale', ok=False)
        save(SA, 2, 'Staff', ok=False)
        save(SB, 2, 'Other', ok=False)
        save(DOC, 2, 'Other clinic', ok=False, tenant=B)
        actor(SA, open_it, False)
        notes = json.loads(actor(DOC, open_it))['notes']
        assert (notes['rx'], notes['advice'], notes['version']) == ('Second', '', 2)
        actor(DOC, 'SELECT * FROM public.clinic_consultations;', False)
        near = json.dumps({'near_od_sph': '+2.00', 'pd_near': '60', 'lens_type': 'Bifocal'})
        execute(MORE['014_near_vision_pd_lens.sql'])
        actor(DOC, f"SELECT public.clinic_save_consultation('{A}','{visit}','{near}',2);")
        saved = json.loads(actor(DOC, open_it))['notes']
        assert (saved['near_od_sph'], saved['pd_near'], saved['lens_type']) == (
            '+2.00',
            '60',
            'Bifocal',
        )
        # 019: earlier visits of the same patient, for the doctor only.
        execute(MORE['019_previous_visits.sql'])
        execute(MORE['019_previous_visits.sql'])
        earlier_of = f"SELECT public.clinic_previous_consultations('{A}','{visit}');"
        assert json.loads(actor(DOC, earlier_of)) == []  # today's notes are not "earlier"
        patient = execute(f"SELECT patient_id FROM public.clinic_visits WHERE id='{visit}';")
        last_week = execute(
            "INSERT INTO public.clinic_visits(tenant_id,patient_id,visit_date,visit_type,status,"
            "creation_request_id,created_by_user_id,updated_by_user_id) VALUES "
            f"('{A}','{patient}',current_date-7,'new','completed',gen_random_uuid(),'{SA}','{SA}') "
            'RETURNING id;'
        )
        execute(
            'INSERT INTO public.clinic_consultations(tenant_id,visit_id,rx,doctor_user_id) '
            f"VALUES ('{A}','{last_week}','Ed. Old Drop','{DOC}');"
        )
        history = json.loads(actor(DOC, earlier_of))
        assert [item['notes']['rx'] for item in history] == ['Ed. Old Drop'], history
        actor(SA, earlier_of, False)
        actor(DOC, f"SELECT public.clinic_previous_consultations('{B}','{visit}');", False)
        # 020: removes the unused columns, but never while one of them holds a value.
        execute(
            'CREATE SCHEMA storage; CREATE TABLE storage.buckets(id text PRIMARY KEY, name text, public boolean);'
        )
        for name in (
            '010_prescription_paper.sql',
            '013_paper_field_positions.sql',
            '016_paper_layout.sql',
        ):
            execute(MORE[name])
        execute(MORE['020_remove_unused_columns.sql'], False)  # near vision was saved above
        cleared = ', '.join(f"{n}=''" for n in ('near_od_sph', 'pd_near', 'lens_type'))
        execute(f'UPDATE public.clinic_consultations SET {cleared};')
        execute(MORE['020_remove_unused_columns.sql'])
        execute(MORE['020_remove_unused_columns.sql'])
        left = execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND "
            "(column_name IN ('aadhaar_hash','layout','lens_type') OR column_name LIKE 'near\\_%' "
            "OR column_name LIKE 'pd\\_%');"
        )
        assert left == '0', left
        # Registration (which joins the queue) and saving notes still work.
        actor(
            SA,
            f"SELECT id FROM public.clinic_register_patient('{A}','00000000-0000-4000-8000-000000000099',"
            "'After','Cleanup','1990-01-01',NULL,'9876500000','Road','Amgaon');",
        )
        current = json.loads(actor(DOC, open_it))['notes']['version']
        after = json.dumps({'rx': 'Still saves'})
        actor(DOC, f"SELECT public.clinic_save_consultation('{A}','{visit}','{after}',{current});")
        assert json.loads(actor(DOC, open_it))['notes']['rx'] == 'Still saves'
        # 021: a second visit on the same day sees the first one in its history.
        execute(MORE['021_more_than_one_visit_a_day.sql'])
        execute(MORE['021_more_than_one_visit_a_day.sql'])
        execute(f"UPDATE public.clinic_visits SET status='completed' WHERE id='{visit}';")
        patient = execute(f"SELECT patient_id FROM public.clinic_visits WHERE id='{visit}';")
        later = json.loads(
            actor(
                SA,
                f"SELECT public.clinic_create_visit('{A}','{patient}','follow_up',gen_random_uuid());",
            )
        )
        assert later['created']
        history = json.loads(
            actor(
                DOC, f"SELECT public.clinic_previous_consultations('{A}','{later['visit']['id']}');"
            )
        )
        assert history[0]['notes']['rx'] == 'Still saves', history
        print(
            'PASS migrations 012, 014, 019 and 020: doctor only, saved and reopened, stale save refused, no table access. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                check=True,
                capture_output=True,
            )
