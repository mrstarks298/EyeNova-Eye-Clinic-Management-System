"""Password change, recovery code, staff reset and disable. Fake Supabase only."""

import os
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.accounts import routes as accounts
from backend.app.main import app
from backend.core import supabase_client as db
from backend.core.dependencies import get_current_user

CLINIC = '00000000-0000-4000-8000-000000000021'
STAFF = '00000000-0000-4000-8000-000000000011'
GOOD = 'Newpass123'


def signed_in(role):
    app.dependency_overrides[get_current_user] = lambda: {
        'role': role,
        'clinic': {'id': CLINIC},
        'user': {'id': 'user-1', 'login_id': 'doctor01'},
    }


class PasswordTests(unittest.TestCase):
    def setUp(self):
        self.admin = Mock()
        self.query = self.admin.table.return_value
        for name in ('select', 'eq', 'limit', 'update', 'upsert'):
            getattr(self.query, name).return_value = self.query
        self.query.execute.return_value.data = [{'id': 'membership'}]
        patcher = patch.object(db, 'new_client', return_value=self.admin)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def changed_passwords(self):
        return self.admin.auth.admin.update_user_by_id.call_args_list

    def test_doctor_resets_and_disables_own_staff_only(self):
        signed_in('doctor')
        url = f'/api/staff/{STAFF}'
        r = self.client.put(url + '/password', json={'new_password': GOOD})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.changed_passwords()[0].args, (STAFF, {'password': GOOD}))
        self.query.eq.assert_any_call('tenant_id', CLINIC)
        self.query.eq.assert_any_call('role', 'staff')
        self.assertEqual(self.client.put(url + '/active', json={'is_active': False}).status_code, 200)
        self.query.update.assert_called_with({'is_active': False})
        # Someone who is not staff of this clinic: nothing is changed.
        self.query.execute.return_value.data = []
        self.admin.auth.admin.update_user_by_id.reset_mock()
        self.query.update.reset_mock()
        self.assertEqual(self.client.put(url + '/password', json={'new_password': GOOD}).status_code, 404)
        self.assertEqual(self.client.put(url + '/active', json={'is_active': False}).status_code, 404)
        self.assertEqual(self.changed_passwords(), [])
        self.query.update.assert_not_called()

    def test_staff_cannot_manage_and_weak_passwords_are_refused(self):
        signed_in('staff')
        url = f'/api/staff/{STAFF}/password'
        self.assertEqual(self.client.put(url, json={'new_password': GOOD}).status_code, 403)
        signed_in('doctor')
        for weak in ('short1', 'onlyletters', '12345678'):
            self.assertEqual(self.client.put(url, json={'new_password': weak}).status_code, 422, weak)
        self.assertEqual(self.changed_passwords(), [])

    def test_own_password_needs_the_current_one(self):
        signed_in('staff')
        body = {'current_password': 'Oldpass123', 'new_password': GOOD}
        with patch.object(accounts, 'find_login', return_value=({'id': 'user-1'}, 'a@b')):
            wrong = HTTPException(401, 'Invalid user ID or password.')
            with patch.object(accounts, 'check_password', side_effect=wrong):
                r = self.client.post('/api/account/password', json=body)
            # Not 401: the screen would sign the person out.
            self.assertEqual(r.status_code, 422)
            self.assertEqual(self.changed_passwords(), [])
            with patch.object(accounts, 'check_password'):
                self.assertEqual(self.client.post('/api/account/password', json=body).status_code, 200)
                r = self.client.post('/api/account/recovery-code', json={'current_password': 'x'})
                self.assertEqual(r.status_code, 403)  # the recovery code is for the doctor
        self.assertEqual(self.changed_passwords()[0].args, ('user-1', {'password': GOOD}))

    def test_recovery_code_is_stored_as_a_hash(self):
        signed_in('doctor')
        with patch.object(accounts, 'confirm_password'):
            code = self.client.post(
                '/api/account/recovery-code', json={'current_password': 'x'}
            ).json()['recovery_code']
        self.assertRegex(code, r'^[A-Z2-9]{4}(-[A-Z2-9]{4}){3}$')
        stored = self.query.upsert.call_args.args[0]
        self.assertEqual(stored['code_hash'], accounts.code_hash(code.lower().replace('-', ' ')))
        self.assertNotIn(code.replace('-', ''), str(stored))

    def test_forgot_password_works_only_with_the_right_code(self):
        profile = {'id': 'user-1', 'is_active': True,
                   'auth_memberships': [{'role': 'doctor', 'is_active': True}]}
        saved = {'code_hash': accounts.code_hash('AAAA-BBBB-CCCC-DDDD')}
        body = {'login_id': 'doctor01', 'recovery_code': 'aaaabbbbccccdddd', 'new_password': GOOD}
        self.query.execute.side_effect = [Mock(data=[profile]), Mock(data=[saved]), Mock(data=[])]
        r = self.client.post('/api/auth/forgot', json=body)
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(r.json()['recovery_code'], 'AAAA-BBBB-CCCC-DDDD')
        self.assertEqual(self.changed_passwords()[0].args, ('user-1', {'password': GOOD}))
        self.admin.auth.admin.update_user_by_id.reset_mock()
        staff = profile | {'auth_memberships': [{'role': 'staff', 'is_active': True}]}
        answers = set()
        for rows, code in (
            ([[profile], [saved]], 'WRONG'),
            ([[]], 'AAAABBBBCCCCDDDD'),  # no such User ID
            ([[staff]], 'AAAABBBBCCCCDDDD'),
            ([[profile | {'is_active': False}]], 'AAAABBBBCCCCDDDD'),
            ([[profile], []], 'AAAABBBBCCCCDDDD'),  # no code made yet
        ):
            self.query.execute.side_effect = [Mock(data=data) for data in rows]
            r = self.client.post('/api/auth/forgot', json=body | {'recovery_code': code})
            answers.add((r.status_code, r.json()['detail']))
        # The same answer every time, so that nothing is learned from it.
        self.assertEqual(answers, {(422, 'The User ID or recovery code is not correct.')})
        self.assertEqual(self.changed_passwords(), [])


if __name__ == '__main__':
    unittest.main()
