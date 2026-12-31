"""Prescription paper API: doctor only, own clinic, real images only. No live Supabase."""

import base64
import os
import unittest
from io import BytesIO
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

from fastapi.testclient import TestClient
from PIL import Image

from backend.app.main import app
from backend.core.dependencies import get_current_user
from backend.prescription_paper import routes as module

CLINIC = '00000000-0000-4000-8000-000000000021'
PAPER = '00000000-0000-4000-8000-000000000041'
DOCTOR = {'user': {'id': 'doctor-id'}, 'role': 'doctor', 'clinic': {'id': CLINIC}}
PATH = '/api/clinic/paper-formats'


def picture(fmt='PNG', size=(850, 1100)):
    output = BytesIO()
    Image.new('RGB', size, 'white').save(output, format=fmt)
    return f'data:image/{fmt.lower()};base64,' + base64.b64encode(output.getvalue()).decode()


def upload(**changes):
    body = {'image_base64': picture(), 'file_name': 'rx.png', 'area_left': 5, 'area_top': 30}
    return body | {'area_width': 90, 'area_height': 60} | changes


class PaperTests(unittest.TestCase):
    def setUp(self):
        self.q = Mock()
        for name in ('select', 'eq', 'order', 'limit', 'update'):
            getattr(self.q, name).return_value = self.q
        row = {'id': PAPER, 'version': 1, 'is_current': True, 'storage_path': 'secret/path.jpg'}
        self.q.execute.return_value = NS(data=[row])
        self.db = Mock()
        self.db.table.return_value = self.q
        self.db.rpc.return_value = self.q
        self.bucket = self.db.storage.from_.return_value
        self.bucket.download.return_value = b'jpeg-bytes'
        patcher = patch.object(module.db, 'new_client', return_value=self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        app.dependency_overrides[get_current_user] = lambda: DOCTOR
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def test_staff_and_anonymous_are_refused(self):
        app.dependency_overrides[get_current_user] = lambda: DOCTOR | {'role': 'staff'}
        self.assertEqual(self.client.get(PATH).status_code, 403)
        self.assertEqual(self.client.post(PATH, json=upload()).status_code, 403)
        app.dependency_overrides.clear()
        self.assertEqual(self.client.get(PATH).status_code, 401)
        self.bucket.upload.assert_not_called()

    def test_upload_stores_clean_jpeg_in_own_clinic_folder(self):
        response = self.client.post(PATH, json=upload())
        self.assertEqual(response.status_code, 201)
        path, data, options = self.bucket.upload.call_args.args
        self.assertTrue(path.startswith(CLINIC + '/'))
        self.assertEqual(Image.open(BytesIO(data)).format, 'JPEG')
        self.assertEqual(self.db.rpc.call_args.args[1]['p_tenant_id'], CLINIC)
        self.assertNotIn('storage_path', response.json()['paper'])

    def test_bad_pictures_and_areas_are_refused(self):
        fake = 'data:image/png;base64,' + base64.b64encode(b'not a picture').decode()
        for changes in (
            {'image_base64': fake},
            {'image_base64': picture('GIF')},
            {'area_left': 50, 'area_width': 60},
            {'area_height': 5},
            {'tenant_id': 'other'},
        ):
            self.assertEqual(self.client.post(PATH, json=upload(**changes)).status_code, 422)
        self.bucket.upload.assert_not_called()

    def test_file_is_removed_when_record_fails(self):
        self.q.execute.side_effect = RuntimeError('private detail')
        response = self.client.post(PATH, json=upload())
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('private detail', response.text)
        self.bucket.remove.assert_called_once()

    def test_change_saved_paper_without_uploading(self):
        body = upload(positions={'name': {'x': 60, 'y': 30, 'w': 20, 'h': 3}})
        del body['image_base64'], body['file_name']
        self.assertEqual(self.client.put(f'{PATH}/{PAPER}', json=body).status_code, 200)
        changes = self.q.update.call_args.args[0]
        self.assertEqual(
            changes['positions'], {'name': {'x': 60.0, 'y': 30.0, 'w': 20.0, 'h': 3.0}}
        )
        self.q.eq.assert_any_call('tenant_id', CLINIC)
        self.bucket.upload.assert_not_called()
        for wrong in (
            {'phone': {'x': 1, 'y': 1, 'w': 5, 'h': 5}},
            {'name': {'x': 120, 'y': 1, 'w': 5, 'h': 5}},
        ):
            response = self.client.put(f'{PATH}/{PAPER}', json=body | {'positions': wrong})
            self.assertEqual(response.status_code, 422)
        self.q.execute.return_value = NS(data=[])
        self.assertEqual(self.client.put(f'{PATH}/{PAPER}', json=body).status_code, 404)

    def test_image_is_read_only_from_own_clinic(self):
        response = self.client.get(f'{PATH}/{PAPER}/image')
        self.assertTrue(response.json()['image_base64'].startswith('data:image/jpeg;base64,'))
        self.q.eq.assert_any_call('tenant_id', CLINIC)
        self.q.execute.return_value = NS(data=[])
        self.assertEqual(self.client.get(f'{PATH}/{PAPER}/image').status_code, 404)


if __name__ == '__main__':
    unittest.main()
