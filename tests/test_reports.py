"""Reports, history and backup: who may read what, and what goes into the Excel files."""

import base64
import io
import os
import unittest
from unittest.mock import Mock

os.environ.setdefault('SUPABASE_URL', 'https://example.supabase.co')
os.environ.setdefault('SUPABASE_PUBLISHABLE_KEY', 'placeholder')
os.environ.setdefault('SUPABASE_SECRET_KEY', 'placeholder')

import openpyxl
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.core.dependencies import get_current_user, get_doctor_context, get_staff_context

CLINIC = '00000000-0000-4000-8000-000000000021'
PATIENT = '00000000-0000-4000-8000-000000000031'
AT = '2026-12-31T08:30:00+00:00'
RECORDS = {
    'patients': [
        {
            'patient_number': 'P-1', 'name': '=1+1', 'gender': 'female', 'date_of_birth': None,
            'estimated_birth_year': 1980, 'phone_number': '9000000001', 'village': 'Gondia',
            'address': None, 'aadhaar_last4': None, 'registered_at': AT,
        }
    ],
    'visits': [
        {
            'visit_date': '2026-12-31', 'visit_type': 'new', 'patient_number': 'P-1',
            'name': 'Asha', 'doctor': 'Dr A', 'notes': None,
        }
    ],
    'dispensed': [
        {
            'at': AT, 'patient_number': 'P-1', 'name': 'Asha', 'medicine': 'Ed. Alpha\x01',
            'dose': 'BD', 'quantity': 2, 'by': 'Staff',
        }
    ],
    'bills': [
        {
            'bill_number': 'BILL-1', 'created_at': AT, 'patient_number': 'P-1', 'name': 'Asha',
            'consultation': 300, 'procedure': 0, 'medicine': 50.5, 'total': 350.5, 'by': 'Staff',
            'deleted_at': None, 'deleted_by': None,
            'edits': [
                {'consultation': 500, 'procedure': 0, 'medicine': 50.5, 'total': 550.5,
                 'by': 'Staff', 'at': AT}
            ],
        }
    ],
}


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        self.db.rpc.return_value.execute.return_value.data = RECORDS
        context = {'client': self.db, 'tenant_id': CLINIC}
        app.dependency_overrides[get_staff_context] = lambda: context
        app.dependency_overrides[get_doctor_context] = lambda: context
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def book(self, url):
        answer = self.client.get(url)
        self.assertEqual(answer.status_code, 200, url)
        data = base64.b64decode(answer.json()['file_base64'])
        return answer.json()['file_name'], openpyxl.load_workbook(io.BytesIO(data))

    def test_excel_keeps_typed_text_as_text(self):
        name, book = self.book('/api/records/excel?scope=all')
        self.assertTrue(name.startswith('all_patients_'))
        self.assertEqual(
            book.sheetnames, ['Patients', 'Workups', 'Dispensed', 'Bills', 'Bill corrections']
        )
        cell = book['Patients']['B2']
        self.assertEqual((cell.value, cell.data_type), ('=1+1', 's'))
        # Times are the clinic's, and money can be added up.
        self.assertEqual(book['Bills']['B2'].value, '31-12-2026 14:00')
        self.assertEqual(book['Bills']['H2'].value, 350.5)
        self.assertEqual(book['Bill corrections']['G2'].value, 550.5)
        self.assertEqual(book['Dispensed']['D2'].value, 'Ed. Alpha')

    def test_periods_asked_from_the_database(self):
        for scope, first, last in (
            ('day', '2026-12-30', '2026-12-30'),
            ('till', None, '2026-12-30'),
            ('all', None, None),
        ):
            self.book(f'/api/records/excel?scope={scope}&day=2026-12-30')
            name, params = self.db.rpc.call_args.args
            self.assertEqual((name, params['p_from'], params['p_to']), ('clinic_records', first, last))

    def test_staff_day_report_has_only_the_asked_sheet(self):
        _, book = self.book('/api/reports/day/excel?kind=bills&day=2026-12-31')
        self.assertEqual(book.sheetnames, ['Bills', 'Bill corrections'])
        self.assertEqual(self.db.rpc.call_args.args[0], 'clinic_daily_report')

    def test_each_role_reads_only_its_own(self):
        app.dependency_overrides.clear()
        self.assertEqual(self.client.get('/api/records/backup').status_code, 401)
        for role, url in (
            ('staff', '/api/records/backup'),
            ('staff', f'/api/records/patients/{PATIENT}'),
            ('doctor', '/api/reports/day'),
        ):
            app.dependency_overrides[get_current_user] = lambda role=role: {
                'role': role,
                'clinic': {'id': CLINIC},
            }
            self.assertEqual(
                self.client.get(url, headers={'Authorization': 'Bearer x'}).status_code, 403, url
            )


if __name__ == '__main__':
    unittest.main()
