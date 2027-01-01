"""Doctor OPD API: doctor only, own clinic, counts. No live Supabase."""

import os
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.core import supabase_client
from backend.core.dependencies import bearer_scheme, get_current_user
from backend.visits import doctor_routes as module

CLINIC = '00000000-0000-4000-8000-000000000021'
DOCTOR = {'role': 'doctor', 'clinic': {'id': CLINIC}}
PATH = '/api/doctor/todays-opd'


class OpdTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        rows = [{'visit_type': 'new'}, {'visit_type': 'follow_up'}, {'visit_type': 'new'}]
        self.db.rpc.return_value.execute.return_value = NS(data=rows)
        patcher = patch.object(supabase_client, 'new_client', return_value=self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        app.dependency_overrides[get_current_user] = lambda: DOCTOR
        app.dependency_overrides[bearer_scheme] = lambda: NS(credentials='doctor-token')
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def test_counts_and_clinic_scope(self):
        data = self.client.get(PATH).json()
        self.assertEqual((data['total'], data['new'], data['follow_up']), (3, 2, 1))
        self.db.rpc.assert_called_once_with('clinic_todays_opd', {'p_tenant_id': CLINIC})
        self.db.postgrest.auth.assert_called_once_with('doctor-token')

    def test_another_day(self):
        data = self.client.get(PATH + '?day=2026-12-20').json()
        self.assertEqual(data['date'], '2026-12-20')
        self.db.rpc.assert_called_with(
            'clinic_todays_opd', {'p_tenant_id': CLINIC, 'p_date': '2026-12-20'}
        )
        self.assertEqual(self.client.get(PATH + '?day=yesterday').status_code, 422)

    def test_staff_refused(self):
        app.dependency_overrides[get_current_user] = lambda: DOCTOR | {'role': 'staff'}
        self.assertEqual(self.client.get(PATH).status_code, 403)
        self.db.rpc.assert_not_called()

    def test_doctor_changes_status(self):
        path = f'/api/doctor/queue/{CLINIC}/status'
        body = {'status': 'called', 'expected_version': 1}
        self.assertEqual(self.client.patch(path, json=body).status_code, 200)
        self.assertEqual(self.db.rpc.call_args.args[1]['p_expected_version'], 1)
        for wrong in ({'status': 'bad'}, {'expected_version': 0}, {'expected_version': True}):
            self.assertEqual(self.client.patch(path, json=body | wrong).status_code, 422)
        app.dependency_overrides[get_current_user] = lambda: DOCTOR | {'role': 'staff'}
        self.assertEqual(self.client.patch(path, json=body).status_code, 403)

    def test_errors_are_hidden(self):
        self.db.rpc.return_value.execute.side_effect = RuntimeError('private detail')
        response = self.client.get(PATH)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('private detail', response.text)


if __name__ == '__main__':
    unittest.main()
