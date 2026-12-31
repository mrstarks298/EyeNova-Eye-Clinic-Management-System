"""Validate logo constraints in a disposable PostgreSQL cluster, never Supabase."""

import base64
from io import BytesIO
from pathlib import Path
import subprocess
import tempfile
from PIL import Image

BIN = Path('/usr/lib/postgresql/16/bin')
SQL = (Path(__file__).parents[1] / 'db/migrations/002_clinic_logo_base64.sql').read_text()
with tempfile.TemporaryDirectory(prefix='eyenova-logo-db-') as directory:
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
        assert (result.returncode == 0) == ok, result.stderr
        return result

    def update(value, ok=True):
        execute(
            "UPDATE public.saas_tenants SET logo_base64='" + value.replace("'", "''") + "';", ok=ok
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
                f"-h '' -k {base} -p 55439",
                '-w',
                'start',
            ],
            check=True,
            capture_output=True,
        )
        started = True
        execute(
            "CREATE TABLE public.saas_tenants (id integer PRIMARY KEY, tenant_name text); INSERT INTO public.saas_tenants VALUES (1,'Example Clinic');"
        )
        execute(SQL)
        execute(SQL)
        assert execute('SELECT logo_base64 IS NULL FROM public.saas_tenants;').stdout.strip() == 't'
        out = BytesIO()
        Image.new('RGB', (20, 20), 'green').save(out, format='WEBP')
        prefix = 'data:image/webp;base64,'
        logo = prefix + base64.b64encode(out.getvalue()).decode()
        update(logo)
        assert execute('SELECT logo_base64 FROM public.saas_tenants;').stdout.strip() == logo
        update(prefix + base64.b64encode(b'x' * 262144).decode())
        # Same Base64 character count can represent one or two extra decoded bytes.
        update(prefix + base64.b64encode(b'x' * 262145).decode(), ok=False)
        update(prefix + base64.b64encode(b'x' * 262147).decode(), ok=False)
        for bad in (
            'data:image/svg+xml;base64,PHN2Zz4=',
            'not-base64',
            prefix + '!invalid!',
            prefix,
        ):
            update(bad, ok=False)
        execute('UPDATE public.saas_tenants SET logo_base64=NULL;')
        assert (
            execute('SELECT tenant_name FROM public.saas_tenants;').stdout.strip()
            == 'Example Clinic'
        )
        print(
            'PASS: PostgreSQL logo migration and rerun; existing NULL logo; valid Base64 roundtrip; exact 256 KiB decoded boundary; oversized/invalid values rejected; clinic data preserved. Temporary database only.'
        )
    finally:
        if started:
            subprocess.run(
                [str(BIN / 'pg_ctl'), '-D', str(data), '-m', 'fast', '-w', 'stop'],
                capture_output=True,
                check=True,
            )
