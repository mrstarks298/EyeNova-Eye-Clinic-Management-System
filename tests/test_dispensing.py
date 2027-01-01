"""Dispense medicine: line splitting, staff only, own clinic. No live Supabase."""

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
from backend.dispensing.rx_lines import medicine_lines

CLINIC = '00000000-0000-4000-8000-000000000021'
PATIENT = '00000000-0000-4000-8000-000000000031'
VISIT = '00000000-0000-4000-8000-000000000051'
ITEM = {'medicine': 'Ed. Alpha', 'dose': 'BD', 'quantity': 2}


class LineTests(unittest.TestCase):
    def test_split_like_the_source_file(self):
        text = 'Ed. Alpha - BD\nOc. Beta : night, Ed. Gamma - TDS\nReview after 1 week\n- note\n\nEd. Alpha - BD'
        self.assertEqual(
            medicine_lines(text),
            [
                {'medicine': 'Ed. Alpha', 'dose': 'BD'},
                {'medicine': 'Oc. Beta', 'dose': 'night'},
                {'medicine': 'Ed. Gamma', 'dose': 'TDS'},
            ],
        )
        self.assertEqual(medicine_lines('Ed. Dew Eye'), [{'medicine': 'Ed. Dew Eye', 'dose': ''}])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        app.dependency_overrides[get_staff_context] = lambda: {
            'client': self.db,
            'tenant_id': CLINIC,
        }
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def answer(self, data):
        self.db.rpc.return_value.execute.return_value.data = data

    def test_record_marks_given_lines(self):
        given = {'visit_id': VISIT, 'medicine': 'Ed. Alpha', 'dose': 'BD', 'quantity': 2}
        self.answer(
            {
                'patient': {'name': 'Test', 'patient_number': '1'},
                'prescriptions': [
                    {
                        'visit_id': VISIT,
                        'visit_date': '2026-12-31',
                        'rx': 'Ed. Alpha - BD\nEd. Beta',
                    }
                ],
                'dispensed': [given],
            }
        )
        data = self.client.get(f'/api/dispensing/patients/{PATIENT}').json()
        lines = data['prescriptions'][0]['lines']
        self.assertEqual([line['given'] for line in lines], [given, None])
        self.assertNotIn('rx', data['prescriptions'][0])
        self.assertEqual(self.db.rpc.call_args.args[1]['p_tenant_id'], CLINIC)

    def test_visit_history_of_own_clinic(self):
        query = self.db.table.return_value
        for name in ('select', 'eq', 'neq', 'order', 'limit'):
            getattr(query, name).return_value = query
        query.execute.return_value.data = [{'id': VISIT, 'visit_date': '2026-12-31'}]
        self.answer({'patient': {}, 'prescriptions': [], 'dispensed': []})
        data = self.client.get(f'/api/visits/patients/{PATIENT}/history').json()
        self.assertEqual((data['visits'][0]['id'], data['prescriptions']), (VISIT, []))
        query.eq.assert_any_call('tenant_id', CLINIC)

    def test_dispense_sends_own_clinic(self):
        self.answer(1)
        response = self.client.post('/api/dispensing', json={'visit_id': VISIT, 'items': [ITEM]})
        self.assertEqual((response.status_code, response.json()), (201, {'dispensed': 1}))
        name, params = self.db.rpc.call_args.args
        self.assertEqual(
            (name, params['p_tenant_id'], params['p_items']), ('clinic_dispense', CLINIC, [ITEM])
        )

    def test_bad_requests(self):
        for items in (
            [],
            [ITEM | {'quantity': 0}],
            [ITEM | {'quantity': '2'}],
            [ITEM | {'extra': 1}],
        ):
            response = self.client.post('/api/dispensing', json={'visit_id': VISIT, 'items': items})
            self.assertEqual(response.status_code, 422, items)
        self.db.rpc.assert_not_called()

    def test_doctor_is_refused(self):
        del app.dependency_overrides[get_staff_context]
        app.dependency_overrides[get_current_user] = lambda: {
            'role': 'doctor',
            'clinic': {'id': CLINIC},
        }
        self.assertEqual(self.client.get(f'/api/dispensing/patients/{PATIENT}').status_code, 403)

    def test_database_errors_are_plain(self):
        for code, status in (('23505', 409), ('P0002', 404), ('22023', 422), ('PGRST202', 503)):
            self.db.rpc.side_effect = APIError({'code': code, 'message': 'secret detail'})
            response = self.client.post(
                '/api/dispensing', json={'visit_id': VISIT, 'items': [ITEM]}
            )
            self.assertEqual(response.status_code, status)
            self.assertNotIn('secret', response.text)


if __name__ == '__main__':
    unittest.main()
