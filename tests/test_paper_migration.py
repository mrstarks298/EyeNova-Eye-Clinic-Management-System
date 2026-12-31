"""Checks migration 010 in a temporary PostgreSQL, never Supabase."""

import subprocess
import tempfile
from pathlib import Path

BIN = Path('/usr/lib/postgresql/16/bin')
ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / 'db/migrations/010_prescription_paper.sql').read_text()
POSITIONS = (ROOT / 'db/migrations/013_paper_field_positions.sql').read_text()
LAYOUT = (ROOT / 'db/migrations/016_paper_layout.sql').read_text()
A = '00000000-0000-4000-8000-000000000021'
B = '00000000-0000-4000-8000-000000000022'
USER = '00000000-0000-4000-8000-000000000011'

with tempfile.TemporaryDirectory(prefix='eyenova-paper-db-') as directory:
    base = Path(directory)
    data = base / 'data'
    subprocess.run(
        [str(BIN / 'initdb'), '-D', str(data), '-A', 'trust', '--no-locale', '-U', 'testowner'],
        check=True,
        capture_output=True,
    )

    def execute(sql, ok=True):
        command = [str(BIN / 'psql'), '-h', str(base), '-p', '55446', '-U', 'testowner']
        command += ['-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-Atq']
        result = subprocess.run(command, input=sql, text=True, capture_output=True)
        assert (result.returncode == 0) == ok, result.stderr or 'Expected rejection: ' + sql[:80]
        return result.stdout.strip()

    def add(clinic, path, width=90, ok=True):
        return execute(
            f"SET ROLE service_role; SELECT version FROM public.clinic_add_paper_format("
            f"'{clinic}','{USER}','rx.jpg','{path}',5,30,{width},60);",
            ok,
        )

    control = [str(BIN / 'pg_ctl'), '-D', str(data)]
    options = f"-h '' -k {base} -p 55446"
    subprocess.run(
        control + ['-l', str(base / 'log'), '-o', options, '-w', 'start'],
        check=True,
        capture_output=True,
    )
    try:
        execute(
            'CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role BYPASSRLS;'
            'GRANT USAGE ON SCHEMA public TO service_role, authenticated;'
            'CREATE SCHEMA storage; CREATE TABLE storage.buckets(id text PRIMARY KEY, name text, public boolean);'
            'CREATE TABLE public.saas_tenants(id uuid PRIMARY KEY);'
            'CREATE TABLE public.auth_users(id uuid PRIMARY KEY);'
            f"INSERT INTO public.saas_tenants VALUES ('{A}'),('{B}');"
            f"INSERT INTO public.auth_users VALUES ('{USER}');"
        )
        execute(SQL)
        execute(SQL)
        assert execute('SELECT public FROM storage.buckets;') == 'f'
        assert add(A, 'a1') == '1'
        assert add(A, 'a2') == '2'
        assert add(B, 'b1') == '1'
        add(A, 'wide', width=99, ok=False)
        current = (
            f"SELECT version FROM public.clinic_paper_formats WHERE tenant_id='{A}' AND is_current;"
        )
        assert execute(current) == '2'
        first = execute("SELECT id FROM public.clinic_paper_formats WHERE storage_path='a1';")
        use = (
            "SET ROLE service_role; SELECT version FROM public.clinic_use_paper_format('{}','{}');"
        )
        execute(use.format(B, first), ok=False)
        assert execute(use.format(A, first)) == '1'
        assert execute(current) == '1'
        execute('SET ROLE authenticated; SELECT * FROM public.clinic_paper_formats;', ok=False)
        execute(POSITIONS)
        execute(POSITIONS)
        assert execute('SELECT DISTINCT positions FROM public.clinic_paper_formats;') == '{}'
        execute(LAYOUT)
        execute(LAYOUT)
        assert execute('SELECT DISTINCT layout FROM public.clinic_paper_formats;') == 'classic'
        execute("UPDATE public.clinic_paper_formats SET layout = 'other';", False)
        assert add(A, 'a3') == '3'
        print(
            'PASS migrations 010 and 013: private storage, versions per clinic, one in use, no direct access.'
        )
    finally:
        subprocess.run(control + ['-m', 'fast', '-w', 'stop'], check=True, capture_output=True)
