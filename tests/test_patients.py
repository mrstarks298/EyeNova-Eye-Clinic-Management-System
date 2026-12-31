"""Patient API validation and isolation; fake clients, no remote patient records."""

import os

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')
import unittest
from unittest.mock import Mock, patch
from uuid import UUID
from types import SimpleNamespace as NS
from fastapi.testclient import TestClient
from fastapi import HTTPException
from backend.app.main import app
from backend.patients import routes as module
from backend.patients.schemas import PatientCreate, PatientUpdate, clinic_today
from pydantic import ValidationError
from postgrest.exceptions import APIError

T = '00000000-0000-4000-8000-000000000021'
ID = '00000000-0000-4000-8000-000000000031'
DETAILS = dict(
    first_name=' Priya ',
    surname='Sharma',
    date_of_birth='1990-01-01',
    phone_number='+91 98765 43210',
    address=' Test Road ',
    village=' Test Village ',
    gender='female',
)
BODY = DETAILS | {'registration_request_id': ID}


class PatientTests(unittest.TestCase):
    def setUp(self):
        self.q = Mock()
        for method in ['select', 'eq', 'ilike', 'order', 'range', 'limit', 'update']:
            getattr(self.q, method).return_value = self.q
        self.q.execute.return_value = NS(data=[])
        self.db = Mock()
        self.db.table.return_value = self.q
        self.db.rpc.return_value = self.q
        self.context = {'client': self.db, 'tenant_id': T}
        app.dependency_overrides[module.patient_context] = lambda: self.context
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_anonymous_and_doctor_denied(self):
        app.dependency_overrides.clear()
        self.assertEqual(self.client.get('/api/patients?q=ab').status_code, 401)
        with self.assertRaises(HTTPException) as caught:
            module.patient_context({'role': 'doctor'}, None)
        self.assertEqual(caught.exception.status_code, 403)

    def test_user_client_not_secret_and_verified_tenant(self):
        with patch.object(module.db, 'new_client', return_value=self.db) as factory:
            result = module.patient_context(
                {'role': 'staff', 'clinic': {'id': T}}, NS(credentials='verified-test-token')
            )
        factory.assert_called_once_with(module.db.PUBLISHABLE_KEY)
        self.db.postgrest.auth.assert_called_once_with('verified-test-token')
        self.assertEqual(result['tenant_id'], T)

    def test_birth_and_identity_validation(self):
        for extra in [
            {'date_of_birth': None},
            {'estimated_birth_year': 1990},
            {'date_of_birth': '2999-01-01'},
            {'date_of_birth': None, 'estimated_birth_year': 1800},
            {'tenant_id': 'other'},
            {'created_by_user_id': 'other'},
            {'first_name': ' '},
            {'village': ' '},
            {'village': None},
            {'gender': 'unknown'},
            {'aadhaar_last4': '123'},
            {'aadhaar_last4': '123456789012'},
            {'aadhaar_last4': 'abcd'},
            {'phone_number': 'abc'},
            {'phone_number': None},
            {'phone_number': '1234567890'},
            {'phone_number': '98765'},
            {'surname': ' '},
            {'surname': None},
            {'registration_request_id': 'bad'},
        ]:
            with self.assertRaises(ValidationError):
                PatientCreate(**(BODY | extra))
        body = PatientCreate(**BODY)
        self.assertEqual(body.first_name, 'Priya')
        self.assertEqual(body.village, 'Test Village')
        self.assertEqual(body.phone_number, '9876543210')
        for typed in ('09876543210', '919876543210', '9876543210'):
            self.assertEqual(
                PatientCreate(**(BODY | {'phone_number': typed})).phone_number, '9876543210'
            )
        estimated = PatientCreate(
            **(BODY | {'date_of_birth': None, 'estimated_birth_year': clinic_today().year})
        )
        self.assertEqual(estimated.estimated_birth_year, clinic_today().year)

    def test_create_rpc_scoped_and_no_identity_from_client(self):
        self.q.execute.return_value = NS(
            data=[
                {
                    'id': ID,
                    'patient_number': 'P-TEST',
                    'tenant_id': T,
                    'registration_request_id': ID,
                }
            ]
        )
        r = self.client.post('/api/patients', json=BODY)
        self.assertEqual(r.status_code, 201)
        args = self.db.rpc.call_args.args
        self.assertEqual(args[0], 'clinic_register_patient')
        self.assertEqual(args[1]['p_tenant_id'], T)
        self.assertFalse(args[1]['p_allow_possible_duplicate'])
        self.assertEqual(r.headers['cache-control'], 'no-store')
        self.assertNotIn('registration_request_id', r.json()['patient'])

    def test_search_literal_wildcards_paginated_and_scoped(self):
        self.q.execute.return_value = NS(data=[{'id': str(i)} for i in range(26)])
        r = self.client.get('/api/patients', params={'q': 'ab%,(x)_', 'page': 1})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()['patients']), 25)
        self.assertTrue(r.json()['has_more'])
        self.q.eq.assert_called_with('tenant_id', T)
        self.q.range.assert_called_once_with(25, 50)
        self.q.ilike.assert_called_once_with('search_name', r'%ab\%,(x)\_%')

    def test_phone_search_and_invalid_search_limits(self):
        self.client.get('/api/patients', params={'q': '+91 987', 'search_by': 'phone'})
        self.q.ilike.assert_called_with('phone_number', '%91987%')
        for query in [
            'q=a',
            'q=ab&search_by=unknown',
            'q=ab&page=-1',
            'q=ab&page=401',
            'q=ab&search_by=phone',
        ]:
            self.assertEqual(self.client.get('/api/patients?' + query).status_code, 422)

    def test_create_returns_todays_queue_number(self):
        self.q.execute.side_effect = [NS(data=[{'id': ID}]), NS(data=[{'queue_number': 3}])]
        self.assertEqual(self.client.post('/api/patients', json=BODY).json()['queue_number'], 3)
        # A failed lookup still reports the saved patient.
        self.q.execute.side_effect = [NS(data=[{'id': ID}]), RuntimeError('queue unavailable')]
        r = self.client.post('/api/patients', json=BODY)
        self.assertEqual(r.status_code, 201)
        self.assertIsNone(r.json()['queue_number'])

    def test_search_by_surname(self):
        self.client.get('/api/patients', params={'q': 'Sha', 'search_by': 'surname'})
        self.q.ilike.assert_called_with('surname', '%Sha%')
        self.assertEqual(
            self.client.get(
                '/api/patients', params={'q': 'Am', 'search_by': 'village'}
            ).status_code,
            422,
        )

    def test_search_by_aadhaar_last_four(self):
        self.client.get('/api/patients', params={'q': '9012', 'search_by': 'aadhaar_last4'})
        self.q.ilike.assert_called_with('aadhaar_last4', '%9012%')
        for wrong in ('90', '90123', 'abcd'):
            self.assertEqual(
                self.client.get(
                    '/api/patients', params={'q': wrong, 'search_by': 'aadhaar_last4'}
                ).status_code,
                422,
            )

    def test_foreign_patient_read_and_edit_returns_not_found(self):
        self.assertEqual(self.client.get('/api/patients/' + ID).status_code, 404)
        r = self.client.put('/api/patients/' + ID, json=DETAILS | {'expected_version': 1})
        self.assertEqual(r.status_code, 404)
        self.q.eq.assert_any_call('tenant_id', T)
        self.q.eq.assert_any_call('id', ID)

    def test_update_version_filter_and_stale_conflict(self):
        self.q.execute.side_effect = [NS(data=[]), NS(data=[{'id': ID}])]
        r = self.client.put('/api/patients/' + ID, json=DETAILS | {'expected_version': 1})
        self.assertEqual(r.status_code, 409)
        self.q.eq.assert_any_call('version', 1)
        self.assertNotIn('expected_version', self.q.update.call_args.args[0])

    def test_update_returns_record_and_cannot_change_system_fields(self):
        self.q.execute.return_value = NS(
            data=[{'id': ID, 'version': 2, 'registration_request_id': ID}]
        )
        r = self.client.put('/api/patients/' + ID, json=DETAILS | {'expected_version': 1})
        self.assertEqual(r.json()['patient'], {'id': ID, 'version': 2})
        for extra in [{'patient_number': 'override'}, {'tenant_id': 'other'}, {'version': 99}]:
            self.assertEqual(
                self.client.put(
                    '/api/patients/' + ID, json=DETAILS | {'expected_version': 1} | extra
                ).status_code,
                422,
            )

    def test_only_aadhaar_last_four_is_sent_to_database(self):
        self.q.execute.return_value = NS(data=[{'id': ID}])
        self.client.post('/api/patients', json=BODY | {'aadhaar_last4': '9012'})
        sent = self.db.rpc.call_args.args[1]
        self.assertEqual(sent['p_aadhaar_last4'], '9012')
        self.assertNotIn('p_aadhaar_hash', sent)

    def test_storage_errors_sanitized_and_duplicate_confirmation(self):
        for code, status in [
            ('P0002', 409),
            ('42501', 403),
            ('PGRST202', 503),
            ('23514', 422),
            ('23505', 409),
        ]:
            self.q.execute.side_effect = APIError(
                {'code': code, 'message': 'private patient details', 'details': None, 'hint': None}
            )
            r = self.client.post('/api/patients', json=BODY | {'allow_possible_duplicate': True})
            self.assertEqual(r.status_code, status)
            self.assertNotIn('private patient details', r.text)
        self.assertTrue(self.db.rpc.call_args.args[1]['p_allow_possible_duplicate'])


if __name__ == '__main__':
    unittest.main()
