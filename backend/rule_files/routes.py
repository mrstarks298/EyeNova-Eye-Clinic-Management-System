"""Doctor only: the clinic's diagnosis file and Rx file, with their earlier versions."""

import base64
import binascii
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, Field

from ..core import supabase_client as db
from ..core.dependencies import get_current_user, require_clinic_doctor
from .excel import NotExcel, add_new_rows, read_rules, set_rx_entry, set_symptom_entry

router = APIRouter(prefix='/api/doctor/rule-files', tags=['Diagnosis and Rx files'])

TABLE = 'clinic_rule_files'
# The starter files, used until a clinic has its own.
BUILT_IN = Path(__file__).resolve().parents[2] / 'frontend' / 'doctor' / 'files'
FILE_NAMES = {'dx': 'DDX.xlsx', 'rx': 'RX.xlsx'}
# What the list shows; the workbook and its rows are sent only when asked for.
LISTED = 'id,kind,version,file_name,is_current,created_at'
# A 2 MB file is about 2.7 million characters of base64.
MOST_FILE_BYTES = 2_000_000
# Errors shown at once; the rest are counted.
SHOWN_ERRORS = 15


class Upload(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['dx', 'rx']
    file_name: str = Field(min_length=1, max_length=200)
    file_base64: str = Field(min_length=1, max_length=2_800_000)


# id None means the built-in file.
class Choice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['dx', 'rx']
    id: UUID | None


# One diagnosis with its medicines and advice, one on each line.
class RxEntry(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    diagnosis: str = Field(min_length=2, max_length=200)
    medicines: str = Field(default='', max_length=4000)
    advice: str = Field(default='', max_length=4000)
    review: str = Field(default='', max_length=200)


# One symptom with its possible diagnoses, separated by commas.
class SymptomEntry(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    symptom: str = Field(min_length=2, max_length=200)
    when: str = Field(default='', max_length=200)
    diagnoses: str = Field(min_length=2, max_length=2000)
    also: str = Field(default='', max_length=500)


def storage_error(exc):
    if isinstance(exc, APIError):
        if exc.code == 'P0002':
            return HTTPException(404, 'That file was not found in your clinic.')
        if exc.code in ('42P01', 'PGRST202', 'PGRST205'):
            return HTTPException(503, 'File storage is not ready. Apply SQL migration 018.')
    return HTTPException(503, 'File storage is unavailable. Please try again.')


# The clinic of the signed-in doctor; also stops the browser keeping the answer.
def doctor_clinic(response: Response, current_user: dict = Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    return {'tenant_id': require_clinic_doctor(current_user), 'user_id': current_user['user']['id']}


# Rows of this clinic only.
def query(clinic, columns):
    table = db.new_client(db.SECRET_KEY).table(TABLE)
    return table.select(columns).eq('tenant_id', clinic['tenant_id'])


# GET: all versions, and the rows of the files in use (None = built-in).
@router.get('')
def list_files(clinic: dict = Depends(doctor_clinic)):
    try:
        files = query(clinic, LISTED).order('version', desc=True).limit(100).execute().data
        used = query(clinic, 'kind,rules').eq('is_current', True).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    current = {row['kind']: row['rules'] for row in used}
    return {'files': files, 'current': {'dx': current.get('dx'), 'rx': current.get('rx')}}


# Checks an uploaded workbook and returns its bytes and rows.
def check(upload):
    if not upload.file_name.lower().endswith('.xlsx'):
        raise HTTPException(422, 'Upload an Excel (.xlsx) file.')
    try:
        data = base64.b64decode(upload.file_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, 'The file could not be read.') from None
    if len(data) > MOST_FILE_BYTES:
        raise HTTPException(413, 'The file must be 2 MB or smaller.')
    try:
        kind, rules, errors = read_rules(data)
    except NotExcel as exc:
        raise HTTPException(422, str(exc)) from None
    if kind != upload.kind:
        wanted = 'Diagnosis' if kind == 'dx' else 'Rx'
        raise HTTPException(
            422, f'This looks like the other file. Upload it under the {wanted} file.'
        )
    if errors:
        more = len(errors) - SHOWN_ERRORS
        shown = errors[:SHOWN_ERRORS] + ([f'… and {more} more.'] if more > 0 else [])
        raise HTTPException(422, '\n'.join(['Correct these in Excel and upload again:', *shown]))
    return data, rules


# POST: the new rows of a correct file are added to the clinic's file, as a new version.
@router.post('', status_code=201)
def upload_file(body: Upload, clinic: dict = Depends(doctor_clinic)):
    data, _ = check(body)
    own = own_file(clinic, body.kind)
    try:
        merged, added, skipped = add_new_rows(own and own[1], data, body.kind)
        _, rules, errors = read_rules(merged)
    except Exception:
        raise HTTPException(422, 'The new rows could not be added to your file.') from None
    if errors:
        raise HTTPException(422, '\n'.join(errors[:SHOWN_ERRORS]))
    if not added:
        raise HTTPException(409, 'Nothing new: every row of this file is already in your file.')
    if len(merged) > MOST_FILE_BYTES:
        raise HTTPException(413, 'Your file would become larger than 2 MB.')
    saved = save_version(clinic, body.kind, body.file_name, merged, rules)
    return saved | {'added': added, 'skipped': skipped}


# Stores a checked workbook as the new version in use.
def save_version(clinic, kind, file_name, data, rules):
    params = {
        'p_tenant_id': clinic['tenant_id'],
        'p_user_id': clinic['user_id'],
        'p_kind': kind,
        'p_file_name': file_name,
        'p_file_base64': base64.b64encode(data).decode('ascii'),
        'p_rules': rules,
    }
    try:
        version = db.new_client(db.SECRET_KEY).rpc('clinic_add_rule_file', params).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    return {'version': version}


# The clinic's own workbook in use as (name, bytes), or None while it uses the starter file.
def own_file(clinic, kind):
    try:
        columns = query(clinic, 'file_name,file_base64').eq('kind', kind)
        rows = columns.eq('is_current', True).limit(1).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    return (rows[0]['file_name'], base64.b64decode(rows[0]['file_base64'])) if rows else None


# The workbook in use: the clinic's own, or else the starter file.
def file_in_use(clinic, kind):
    return own_file(clinic, kind) or (FILE_NAMES[kind], (BUILT_IN / FILE_NAMES[kind]).read_bytes())


# Writes one typed entry into the workbook in use and saves it as a new version.
def add_entry(clinic, kind, change, entry):
    file_name, data = file_in_use(clinic, kind)
    try:
        changed = change(data, **entry.model_dump())
        _, rules, errors = read_rules(changed)
    except Exception:
        raise HTTPException(422, 'The file in use could not be changed.') from None
    if errors:
        raise HTTPException(422, '\n'.join(errors[:SHOWN_ERRORS]))
    return save_version(clinic, kind, file_name, changed, rules)


# POST: the medicines and advice of one diagnosis.
@router.post('/rx-entry', status_code=201)
def add_rx_entry(body: RxEntry, clinic: dict = Depends(doctor_clinic)):
    if not (body.medicines or body.advice or body.review):
        raise HTTPException(422, 'Write at least one medicine or advice.')
    return add_entry(clinic, 'rx', set_rx_entry, body)


# POST: the possible diagnoses of one symptom.
@router.post('/dx-entry', status_code=201)
def add_symptom_entry(body: SymptomEntry, clinic: dict = Depends(doctor_clinic)):
    return add_entry(clinic, 'dx', set_symptom_entry, body)


# PUT: use an earlier version, or the built-in file.
@router.put('/current')
def use_file(body: Choice, clinic: dict = Depends(doctor_clinic)):
    params = {
        'p_tenant_id': clinic['tenant_id'],
        'p_kind': body.kind,
        'p_id': str(body.id) if body.id else None,
    }
    try:
        db.new_client(db.SECRET_KEY).rpc('clinic_use_rule_file', params).execute()
    except Exception as exc:
        raise storage_error(exc) from None
    return {'used': params['p_id']}


# GET one version's workbook, only from the doctor's own clinic.
@router.get('/{file_id}/file')
def download_file(file_id: UUID, clinic: dict = Depends(doctor_clinic)):
    try:
        rows = query(clinic, 'file_name,file_base64').eq('id', str(file_id)).limit(1).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    if not rows:
        raise HTTPException(404, 'That file was not found in your clinic.')
    return rows[0]
