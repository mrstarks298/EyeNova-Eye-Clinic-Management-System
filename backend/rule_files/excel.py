"""Reads the diagnosis file and the Rx file. The rules and messages follow the source design.

read_rules(data) returns (kind, rules, errors): kind is 'dx' or 'rx'; rules is what the
diagnosis panel uses; errors lists what must be corrected, with sheet and row numbers.
"""

import io
import re
import zipfile

import openpyxl

MOST_ROWS = 5000
# A workbook is a zip file: this limits what it may unpack to.
MOST_UNPACKED_BYTES = 30_000_000


class NotExcel(ValueError):
    """The upload is not a readable .xlsx workbook."""


# Every sheet as rows of trimmed text.
def read_sheets(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MOST_UNPACKED_BYTES:
                raise NotExcel('The file is too large.')
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = {}
        for sheet in book:
            rows = []
            for row in sheet.iter_rows(values_only=True):
                if len(rows) > MOST_ROWS:
                    raise NotExcel(f'A sheet has more than {MOST_ROWS} rows.')
                rows.append([text_of(value) for value in row])
            sheets[sheet.title] = rows
        return sheets
    except NotExcel:
        raise
    except Exception:
        raise NotExcel('This is not an Excel (.xlsx) file.') from None


def text_of(value):
    if value is None:
        return ''
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def cell(row, index):
    return row[index] if index < len(row) else ''


# Text used to compare two names.
def key_of(text):
    return re.sub(r'\s+', ' ', re.sub('[“”"]', '', text.lower())).strip()


# Splits "A, B (c, d), E" at the commas that are not inside brackets.
def split_names(text):
    names, depth, current = [], 0, ''
    for char in text:
        depth += char == '('
        depth = max(0, depth - (char == ')'))
        if char == ',' and depth == 0:
            names.append(current)
            current = ''
        else:
            current += char
    return [name.strip() for name in [*names, current] if name.strip()]


def without_repeats(names):
    seen = {}
    for name in names:
        seen.setdefault(key_of(name), name)
    return list(seen.values())


# The lines of one cell. A semicolon separates medicines only when the cell has one line.
def lines_of(text):
    parts = text.split('\n') if '\n' in text else text.split(';')
    return [part.strip() for part in parts if part.strip()]


# Data rows with their row number in Excel; empty rows are skipped.
def data_rows(rows):
    return [(number, row) for number, row in enumerate(rows[1:], start=2) if any(row)]


def read_rx(name, rows):
    result, errors, seen = [], [], set()
    for number, row in data_rows(rows):
        diagnosis, rx, advice = cell(row, 0), lines_of(cell(row, 1)), lines_of(cell(row, 2))
        review = cell(row, 3)
        where = f'Sheet "{name}", row {number}'
        if not diagnosis:
            if rx or advice or review:
                errors.append(
                    f'{where}: medicines or advice are written '
                    'but the diagnosis (column A) is empty.'
                )
            continue
        if not (rx or advice or review):
            continue
        if key_of(diagnosis) in seen:
            continue
        seen.add(key_of(diagnosis))
        result.append({'dx': diagnosis, 'rx': rx, 'adv': advice, 'review': review})
    return {'rx': result}, errors


def read_symptoms(rows, errors):
    complaints, result, seen = {}, [], set()
    for number, row in data_rows(rows):
        symptom, when = cell(row, 0), cell(row, 1)
        names, also = split_names(cell(row, 2)), cell(row, 3)
        where = f'Sheet "Symptoms and ailments", row {number}'
        if not symptom:
            errors.append(f'{where}: the symptom is empty.')
            continue
        if not names:
            errors.append(f'{where} ({symptom}): no ailments are listed.')
            continue
        key = (key_of(symptom), key_of(when))
        if key in seen:
            continue
        seen.add(key)
        result.append({'sym': symptom, 'when': when, 'dx': without_repeats(names)})
        complaint = complaints.setdefault(key_of(symptom), {'name': symptom, 'syn': []})
        if also:
            complaint['syn'].append(also)
    return [{'name': c['name'], 'syn': ', '.join(c['syn'])} for c in complaints.values()], result


def read_factors(rows, errors):
    result, seen = [], set()
    for number, row in data_rows(rows):
        name, words = cell(row, 0), cell(row, 1)
        names, add = split_names(cell(row, 2)), cell(row, 3).upper()
        where = f'Sheet "Illness and risk factors", row {number}'
        if not name:
            errors.append(f'{where}: the illness / risk factor name is empty.')
            continue
        if not words:
            errors.append(f'{where} ({name}): the words to look for are empty.')
        if not names:
            errors.append(f'{where} ({name}): no ailments are listed.')
        if add not in ('', 'Y', 'N'):
            errors.append(
                f'{where} ({name}): the last column must be Y, N or empty (found "{cell(row, 3)}").'
            )
        if key_of(name) in seen:
            continue
        seen.add(key_of(name))
        result.append(
            {'name': name, 'kw': words, 'dx': without_repeats(names), 'add': int(add == 'Y')}
        )
    return result


def find_sheet(sheets, word):
    return next((name for name in sheets if word in name.lower()), None)


def read_rules(data):
    sheets = read_sheets(data)
    rx_name = next((n for n in sheets if re.search('rx|treatment|medicine', n, re.I)), None)
    if rx_name and not find_sheet(sheets, 'symptom'):
        rules, errors = read_rx(rx_name, sheets[rx_name])
        return 'rx', rules, errors
    symptoms, illness = find_sheet(sheets, 'symptom'), find_sheet(sheets, 'illness')
    errors = []
    if not symptoms:
        errors.append('The sheet "Symptoms and ailments" is missing from the file.')
    if not illness:
        errors.append('The sheet "Illness and risk factors" is missing from the file.')
    if errors:
        return 'dx', None, errors
    complaints, rows = read_symptoms(sheets[symptoms], errors)
    factors = read_factors(sheets[illness], errors)
    if not rows and not errors:
        errors.append('The sheet "Symptoms and ailments" has no rows.')
    return 'dx', {'c': complaints, 'rows': rows, 'f': factors}, errors


# ---------- Adding or changing one entry, typed on screen ----------
# The entry is written into the workbook itself, so that a download always has everything.


def write_row(sheet, number, values):
    for column, value in enumerate(values, start=1):
        written = sheet.cell(row=number, column=column, value=value or None)
        # Text starting with "=" stays text; it must not become an Excel formula.
        if value:
            written.data_type = 's'


# The first row whose first columns name the same thing, or the row after the last one used.
def row_for(sheet, *names):
    last = 1
    for row in sheet.iter_rows(min_row=2):
        values = [text_of(c.value) for c in row]
        if not any(values):
            continue
        last = row[0].row
        if all(key_of(cell(values, i)) == key_of(name) for i, name in enumerate(names)):
            return row[0].row
    return last + 1


# Returns the workbook with this entry in it.
def change_workbook(data, choose_sheet, names, values):
    book = openpyxl.load_workbook(io.BytesIO(data))
    sheet = book[choose_sheet(book.sheetnames)]
    write_row(sheet, row_for(sheet, *names), values)
    result = io.BytesIO()
    book.save(result)
    return result.getvalue()


# One diagnosis of the Rx file: its medicines, advice and review time.
def set_rx_entry(data, diagnosis, medicines, advice, review):
    def rx_sheet(names):
        return next(n for n in names if re.search('rx|treatment|medicine', n, re.I))

    return change_workbook(data, rx_sheet, [diagnosis], [diagnosis, medicines, advice, review])


# One row of the diagnosis file: a symptom (and which kind) with its possible diagnoses.
def set_symptom_entry(data, symptom, when, diagnoses, also):
    def symptom_sheet(names):
        return next(n for n in names if 'symptom' in n.lower())

    return change_workbook(data, symptom_sheet, [symptom, when], [symptom, when, diagnoses, also])


# ---------- Uploading: only the rows that are new are added ----------
# For each kind of file: a word in the sheet's name, and how many first columns name a row.
ROW_NAMES = {'rx': [('rx|treatment|medicine', 1)], 'dx': [('symptom', 2), ('illness', 1)]}


def sheet_named(names, words):
    return next(name for name in names if re.search(words, name, re.I))


# Adds the uploaded rows to the clinic's file (current; None on the first upload).
# A row whose name is already there, ignoring capital letters, is skipped.
# Returns the new workbook, how many rows were added and the names that were skipped.
def add_new_rows(current, uploaded, kind):
    source = read_sheets(uploaded)
    book = openpyxl.load_workbook(io.BytesIO(current or uploaded))
    added, skipped = 0, []
    for words, columns in ROW_NAMES[kind]:
        target = book[sheet_named(book.sheetnames, words)]
        if current is None:
            # The first upload keeps its own layout; its rows are written again without repeats.
            target.delete_rows(2, target.max_row)
        present, last = set(), 1
        for row in target.iter_rows(min_row=2):
            values = [text_of(c.value) for c in row]
            if any(values):
                last = row[0].row
                # An Rx row with only a name has no medicines yet, so it does not count.
                if kind != 'rx' or any(values[1:4]):
                    present.add(tuple(key_of(cell(values, i)) for i in range(columns)))
        for _, row in data_rows(source[sheet_named(source, words)]):
            if kind == 'rx' and not any(row[1:4]):
                continue
            key = tuple(key_of(cell(row, i)) for i in range(columns))
            if key in present:
                skipped.append(' · '.join(value for value in row[:columns] if value))
                continue
            present.add(key)
            last, added = last + 1, added + 1
            write_row(target, last, [cell(row, i) for i in range(4)])
    result = io.BytesIO()
    book.save(result)
    return result.getvalue(), added, skipped
