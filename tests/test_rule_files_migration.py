"""Checks migration 018 (diagnosis and Rx files) in a temporary PostgreSQL, never Supabase."""

import subprocess
import tempfile
from pathlib import Path

BIN = Path('/usr/lib/postgresql/16/bin')
ROOT = Path(__file__).resolve().parents[1]
SQL = (ROOT / 'db/migrations/018_rule_files.sql').read_text()
A = '00000000-0000-4000-8000-000000000021'
B = '00000000-0000-4000-8000-000000000022'
USER = '00000000-0000-4000-8000-000000000011'

with tempfile.TemporaryDirectory(prefix='eyenova-rules-db-') as directory:
    base = Path(directory)
    data = base / 'data'
    subprocess.run(
        [str(BIN / 'initdb'), '-D', str(data), '-A', 'trust', '--no-locale', '-U', 'testowner'],
        check=True,
        capture_output=True,
    )

    def execute(sql, ok=True):
        command = [str(BIN / 'psql'), '-h', str(base), '-p', '55447', '-U', 'testowner']
        command += ['-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-Atq']
        result = subprocess.run(command, input=sql, text=True, capture_output=True)
        assert (result.returncode == 0) == ok, result.stderr or 'Expected rejection: ' + sql[:80]
        return result.stdout.strip()

    def add(clinic, kind, name, ok=True):
        return execute(
            "SET ROLE service_role; SELECT public.clinic_add_rule_file("
            f"'{clinic}','{USER}','{kind}','{name}','AAAA','{{}}'::jsonb);",
            ok,
        )

    control = [str(BIN / 'pg_ctl'), '-D', str(data)]
    options = f"-h '' -k {base} -p 55447"
    subprocess.run(
        control + ['-l', str(base / 'log'), '-o', options, '-w', 'start'],
        check=True,
        capture_output=True,
    )
    try:
        execute(
            'CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role BYPASSRLS;'
            'GRANT USAGE ON SCHEMA public TO service_role, authenticated;'
            'CREATE TABLE public.saas_tenants(id uuid PRIMARY KEY);'
            'CREATE TABLE public.auth_users(id uuid PRIMARY KEY);'
            f"INSERT INTO public.saas_tenants VALUES ('{A}'),('{B}');"
            f"INSERT INTO public.auth_users VALUES ('{USER}');"
        )
        execute(SQL)
        execute(SQL)
        # The built-in file is version 1, so the first upload is version 2.
        assert add(A, 'rx', 'first.xlsx') == '2'
        assert add(A, 'rx', 'second.xlsx') == '3'
        assert add(A, 'dx', 'symptoms.xlsx') == '2'
        assert add(B, 'rx', 'other.xlsx') == '2'
        add(A, 'zz', 'wrong.xlsx', ok=False)
        current = (
            "SELECT string_agg(file_name, ',' ORDER BY file_name) FROM public.clinic_rule_files "
            f"WHERE tenant_id='{A}' AND is_current;"
        )
        assert execute(current) == 'second.xlsx,symptoms.xlsx'
        first = execute("SELECT id FROM public.clinic_rule_files WHERE file_name='first.xlsx';")
        use = "SET ROLE service_role; SELECT public.clinic_use_rule_file('{}','rx',{});"
        execute(use.format(B, f"'{first}'"), ok=False)
        execute(use.format(A, f"'{first}'"))
        assert execute(current) == 'first.xlsx,symptoms.xlsx'
        execute(use.format(A, 'NULL'))  # back to the built-in file
        assert execute(current) == 'symptoms.xlsx'
        execute('SET ROLE authenticated; SELECT * FROM public.clinic_rule_files;', ok=False)
        execute(
            f"SET ROLE authenticated; SELECT public.clinic_use_rule_file('{A}','rx',NULL);",
            ok=False,
        )
        print('PASS migration 018: versions per clinic and kind, one in use, no direct access.')
    finally:
        subprocess.run(control + ['-m', 'fast', '-w', 'stop'], check=True, capture_output=True)
