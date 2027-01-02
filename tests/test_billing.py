"""Bill Patient: staff only, own clinic, correct amounts. No live Supabase."""

import os
import unittest
from unittest.mock import Mock

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from backend.app.main import app
from backend.core.dependencies import get_current_user, get_staff_context

CLINIC = '00000000-0000-4000-8000-000000000021'
PATIENT = '00000000-0000-4000-8000-000000000031'
BILL = {'patient_id': PATIENT, 'request_id': CLINIC, 'consultation': '500', 'medicine': '250.50'}


class BillingTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.rpc.return_value.execute.return_value.data = {'bill_number': 'BILL-1'}
        app.dependency_overrides[get_staff_context] = lambda: {
            'client': self.db,
            'tenant_id': CLINIC,
        }
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def test_bill_sends_own_clinic_and_exact_amounts(self):
        response = self.client.post('/api/billing', json=BILL)
        self.assertEqual((response.status_code, response.json()), (201, {'bill_number': 'BILL-1'}))
        name, params = self.db.rpc.call_args.args
        self.assertEqual((name, params['p_tenant_id']), ('clinic_create_bill', CLINIC))
        self.assertEqual(
            (params['p_consultation'], params['p_procedure'], params['p_medicine']),
            ('500', '0', '250.50'),
        )

    def test_wrong_amounts_are_refused(self):
        for changes in (
            {'consultation': '-1'},
            {'consultation': '1.234'},
            {'consultation': 'five'},
            {'consultation': '0', 'medicine': '0'},
            {'extra': 1},
        ):
            self.assertEqual(
                self.client.post('/api/billing', json=BILL | changes).status_code, 422, changes
            )
        self.db.rpc.assert_not_called()

    def test_correct_and_delete(self):
        url = '/api/billing/BILL-20261231-0001'
        body = {'version': 0, 'consultation': '300'}
        self.assertEqual(self.client.put(url, json=body).status_code, 200)
        name, params = self.db.rpc.call_args.args
        self.assertEqual((name, params['p_version'], params['p_consultation']), ('clinic_correct_bill', 0, '300'))
        self.assertEqual(self.client.post(url + '/delete', json={'version': 1}).status_code, 200)
        self.assertEqual(self.db.rpc.call_args.args[0], 'clinic_delete_bill')
        self.db.rpc.reset_mock()
        for path, wrong in (
            (url, {'consultation': '300'}),
            (url, {'version': 0, 'consultation': '0'}),
            ('/api/billing/anything', body),
        ):
            self.assertEqual(self.client.put(path, json=wrong).status_code, 422, wrong)
        self.db.rpc.assert_not_called()
        self.db.rpc.return_value.execute.side_effect = APIError({'code': 'P0003', 'message': ''})
        self.assertEqual(self.client.put(url, json=body).status_code, 409)

    def test_doctor_is_refused(self):
        del app.dependency_overrides[get_staff_context]
        app.dependency_overrides[get_current_user] = lambda: {
            'role': 'doctor',
            'clinic': {'id': CLINIC},
        }
        self.assertEqual(self.client.get(f'/api/billing/patients/{PATIENT}').status_code, 403)

    def test_database_errors_are_plain(self):
        for code, status in (('P0002', 404), ('23514', 422), ('PGRST202', 503), ('XX000', 503)):
            self.db.rpc.side_effect = APIError({'code': code, 'message': 'secret detail'})
            response = self.client.post('/api/billing', json=BILL)
            self.assertEqual(response.status_code, status)
            self.assertNotIn('secret', response.text)


if __name__ == '__main__':
    unittest.main()
