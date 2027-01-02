"""Visit API contracts with fake storage; no remote clinic data."""

import os, unittest

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS
from fastapi.testclient import TestClient
from fastapi import HTTPException
from backend.app.main import app
from backend.visits import routes as m
from backend.core import dependencies as deps
from postgrest.exceptions import APIError

T = '00000000-0000-4000-8000-000000000021'
P = '00000000-0000-4000-8000-000000000031'


class VisitTests(unittest.TestCase):
    def setUp(self):
        self.q = Mock()
        for method in ['select', 'eq', 'neq', 'in_', 'lt', 'order', 'range', 'limit']:
            getattr(self.q, method).return_value = self.q
        self.q.execute.return_value = NS(data=[])
        self.db = Mock()
        self.db.table.return_value = self.q
        self.db.rpc.return_value = self.q
        app.dependency_overrides[m.get_staff_context] = lambda: {'client': self.db, 'tenant_id': T}
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_no_anonymous_or_doctor_access(self):
        app.dependency_overrides.clear()
        self.assertEqual(self.client.get('/api/visits/queue').status_code, 401)
        with self.assertRaises(HTTPException):
            deps.get_staff_context({'role': 'doctor'}, None)

    def test_verified_staff_uses_user_rls_client(self):
        with patch.object(deps.db, 'new_client', return_value=self.db) as factory:
            context = deps.get_staff_context(
                {'role': 'staff', 'clinic': {'id': T}}, NS(credentials='verified-token')
            )
        factory.assert_called_once_with(deps.db.PUBLISHABLE_KEY)
        self.db.postgrest.auth.assert_called_once_with('verified-token')
        self.assertEqual(context['tenant_id'], T)

    def test_remove_from_queue(self):
        url = f'/api/visits/queue/{P}/remove'
        self.q.execute.return_value = NS(data={'created': False})
        self.assertEqual(self.client.post(url, json={'expected_version': 2}).status_code, 200)
        self.db.rpc.assert_called_with(
            'clinic_remove_from_queue',
            {'p_tenant_id': T, 'p_queue_id': P, 'p_expected_version': 2},
        )
        self.q.execute.side_effect = APIError({'code': 'P0001', 'message': 'A bill is already made'})
        r = self.client.post(url, json={'expected_version': 2})
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()['detail'], 'A bill is already made, so this patient stays in the queue.')

    def test_context_missing_foreign_patient(self):
        self.assertEqual(self.client.get(f'/api/visits/patients/{P}/context').status_code, 404)
        self.q.eq.assert_any_call('tenant_id', T)

    def test_context_default_and_history(self):
        self.q.execute.side_effect = [NS(data=[{'id': P}]), NS(data=[]), NS(data=[])]
        r = self.client.get(f'/api/visits/patients/{P}/context')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()['has_previous_visits'])
        self.assertEqual(r.json()['default_visit_type'], 'follow_up')
        self.assertEqual(r.headers['cache-control'], 'no-store')

    def test_create_scoped_rpc_and_rejects_system_fields(self):
        self.q.execute.return_value = NS(data={'created': True})
        body = {'patient_id': P, 'visit_type': 'new', 'creation_request_id': P}
        self.assertEqual(self.client.post('/api/visits', json=body).status_code, 201)
        self.assertEqual(self.db.rpc.call_args.args[1]['p_tenant_id'], T)
        for extra in [
            {'tenant_id': T},
            {'visit_date': '2020-01-01'},
            {'visit_type': 'invalid'},
            {'creation_request_id': 'bad'},
        ]:
            self.assertEqual(self.client.post('/api/visits', json=body | extra).status_code, 422)

    def test_queue_bounds_filters_and_flattening(self):
        row = {
            'id': P,
            'queue_date': '2026-12-27',
            'queue_number': 1,
            'status': 'waiting',
            'version': 1,
            'clinic_visits': {'id': P, 'clinic_patients': {'id': P}},
        }
        self.q.execute.return_value = NS(data=[row] * 26)
        r = self.client.get('/api/visits/queue?status=waiting&page=1')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()['queue']), 25)
        self.assertTrue(r.json()['has_more'])
        self.q.range.assert_called_once_with(25, 50)
        self.q.eq.assert_any_call('tenant_id', T)
        self.q.eq.assert_any_call('status', 'waiting')
        for query in ['status=bad', 'page=-1', 'page=401']:
            self.assertEqual(self.client.get('/api/visits/queue?' + query).status_code, 422)

    def test_staff_cannot_change_status(self):
        body = {'status': 'called', 'expected_version': 1}
        response = self.client.patch(f'/api/visits/queue/{P}/status', json=body)
        self.assertEqual(response.status_code, 404)
        self.db.rpc.assert_not_called()

    def test_storage_error_contract_and_no_private_details(self):
        for code, status in [
            ('PGRST202', 503),
            ('42501', 403),
            ('P0002', 404),
            ('P0003', 409),
            ('23505', 409),
            ('22023', 422),
        ]:
            self.q.execute.side_effect = APIError(
                {'code': code, 'message': 'private patient info', 'details': None, 'hint': None}
            )
            r = self.client.post(
                '/api/visits', json={'patient_id': P, 'visit_type': 'new', 'creation_request_id': P}
            )
            self.assertEqual(r.status_code, status)
            self.assertNotIn('private patient info', r.text)


if __name__ == '__main__':
    unittest.main()
