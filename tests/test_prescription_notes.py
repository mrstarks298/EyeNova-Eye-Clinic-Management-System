"""Prescription notes API: doctor only, own clinic, known fields only. No live Supabase."""

import os
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from backend.app.main import app
from backend.consultations import routes as module
from backend.core import supabase_client
from backend.core.dependencies import bearer_scheme, get_current_user

CLINIC = '00000000-0000-4000-8000-000000000021'
VISIT = '00000000-0000-4000-8000-000000000051'
PATH = f'/api/doctor/visits/{VISIT}/consultation'
DOCTOR = {'role': 'doctor', 'clinic': {'id': CLINIC}}


class NotesTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.rpc.return_value.execute.return_value = NS(data=1)
        patcher = patch.object(supabase_client, 'new_client', return_value=self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        app.dependency_overrides[get_current_user] = lambda: DOCTOR
        app.dependency_overrides[bearer_scheme] = lambda: NS(credentials='doctor-token')
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def test_save_sends_own_clinic_and_every_column(self):
        response = self.client.put(PATH, json={'version': 0, 'notes': {'rx': 'Ed. Dew Eye'}})
        self.assertEqual(response.json(), {'version': 1})
        name, params = self.db.rpc.call_args.args
        self.assertEqual((name, params['p_tenant_id']), ('clinic_save_consultation', CLINIC))
        self.assertEqual(params['p_notes']['rx'], 'Ed. Dew Eye')
        self.assertEqual(params['p_notes']['advice'], '')

    def test_staff_and_unknown_fields_refused(self):
        body = {'version': 0, 'notes': {'tenant_id': 'other'}}
        self.assertEqual(self.client.put(PATH, json=body).status_code, 422)
        app.dependency_overrides[get_current_user] = lambda: DOCTOR | {'role': 'staff'}
        self.assertEqual(self.client.get(PATH).status_code, 403)
        self.db.rpc.assert_not_called()

    def test_earlier_visits(self):
        self.db.rpc.return_value.execute.return_value = NS(data=[{'visit_date': '2026-12-01'}])
        response = self.client.get(PATH.replace('consultation', 'history'))
        self.assertEqual(response.json(), {'visits': [{'visit_date': '2026-12-01'}]})
        name, params = self.db.rpc.call_args.args
        self.assertEqual((name, params['p_tenant_id']), ('clinic_previous_consultations', CLINIC))
        app.dependency_overrides[get_current_user] = lambda: DOCTOR | {'role': 'staff'}
        self.assertEqual(self.client.get(PATH.replace('consultation', 'history')).status_code, 403)

    def test_database_errors(self):
        for code, status in (('P0002', 404), ('P0003', 409), ('PGRST202', 503)):
            error = APIError({'code': code, 'message': 'private', 'details': None, 'hint': None})
            self.db.rpc.return_value.execute.side_effect = error
            response = self.client.get(PATH)
            self.assertEqual(response.status_code, status)
            self.assertNotIn('private', response.text)


if __name__ == '__main__':
    unittest.main()
