"""Diagnosis and Rx files: reading, typed entries and the doctor-only API. No Supabase."""

import base64
import io
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import openpyxl
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.core.dependencies import get_current_user
from backend.rule_files import routes
from backend.rule_files.excel import (
    NotExcel,
    add_new_rows,
    read_rules,
    set_rx_entry,
    set_symptom_entry,
)

FILES = Path(__file__).resolve().parents[1] / 'frontend' / 'doctor' / 'files'
DX, RX = (FILES / 'DDX.xlsx').read_bytes(), (FILES / 'RX.xlsx').read_bytes()
PATH = '/api/doctor/rule-files'
DOCTOR = {'role': 'doctor', 'clinic': {'id': 'clinic-a'}, 'user': {'id': 'doctor-a'}}


def upload(kind, data, name='file.xlsx'):
    return {'kind': kind, 'file_name': name, 'file_base64': base64.b64encode(data).decode()}


class Workbooks(unittest.TestCase):
    def test_built_in_files_are_correct(self):
        kind, rules, errors = read_rules(DX)
        self.assertEqual((kind, len(rules['rows']), errors), ('dx', 60, []))
        kind, rules, errors = read_rules(RX)
        self.assertEqual((kind, len(rules['rx']), errors), ('rx', 13, []))

    def test_a_typed_entry_is_added_and_can_be_changed(self):
        added = set_rx_entry(RX, 'Dry Eye Syndrome', 'Ed. One\nEd. Two', '=not a formula', '')
        _, rules, errors = read_rules(added)
        row = next(r for r in rules['rx'] if r['dx'] == 'Dry Eye Syndrome')
        self.assertEqual(
            (errors, row['rx'], row['adv']), ([], ['Ed. One', 'Ed. Two'], ['=not a formula'])
        )
        _, rules, errors = read_rules(set_rx_entry(added, 'dry eye syndrome', 'Ed. Three', '', ''))
        rows = [r for r in rules['rx'] if r['dx'].lower() == 'dry eye syndrome']
        self.assertEqual((errors, len(rows), rows[0]['rx']), ([], 1, ['Ed. Three']))

    def test_a_typed_symptom(self):
        _, rules, errors = read_rules(
            set_symptom_entry(DX, 'Glare', '', 'Cataract, Dry Eye', 'dazzle')
        )
        self.assertEqual(errors, [])
        self.assertIn({'sym': 'Glare', 'when': '', 'dx': ['Cataract', 'Dry Eye']}, rules['rows'])

    def test_upload_adds_only_new_rows(self):
        own = set_rx_entry(RX, 'Own Disease', 'Ed. Mine', '', '')
        # The second file has every old diagnosis, one of them in other capitals, and one new one.
        other = set_rx_entry(RX, 'Another Disease', 'Ed. New', '', '')
        merged, added, skipped = add_new_rows(own, other, 'rx')
        _, rules, errors = read_rules(merged)
        self.assertEqual((added, len(skipped), errors, len(rules['rx'])), (1, 13, [], 15))
        again = add_new_rows(merged, set_rx_entry(RX, 'OWN  DISEASE', 'Ed. Changed', '', ''), 'rx')
        self.assertEqual(again[1], 0)
        row = next(r for r in read_rules(again[0])[1]['rx'] if r['dx'] == 'Own Disease')
        self.assertEqual(row['rx'], ['Ed. Mine'])

    def test_first_upload_skips_repeats_inside_the_file(self):
        book = openpyxl.load_workbook(io.BytesIO(RX))
        sheet = book['Diagnosis to Rx']
        name = sheet.cell(2, 1).value
        sheet.append([name.upper(), 'Ed. Repeated'])
        written = io.BytesIO()
        book.save(written)
        merged, added, skipped = add_new_rows(None, written.getvalue(), 'rx')
        self.assertEqual(
            (added, skipped, len(read_rules(merged)[1]['rx'])), (13, [name.upper()], 13)
        )
        self.assertEqual(add_new_rows(None, DX, 'dx')[2], [])

    def test_not_a_workbook(self):
        with self.assertRaises(NotExcel):
            read_rules(b'not a workbook')


class Api(unittest.TestCase):
    def setUp(self):
        self.db = Mock()
        query = self.db.table.return_value
        for name in ('select', 'eq', 'order', 'limit'):
            getattr(query, name).return_value = query
        query.execute.return_value = NS(data=[])
        self.db.rpc.return_value.execute.return_value = NS(data=2)
        patch.object(routes.db, 'new_client', return_value=self.db).start()
        self.addCleanup(patch.stopall)
        app.dependency_overrides[get_current_user] = lambda: DOCTOR
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)

    def test_staff_refused(self):
        app.dependency_overrides[get_current_user] = lambda: DOCTOR | {'role': 'staff'}
        self.assertEqual(self.client.get(PATH).status_code, 403)
        self.assertEqual(self.client.post(PATH, json=upload('rx', RX)).status_code, 403)
        self.db.rpc.assert_not_called()

    def test_upload_and_refusals(self):
        self.assertEqual(self.client.post(PATH, json=upload('rx', RX)).status_code, 201)
        self.assertEqual(self.db.rpc.call_args.args[1]['p_tenant_id'], 'clinic-a')
        self.db.rpc.reset_mock()
        for body in (upload('dx', RX), upload('rx', b'text'), upload('rx', RX, 'file.csv')):
            self.assertEqual(self.client.post(PATH, json=body).status_code, 422)
        self.db.rpc.assert_not_called()

    def test_entry_is_saved_as_a_new_version(self):
        body = {'diagnosis': 'Dry Eye Syndrome', 'medicines': 'Ed. One'}
        response = self.client.post(f'{PATH}/rx-entry', json=body)
        self.assertEqual((response.status_code, response.json()), (201, {'version': 2}))
        saved = self.db.rpc.call_args.args[1]
        self.assertIn('Dry Eye Syndrome', [row['dx'] for row in saved['p_rules']['rx']])
        empty = self.client.post(f'{PATH}/rx-entry', json={'diagnosis': 'Dry Eye Syndrome'})
        self.assertEqual(empty.status_code, 422)


if __name__ == '__main__':
    unittest.main()
