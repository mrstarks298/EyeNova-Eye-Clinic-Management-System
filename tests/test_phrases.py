"""Phrase buttons: doctor only, known boxes, own clinic. Fake database."""

import os
import unittest
from unittest.mock import Mock

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.core.dependencies import get_current_user, get_doctor_context

CLINIC = '00000000-0000-4000-8000-000000000021'
PATH = '/api/doctor/phrases'


class PhraseTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.rpc.return_value.execute.return_value.data = {}
        app.dependency_overrides[get_doctor_context] = lambda: {
            'client': self.db,
            'tenant_id': CLINIC,
        }
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def test_save_and_reset(self):
        self.assertEqual(self.client.get(PATH).json(), {'phrases': {}})
        self.assertEqual(self.client.put(PATH + '/rx', json={'items': [' Ed. Alpha ']}).status_code, 200)
        name, params = self.db.rpc.call_args.args
        self.assertEqual(
            (name, params),
            ('clinic_save_phrases', {'p_tenant_id': CLINIC, 'p_field': 'rx', 'p_items': ['Ed. Alpha']}),
        )
        self.client.put(PATH + '/rx', json={'items': None})
        self.assertIsNone(self.db.rpc.call_args.args[1]['p_items'])

    def test_wrong_lists_and_staff_refused(self):
        for url, body in (
            (PATH + '/advice', {'items': []}),
            (PATH + '/rx', {'items': ['']}),
            (PATH + '/rx', {'items': ['a' * 201]}),
            (PATH + '/rx', {}),
        ):
            self.assertEqual(self.client.put(url, json=body).status_code, 422, body)
        app.dependency_overrides.clear()
        app.dependency_overrides[get_current_user] = lambda: {'role': 'staff', 'clinic': {'id': CLINIC}}
        self.assertEqual(
            self.client.get(PATH, headers={'Authorization': 'Bearer x'}).status_code, 403
        )
        self.db.rpc.assert_not_called()


if __name__ == '__main__':
    unittest.main()
