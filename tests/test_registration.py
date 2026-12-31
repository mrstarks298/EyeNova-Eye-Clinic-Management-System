"""Registration provisioning, permissions and failure recovery; no remote database writes."""

import os

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError
from postgrest.exceptions import APIError
from backend.registration import routes as module
from backend.main import app

PAYLOAD = dict(
    full_name='Dr Example',
    clinic_name='Test Clinic',
    clinic_address='Test Road',
    clinic_phone_number='+91 98765 43210',
    login_id='doctor_example',
    password='Example123',
)
USER = 'a54db321-bdab-4c3c-8469-df01316b889d'


def fake_admin(fail_table=None):
    admin = Mock()
    queries = {}
    inserts = []

    def table(name):
        q = Mock()
        q.select.return_value = q
        q.eq.return_value = q
        q.limit.return_value = q
        q.delete.return_value = q
        q.update.return_value = q

        def insert(data):
            inserts.append((name, data))
            if name == fail_table:
                raise RuntimeError('failure after previous inserts')
            return q

        q.insert.side_effect = insert
        q.execute.return_value = NS(data=[])
        queries.setdefault(name, []).append(q)
        return q

    admin.table.side_effect = table
    admin.auth.admin.create_user.return_value = NS(user=NS(id=USER))
    return admin, queries, inserts


class RegistrationTests(unittest.TestCase):
    def test_success_owns_new_clinic_and_doctor_role_no_password_response(self):
        admin, queries, inserts = fake_admin()
        with patch.object(module.db, 'new_client', return_value=admin):
            result = module.register_doctor(module.RegistrationRequest(**PAYLOAD))
        self.assertEqual(
            [x[0] for x in inserts], ['saas_tenants', 'auth_users', 'auth_memberships']
        )
        clinic, profile, membership = [x[1] for x in inserts]
        self.assertEqual(membership['tenant_id'], clinic['id'])
        self.assertEqual(membership['user_id'], USER)
        self.assertEqual(membership['role'], 'doctor')
        self.assertEqual(profile['id'], USER)
        self.assertTrue(clinic['tenant_slug'].startswith('clinic_'))
        self.assertNotIn(PAYLOAD['password'], str(result))
        self.assertNotIn('password', str(inserts))
        self.assertEqual(result['role'], 'doctor')
        admin.auth.admin.delete_user.assert_not_called()

    def test_each_insert_failure_cleans_only_new_auth_and_clinic(self):
        for name in ['saas_tenants', 'auth_users', 'auth_memberships']:
            admin, queries, inserts = fake_admin(name)
            with (
                patch.object(module.db, 'new_client', return_value=admin),
                self.assertRaises(HTTPException) as caught,
            ):
                module.register_doctor(module.RegistrationRequest(**PAYLOAD))
            self.assertEqual(caught.exception.status_code, 503)
            admin.auth.admin.delete_user.assert_called_once_with(USER)
            self.assertTrue(any(q.delete.called for q in queries['saas_tenants']))

    def test_duplicate_does_not_create_or_delete_auth(self):
        admin, _, _ = fake_admin()
        original = admin.table.side_effect

        def table(name):
            q = original(name)
            if name == 'auth_users':
                q.execute.return_value = NS(data=[{'id': 'existing'}])
            return q

        admin.table.side_effect = table
        with (
            patch.object(module.db, 'new_client', return_value=admin),
            self.assertRaises(HTTPException) as caught,
        ):
            module.register_doctor(module.RegistrationRequest(**PAYLOAD))
        self.assertEqual(caught.exception.status_code, 409)
        admin.auth.admin.create_user.assert_not_called()
        admin.auth.admin.delete_user.assert_not_called()

    def test_missing_migration_stops_before_auth_provisioning(self):
        admin, _, _ = fake_admin()
        admin.table.side_effect = APIError(
            {'code': '42703', 'message': 'missing address', 'details': None, 'hint': None}
        )
        with (
            patch.object(module.db, 'new_client', return_value=admin),
            self.assertRaises(HTTPException) as caught,
        ):
            module.register_doctor(module.RegistrationRequest(**PAYLOAD))
        self.assertEqual(caught.exception.status_code, 503)
        self.assertIn('003', caught.exception.detail)
        admin.auth.admin.create_user.assert_not_called()

    def test_bad_logo_creates_no_records(self):
        with patch.object(module.db, 'new_client') as factory, self.assertRaises(HTTPException):
            module.register_doctor(
                module.RegistrationRequest(**PAYLOAD, logo_base64='data:image/png;base64,bad')
            )
        factory.assert_not_called()

    def test_forbids_role_tenant_and_weak_or_invalid_input(self):
        for extra in (
            {'role': 'staff'},
            {'tenant_id': 'existing'},
            {'clinic_name': '  '},
            {'password': 'lettersOnly'},
            {'login_id': 'a'},
            {'clinic_phone_number': '<script>'},
        ):
            with self.assertRaises(ValidationError):
                module.RegistrationRequest(**(PAYLOAD | extra))
        body = module.RegistrationRequest(**(PAYLOAD | {'login_id': ' Doctor_EXAMPLE '}))
        self.assertEqual(body.login_id, 'doctor_example')

    def test_cleanup_failure_deactivates_only_generated_records(self):
        admin, queries, _ = fake_admin()
        admin.auth.admin.delete_user.side_effect = RuntimeError('offline')
        module.cleanup_registration(admin, USER, 'new-clinic')
        for name, uid in [('auth_users', USER), ('saas_tenants', 'new-clinic')]:
            q = queries[name][0]
            q.update.assert_called_with({'is_active': False})
            q.eq.assert_called_with('id', uid)
        self.assertFalse(any(q.delete.called for q in queries['saas_tenants']))

    def test_public_route_limits_and_no_credential_echo(self):
        client = TestClient(app)
        with patch.object(module, 'register_doctor', return_value={'message': 'Created'}) as create:
            r = client.post('/api/auth/register', json=PAYLOAD)
            self.assertEqual(r.status_code, 201)
            self.assertEqual(r.headers['cache-control'], 'no-store')
            create.assert_called_once()
        for data, code in [(b'x' * 1_450_001, 413), (b'{', 422)]:
            r = client.post(
                '/api/auth/register', content=data, headers={'content-type': 'application/json'}
            )
            self.assertEqual(r.status_code, code)
        r = client.post('/api/auth/register', json=PAYLOAD | {'password': 'sensitive_weak'})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn('sensitive_weak', r.text)
        self.assertEqual(client.post('/api/auth/register', data=PAYLOAD).status_code, 415)


if __name__ == '__main__':
    unittest.main()
