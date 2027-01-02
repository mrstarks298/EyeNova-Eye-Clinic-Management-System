"""Turns the records read from the database into Excel (.xlsx) files."""

import base64
import io
from datetime import datetime
from zoneinfo import ZoneInfo

import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font

CLINIC_TIME = ZoneInfo('Asia/Kolkata')
MONEY = '#,##0.00'
TYPES = {'new': 'New', 'follow_up': 'Follow-up'}
GENDERS = {'male': 'Male', 'female': 'Female', 'other': 'Other'}
# The doctor's boxes, in the order of the screen: column title and database name.
NOTES = [
    ('Referred by', 'referred_by'),
    ('Chief complaints', 'chief_complaints'),
    ('Systemic illness history', 'systemic_history'),
    ('Ocular surgical history', 'ocular_history'),
    ('PVA OD', 'pva_od'),
    ('BCVA OD', 'bcva_od'),
    ('PR OD', 'pr_od'),
    ('PVA OS', 'pva_os'),
    ('BCVA OS', 'bcva_os'),
    ('PR OS', 'pr_os'),
    ('OD sphere', 'acc_od_sph'),
    ('OD cylinder', 'acc_od_cyl'),
    ('OD axis', 'acc_od_axis'),
    ('OS sphere', 'acc_os_sph'),
    ('OS cylinder', 'acc_os_cyl'),
    ('OS axis', 'acc_os_axis'),
    ('Add', 'acc_add'),
    ('Anterior segment OD', 'anterior_od'),
    ('Anterior segment OS', 'anterior_os'),
    ('Fundus OD', 'fundus_od'),
    ('Fundus OS', 'fundus_os'),
    ('Impressions', 'impressions'),
    ('Rx', 'rx'),
    ('Advice', 'advice'),
]


# A moment from the database as the clinic writes it: 31-12-2026 14:05.
def when(value):
    if not value:
        return ''
    moment = datetime.fromisoformat(value).astimezone(CLINIC_TIME)
    return moment.strftime('%d-%m-%Y %H:%M')


def day(value):
    return '-'.join(reversed(value.split('-'))) if value else ''


def patient_row(p):
    birth = day(p['date_of_birth']) or f"about {p['estimated_birth_year']}"
    return [
        p['patient_number'], p['name'], GENDERS.get(p['gender'], ''), birth, p['phone_number'],
        p['village'], p['address'], p['aadhaar_last4'], when(p['registered_at']),
    ]


def visit_row(v):
    notes = v['notes'] or {}
    start = [
        day(v['visit_date']), v['patient_number'], v['name'], TYPES.get(v['visit_type'], ''),
        v['doctor'],
    ]
    return start + [notes.get(key, '') for _, key in NOTES]


def dispensed_row(d):
    return [
        when(d['at']), d['patient_number'], d['name'], d['medicine'], d['dose'], d['quantity'],
        d['by'],
    ]


def bill_row(b):
    if b['deleted_at']:
        state = f"Deleted by {b['deleted_by']}, {when(b['deleted_at'])}: not counted"
    elif b['edits']:
        state = f"Corrected by {b['edits'][-1]['by']}, {when(b['edits'][-1]['at'])}"
    else:
        state = ''
    return [
        b['bill_number'], when(b['created_at']), b['patient_number'], b['name'],
        b['consultation'], b['procedure'], b['medicine'], b['total'], b['by'], state,
    ]


# One line for each correction: what the amounts were before it.
def correction_rows(bills):
    return [
        [
            b['bill_number'], b['patient_number'], b['name'], e['consultation'], e['procedure'],
            e['medicine'], e['total'], e['by'], when(e['at']),
        ]
        for b in bills
        for e in b['edits']
    ]


PATIENT_TITLES = [
    'Patient ID', 'Name', 'Sex', 'Date of birth', 'Mobile', 'Village', 'Address',
    'Aadhaar last 4', 'Registered',
]
VISIT_TITLES = ['Date', 'Patient ID', 'Name', 'Type', 'Doctor'] + [title for title, _ in NOTES]
DISPENSED_TITLES = ['Time', 'Patient ID', 'Name', 'Medicine', 'Dosage', 'Quantity', 'Given by']
BILL_TITLES = [
    'Bill No.', 'Billed on', 'Patient ID', 'Name', 'Consulting', 'Procedure', 'Medicine', 'Total',
    'Billed by', 'Note',
]
CORRECTION_TITLES = [
    'Bill No.', 'Patient ID', 'Name', 'Consulting before', 'Procedure before', 'Medicine before',
    'Total before', 'Corrected by', 'Corrected on',
]


def add_sheet(book, name, titles, rows):
    sheet = book.create_sheet(name)
    sheet.append(titles)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for number, values in enumerate(rows, start=2):
        for column, value in enumerate(values, start=1):
            if isinstance(value, str):
                cell = sheet.cell(number, column, ILLEGAL_CHARACTERS_RE.sub('', value))
                # Typed text stays text: "=..." must never run as a formula.
                cell.data_type = 's'
                cell.alignment = Alignment(wrap_text=True, vertical='top')
            else:
                cell = sheet.cell(number, column, value)
                if isinstance(value, float):
                    cell.number_format = MONEY
    for column, title in enumerate(titles, start=1):
        letter = openpyxl.utils.get_column_letter(column)
        sheet.column_dimensions[letter].width = max(16, len(title) + 2)
    sheet.freeze_panes = 'A2'


# Money arrives as a number or text; in Excel it must be a number that can be added.
def amounts_as_numbers(bills):
    keys = ('consultation', 'procedure', 'medicine', 'total')
    return [
        b | {k: float(b[k]) for k in keys}
        | {'edits': [e | {k: float(e[k]) for k in keys} for e in b['edits']]}
        for b in bills
    ]


# The file as {file_name, file_base64}. records holds any of the four lists.
def workbook(file_name, records):
    book = openpyxl.Workbook()
    book.remove(book.active)
    if 'patients' in records:
        add_sheet(book, 'Patients', PATIENT_TITLES, map(patient_row, records['patients']))
    if 'visits' in records:
        add_sheet(book, 'Workups', VISIT_TITLES, map(visit_row, records['visits']))
    if 'dispensed' in records:
        add_sheet(book, 'Dispensed', DISPENSED_TITLES, map(dispensed_row, records['dispensed']))
    if 'bills' in records:
        bills = amounts_as_numbers(records['bills'])
        add_sheet(book, 'Bills', BILL_TITLES, map(bill_row, bills))
        if any(b['edits'] for b in bills):
            add_sheet(book, 'Bill corrections', CORRECTION_TITLES, correction_rows(bills))
    output = io.BytesIO()
    book.save(output)
    return {'file_name': file_name, 'file_base64': base64.b64encode(output.getvalue()).decode()}
