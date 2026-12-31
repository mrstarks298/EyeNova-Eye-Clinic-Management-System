"""Checks that remembering logins and sharing connections never mixes users. No Supabase."""

import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import httpx
from fastapi import HTTPException

from backend.core import dependencies, supabase_client as db


def credentials(token):
    return dependencies.HTTPAuthorizationCredentials(scheme='Bearer', credentials=token)


# A Supabase client whose login check succeeds for the given user.
def client_for(user_id):
    client = Mock()
    client.auth.get_user.return_value = NS(user=NS(id=user_id))
    query = client.table.return_value.select.return_value.eq.return_value.eq.return_value
    query.limit.return_value.execute.return_value = NS(
        data=[{'id': user_id, 'login_id': user_id, 'full_name': user_id}]
    )
    return client


class RememberedLogin(unittest.TestCase):
    def setUp(self):
        dependencies.forget_logins()
        clinic = {'clinic': {'id': 'c'}, 'role': 'doctor', 'memberships': []}
        patch.object(dependencies, 'resolve_account_clinic', return_value=clinic).start()
        self.new_client = patch.object(dependencies.db, 'new_client').start()
        self.clock = patch.object(dependencies.time, 'monotonic', return_value=1000.0).start()
        self.addCleanup(patch.stopall)

    def check(self, token, user_id):
        self.new_client.return_value = client_for(user_id)
        return dependencies.get_current_user(credentials(token))['user']['id']

    def test_asks_again_only_after_the_time_is_over(self):
        self.assertEqual(self.check('token-a', 'anita'), 'anita')
        self.assertEqual(self.check('token-a', 'anita'), 'anita')
        self.assertEqual(self.new_client.call_count, 1)
        self.clock.return_value += dependencies.REMEMBER_SECONDS + 1
        self.check('token-a', 'anita')
        self.assertEqual(self.new_client.call_count, 2)

    def test_each_token_has_its_own_user(self):
        self.check('token-a', 'anita')
        self.check('token-b', 'ravi')
        self.assertEqual(self.check('token-a', 'someone-else'), 'anita')
        self.assertEqual(self.check('token-b', 'someone-else'), 'ravi')

    def test_failed_check_is_not_remembered(self):
        broken = client_for('anita')
        broken.auth.get_user.return_value = NS(user=None)
        self.new_client.return_value = broken
        with self.assertRaises(HTTPException):
            dependencies.get_current_user(credentials('token-a'))
        self.assertEqual(self.check('token-a', 'anita'), 'anita')

    def test_changing_the_answer_does_not_change_the_memory(self):
        self.new_client.return_value = client_for('anita')
        dependencies.get_current_user(credentials('token-a'))['role'] = 'changed'
        self.assertEqual(dependencies.get_current_user(credentials('token-a'))['role'], 'doctor')


class SharedConnections(unittest.TestCase):
    def test_each_client_sends_only_its_own_login(self):
        seen = []

        def answer(request):
            seen.append((request.headers['apikey'], request.headers['authorization']))
            return httpx.Response(200, json=[], headers={'set-cookie': 'session=private'})

        shared = httpx.Client(
            transport=httpx.MockTransport(answer), cookies=db.CONNECTIONS.cookies.jar
        )
        with patch.object(db, 'CONNECTIONS', shared):
            anita, ravi = db.new_client(db.PUBLISHABLE_KEY), db.new_client(db.PUBLISHABLE_KEY)
            admin = db.new_client(db.SECRET_KEY)
            anita.postgrest.auth('anita-token')
            ravi.postgrest.auth('ravi-token')
            for client in (anita, ravi, admin, anita):
                client.table('saas_tenants').select('id').execute()
        self.assertEqual(
            [token for _, token in seen],
            [
                'Bearer anita-token',
                'Bearer ravi-token',
                f'Bearer {db.SECRET_KEY}',
                'Bearer anita-token',
            ],
        )
        self.assertEqual(seen[0][0], db.PUBLISHABLE_KEY)
        self.assertEqual(len(shared.cookies), 0)


if __name__ == '__main__':
    unittest.main()
