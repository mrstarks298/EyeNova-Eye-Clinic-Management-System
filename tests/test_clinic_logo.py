"""Clinic logo validation/storage tests. No live Supabase operations."""

import asyncio
import base64
from io import BytesIO
import unittest
from unittest.mock import AsyncMock, Mock
from types import SimpleNamespace as NS

from PIL import Image
from fastapi import HTTPException, Request, Response
from test_accounts import DOCTOR, TENANT, query
from backend.clinic import routes as module
from backend.core import supabase_client as db


def image_url(fmt='PNG', size=(40, 30), color=(30, 100, 160, 90)):
    image = Image.new('RGBA', size, color)
    if fmt == 'JPEG':
        image = image.convert('RGB')
    out = BytesIO()
    image.save(out, format=fmt)
    mime = {'PNG': 'png', 'JPEG': 'jpeg', 'WEBP': 'webp', 'GIF': 'gif'}[fmt]
    return f'data:image/{mime};base64,' + base64.b64encode(out.getvalue()).decode()


def upload_request(chunks, extra_headers=()):
    iterator = iter(chunks)

    async def receive():
        chunk = next(iterator, None)
        return {'type': 'http.request', 'body': chunk or b'', 'more_body': chunk is not None}

    return Request(
        {
            'type': 'http',
            'method': 'PUT',
            'path': '/api/clinic/logo',
            'headers': [(b'content-type', b'application/json'), *extra_headers],
        },
        receive,
    )


class ClinicLogoTests(unittest.TestCase):
    def test_normalizes_allowed_formats_and_caps_size(self):
        for fmt in ('PNG', 'JPEG', 'WEBP'):
            value = module.normalize_clinic_logo(image_url(fmt, (1200, 600)))
            self.assertTrue(value.startswith(module.LOGO_PREFIX))
            raw = base64.b64decode(value.split(',')[1])
            self.assertLessEqual(len(raw), 256 * 1024)
            self.assertLessEqual(len(value), module.MAX_LOGO_STORED_CHARS)
            with Image.open(BytesIO(raw)) as image:
                self.assertEqual(image.format, 'WEBP')
                self.assertEqual(image.size, (512, 256))

    def test_preserves_transparency(self):
        value = module.normalize_clinic_logo(image_url())
        with Image.open(BytesIO(base64.b64decode(value.split(',')[1]))) as image:
            self.assertIn('A', image.getbands())
            self.assertEqual(image.getpixel((0, 0))[3], 90)

    def test_rejects_oversize_bytes_and_encoding(self):
        encoded = base64.b64encode(b'x' * (1024 * 1024 + 1)).decode()
        for value in (
            f'data:image/png;base64,{encoded}',
            'data:image/png;base64,' + 'A' * 1_398_108,
        ):
            with self.assertRaises(HTTPException) as caught:
                module.normalize_clinic_logo(value)
            self.assertEqual(caught.exception.status_code, 413)

    def test_rejects_invalid_unsupported_or_mismatched_content(self):
        for value in (
            'data:image/svg+xml;base64,PHN2Zz4=',
            'data:image/png;base64,not-valid!',
            'data:image/png;base64,aGVsbG8=',
            image_url('GIF'),
            image_url().replace('image/png', 'image/jpeg'),
        ):
            with self.assertRaises(HTTPException) as caught:
                module.normalize_clinic_logo(value)
            self.assertEqual(caught.exception.status_code, 422)

    def test_rejects_excessive_dimensions(self):
        with self.assertRaises(HTTPException) as caught:
            module.normalize_clinic_logo(image_url(size=(2100, 2100)))
        self.assertEqual(caught.exception.status_code, 422)

    def test_rejects_animated_images(self):
        out = BytesIO()
        first = Image.new('RGB', (20, 20), 'red')
        first.save(
            out,
            format='WEBP',
            save_all=True,
            append_images=[Image.new('RGB', (20, 20), 'blue')],
            duration=100,
            loop=0,
        )
        with self.assertRaises(HTTPException) as caught:
            module.normalize_clinic_logo(
                'data:image/webp;base64,' + base64.b64encode(out.getvalue()).decode()
            )
        self.assertEqual(caught.exception.status_code, 422)

    def test_staff_cannot_save_or_read_upload_body(self):
        actor = {'role': 'staff', 'clinic': {'id': TENANT}}
        with self.assertRaises(HTTPException) as caught:
            module.save_clinic_logo(actor, image_url())
        self.assertEqual(caught.exception.status_code, 403)
        request = Mock()
        with self.assertRaises(HTTPException) as caught:
            asyncio.run(module.upload_clinic_logo(request, Response(), actor))
        self.assertEqual(caught.exception.status_code, 403)
        request.stream.assert_not_called()

    def test_request_limit_with_and_without_content_length(self):
        for request in (
            upload_request([], [(b'content-length', b'2000000')]),
            upload_request([b'x' * 800000, b'x' * 800000]),
        ):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(module.upload_clinic_logo(request, Response(), DOCTOR))
            self.assertEqual(caught.exception.status_code, 413)

    def test_rejects_caller_tenant_override_and_bad_json(self):
        for body in (b'{"logo_base64":"data:invalid", "tenant_id":"other"}', b'invalid'):
            with self.assertRaises(HTTPException) as caught:
                asyncio.run(module.upload_clinic_logo(upload_request([body]), Response(), DOCTOR))
            self.assertEqual(caught.exception.status_code, 422)

    def test_json_upload_dispatches_only_validated_value(self):
        original = module.run_in_threadpool
        module.run_in_threadpool = AsyncMock(return_value={'logo_base64': 'saved'})
        try:
            result = asyncio.run(
                module.upload_clinic_logo(
                    upload_request([b'{"logo_base64":"example"}']), Response(), DOCTOR
                )
            )
            self.assertEqual(result, {'logo_base64': 'saved'})
            module.run_in_threadpool.assert_awaited_once_with(
                module.save_clinic_logo, DOCTOR, 'example'
            )
        finally:
            module.run_in_threadpool = original

    def test_save_and_staff_read_are_scoped_to_their_own_clinic(self):
        original = db.new_client
        q = query([{'logo_base64': None}])
        db.new_client = Mock(return_value=NS(table=Mock(return_value=q)))
        try:
            saved = module.save_clinic_logo(DOCTOR, image_url())
            self.assertTrue(saved['logo_base64'].startswith(module.LOGO_PREFIX))
            q.eq.assert_any_call('id', TENANT)
            self.assertEqual(q.update.call_args.args[0]['logo_base64'], saved['logo_base64'])
            q.execute.return_value = NS(data=[saved])
            response = Response()
            result = module.get_clinic_logo(response, {'role': 'staff', 'clinic': {'id': TENANT}})
            self.assertEqual(result, saved)
            self.assertEqual(response.headers['cache-control'], 'no-store')
        finally:
            db.new_client = original

    def test_missing_migration_returns_actionable_error(self):
        exc = module.DatabaseAPIError(
            {'code': '42703', 'message': 'private database detail', 'details': None, 'hint': None}
        )
        error = module.logo_database_error(exc)
        self.assertEqual(error.status_code, 503)
        self.assertIn('migration', error.detail)
        self.assertNotIn('private database detail', error.detail)


if __name__ == '__main__':
    unittest.main()
