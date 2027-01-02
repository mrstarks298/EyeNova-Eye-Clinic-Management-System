"""Check new/legacy startup from outside the project, without live Supabase calls."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).parents[1]


class BackendStartupTests(unittest.TestCase):
    def check_startup(self, entry, app_dir, port):
        env = dict(
            os.environ,
            SUPABASE_URL='https://example.supabase.co',
            SUPABASE_PUBLISHABLE_KEY='sb_publishable_placeholder',
            SUPABASE_SECRET_KEY='sb_secret_placeholder',
        )
        base = f'http://127.0.0.1:{port}'
        with tempfile.TemporaryDirectory(prefix='eyenova-startup-') as directory:
            with open(Path(directory) / 'server.log', 'w+') as log:
                server = subprocess.Popen(
                    [
                        sys.executable,
                        '-m',
                        'uvicorn',
                        entry,
                        '--app-dir',
                        str(app_dir),
                        '--host',
                        '127.0.0.1',
                        '--port',
                        str(port),
                    ],
                    env=env,
                    cwd=directory,
                    stdout=log,
                    stderr=log,
                )
                try:
                    for attempt in range(60):
                        if server.poll() is not None:
                            log.seek(0)
                            self.fail(log.read())
                        try:
                            urllib.request.urlopen(base + '/docs', timeout=2).close()
                            break
                        except urllib.error.URLError:
                            time.sleep(0.15)
                    else:
                        self.fail('Temporary server did not start')

                    for path, expected in [
                        ('/login', 200),
                        ('/staff/login', 200),
                        ('/assets/auth/portal.js', 200),
                        ('/api/auth/me', 401),
                        ('/api/staff', 401),
                        ('/api/clinic/logo', 401),
                        ('/backend/login/.env', 404),
                    ]:
                        try:
                            with urllib.request.urlopen(base + path, timeout=5) as response:
                                status = response.status
                        except urllib.error.HTTPError as exc:
                            status = exc.code
                        self.assertEqual(status, expected, path)

                    with urllib.request.urlopen(base + '/openapi.json', timeout=5) as response:
                        schema = json.load(response)
                    self.assertEqual(
                        set(schema['paths']),
                        {
                            '/api/account/password',
                            '/api/account/recovery-code',
                            '/api/auth/forgot',
                            '/api/billing/{bill_number}',
                            '/api/billing/{bill_number}/delete',
                            '/api/doctor/phrases',
                            '/api/doctor/phrases/{box}',
                            '/api/records/backup',
                            '/api/records/day',
                            '/api/records/excel',
                            '/api/records/patients',
                            '/api/records/patients/{patient_id}',
                            '/api/records/patients/{patient_id}/excel',
                            '/api/reports/day',
                            '/api/reports/day/excel',
                            '/api/staff/{user_id}/active',
                            '/api/staff/{user_id}/password',
                            '/api/visits/queue/{queue_id}/remove',
                            '/api/auth/login',
                            '/api/auth/register',
                            '/api/auth/me',
                            '/api/staff',
                            '/api/clinic/logo',
                            '/api/clinic/paper-formats',
                            '/api/doctor/todays-opd',
                            '/api/doctor/rule-files',
                            '/api/doctor/rule-files/current',
                            '/api/doctor/rule-files/rx-entry',
                            '/api/doctor/rule-files/dx-entry',
                            '/api/doctor/rule-files/{file_id}/file',
                            '/api/doctor/visits/{visit_id}/consultation',
                            '/api/doctor/visits/{visit_id}/history',
                            '/api/clinic/paper-formats/current',
                            '/api/clinic/paper-formats/{paper_id}',
                            '/api/clinic/paper-formats/{paper_id}/image',
                            '/health/db',
                            '/api/patients',
                            '/api/patients/{patient_id}',
                            '/api/visits',
                            '/api/visits/patients/{patient_id}/context',
                            '/api/visits/queue',
                            '/api/doctor/queue/{queue_id}/status',
                            '/api/dispensing',
                            '/api/billing',
                            '/api/billing/patients/{patient_id}',
                            '/api/dispensing/patients/{patient_id}',
                            '/api/visits/patients/{patient_id}/history',
                        },
                    )
                    request = urllib.request.Request(
                        base + '/api/auth/login',
                        data=json.dumps({'password': 'private-test-password'}).encode(),
                        headers={'Content-Type': 'application/json'},
                        method='POST',
                    )
                    with self.assertRaises(urllib.error.HTTPError) as caught:
                        urllib.request.urlopen(request, timeout=5)
                    self.assertEqual(caught.exception.code, 422)
                    self.assertNotIn(b'private-test-password', caught.exception.read())
                finally:
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)

    def test_new_package_entrypoint(self):
        self.check_startup('backend.main:app', ROOT, 8023)

    def test_legacy_entrypoint(self):
        self.check_startup('login:app', ROOT / 'backend/login', 8024)


if __name__ == '__main__':
    unittest.main()
