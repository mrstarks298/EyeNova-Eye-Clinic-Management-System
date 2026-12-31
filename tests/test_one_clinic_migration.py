"""Exercise the migration in an isolated temporary PostgreSQL cluster, never Supabase."""

from pathlib import Path
import subprocess
import tempfile

BIN = Path('/usr/lib/postgresql/16/bin')
SQL = (Path(__file__).parents[1] / 'db/migrations/001_one_clinic_per_account.sql').read_text()
with tempfile.TemporaryDirectory(prefix='eyenova-clinic-db-') as directory:
    base = Path(directory)
    data = base / 'data'
    subprocess.run(
        [str(BIN / 'initdb'), '-D', str(data), '-A', 'trust', '--no-locale', '-U', 'testowner'],
        check=True,
        capture_output=True,
    )
    started = False

    def execute(sql, ok=True):
        result = subprocess.run(
            [
                str(BIN / 'psql'),
                '-h',
                str(base),
                '-p',
                '55439',
                '-U',
                'testowner',
                '-d',
                'postgres',
                '-v',
                'ON_ERROR_STOP=1',
                '-At',
            ],
            input=sql,
            text=True,
            capture_output=True,
        )
        if ok:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode != 0, 'Expected constraint/preflight rejection'
        return result

    try:
        subprocess.run(
            [
                str(BIN / 'pg_ctl'),
                '-D',
                str(data),
                '-l',
                str(base / 'server.log'),
                '-o',
                f"-h '' -k {base} -p 55439",
                '-w',
                'start',
            ],
            check=True,
            capture_output=True,
        )
        started = True
        execute(
            'CREATE TABLE public.auth_memberships (id uuid, user_id uuid NOT NULL, tenant_id uuid NOT NULL, is_active boolean NOT NULL DEFAULT true, UNIQUE(tenant_id,user_id));'
        )
        execute(
            "INSERT INTO public.auth_memberships VALUES ('00000000-0000-4000-8000-000000000001','00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000021',true),('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000022',false);"
        )
        result = execute(SQL, ok=False)
        assert 'Some accounts have multiple memberships' in result.stderr
        assert execute('SELECT count(*) FROM public.auth_memberships;').stdout.strip() == '2'
        # Remove the deliberately conflicting test fixture, not real application data.
        execute(
            "DELETE FROM public.auth_memberships WHERE id='00000000-0000-4000-8000-000000000002';"
        )
        execute(SQL)
        execute(SQL)  # idempotent
        assert execute('SELECT count(*) FROM public.auth_memberships;').stdout.strip() == '1'
        execute(
            "INSERT INTO public.auth_memberships VALUES ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000011','00000000-0000-4000-8000-000000000022',false);",
            ok=False,
        )
        execute(
            "INSERT INTO public.auth_memberships VALUES ('00000000-0000-4000-8000-000000000003','00000000-0000-4000-8000-000000000012','00000000-0000-4000-8000-000000000021',true);"
        )
        assert execute('SELECT count(*) FROM public.auth_memberships;').stdout.strip() == '2'
        print(
            'PASS: PostgreSQL 16 migration preflight rejects duplicate/disabled memberships without data loss; repeat application succeeds; one account cannot join another clinic; multiple accounts can share one clinic. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                capture_output=True,
                check=True,
            )
