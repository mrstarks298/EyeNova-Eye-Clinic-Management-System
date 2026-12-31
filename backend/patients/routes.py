"""Staff patient search, registration, view and edit for the staff member's own clinic."""

import re
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from postgrest.exceptions import APIError

from ..core import supabase_client as db
from ..core.dates import clinic_today
from ..core.dependencies import bearer_scheme, get_current_user
from .schemas import PatientCreate, PatientUpdate

router = APIRouter(prefix='/api/patients', tags=['Patients'])

# Patient columns that may be sent to the browser. The clinic ID is not sent.
COLUMNS = (
    'id,patient_number,first_name,surname,date_of_birth,estimated_birth_year,'
    'phone_number,address,gender,village,aadhaar_last4,version,created_at,updated_at,'
    'created_by_user_id,updated_by_user_id'
)
PAGE_SIZE = 25


# Allows staff only; gives a database client and the clinic ID for patient routes.
def patient_context(current_user=Depends(get_current_user), credentials=Depends(bearer_scheme)):
    if current_user['role'] != 'staff':
        raise HTTPException(403, 'Only clinic staff can manage patient registration.')
    # Use the user's own token, not the secret key, so the database clinic rules apply.
    client = db.user_client(credentials.credentials)
    return {'client': client, 'tenant_id': current_user['clinic']['id']}


# Turns a database error into a clear HTTP error without exposing patient details.
def storage_error(exc):
    if isinstance(exc, APIError):
        if exc.code in ('42P01', '42703', 'PGRST202', 'PGRST204', 'PGRST205'):
            return HTTPException(
                503,
                'Patient storage is not ready. Apply SQL migrations 004 to 008 in Supabase SQL Editor.',
            )
        if exc.code == 'P0002':
            return HTTPException(
                409,
                (
                    'A patient with the same name and matching birth details or phone may already exist. '
                    'Find them in Search patients, or confirm this is a separate person.'
                ),
            )
        if exc.code == '42501':
            return HTTPException(403, 'Your clinic patient access is unavailable. Sign in again.')
        if exc.code == '23505':
            return HTTPException(
                409,
                'This patient registration conflicts with an existing record. Search before retrying.',
            )
        if exc.code in ('23514', '22003', '22001', '23502', '22007', '22008'):
            return HTTPException(422, 'Check the patient’s name, birth details, phone and address.')
    return HTTPException(503, 'Patient service unavailable. Please try again.')


# Removes database columns that the browser must not receive.
def public_patient(row):
    allowed = COLUMNS.split(',')
    return {key: value for key, value in row.items() if key in allowed}


# Starts a query on one patient of this clinic.
def one_patient(query, context, patient_id):
    return query.eq('tenant_id', context['tenant_id']).eq('id', str(patient_id))


# Finds the patient's number in today's queue, so staff can tell it to the patient.
def todays_queue_number(context, patient_id):
    try:
        query = (
            context['client']
            .table('clinic_queue_entries')
            .select('queue_number,clinic_visits!inner(patient_id)')
        )
        query = query.eq('tenant_id', context['tenant_id']).eq(
            'queue_date', clinic_today().isoformat()
        )
        rows = query.eq('clinic_visits.patient_id', patient_id).limit(1).execute().data
        return rows[0].get('queue_number') if rows else None
    except Exception:
        # The patient is already saved, so a failed lookup must not look like a failed save.
        return None


# GET /api/patients: searches by name, surname, phone, number or Aadhaar last 4.
@router.get('')
def search_patients(
    response: Response,
    q: str = Query(min_length=2, max_length=100),
    search_by: Literal['name', 'surname', 'phone', 'patient_number', 'aadhaar_last4'] = 'name',
    page: int = Query(default=0, ge=0, le=400),
    context=Depends(patient_context),
):
    response.headers['Cache-Control'] = 'no-store'
    value = q.strip()
    if len(value) < 2:
        raise HTTPException(422, 'Enter at least two characters to search.')
    if search_by == 'phone':
        value = re.sub(r'[^0-9]', '', value)
        if len(value) < 2:
            raise HTTPException(422, 'Enter at least two digits to search by phone.')
    if search_by == 'aadhaar_last4' and not re.fullmatch(r'[0-9]{4}', value):
        raise HTTPException(422, 'Enter the last 4 digits of Aadhaar.')
    # Make % and _ behave as normal characters in the search.
    value = value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    columns = {
        'name': 'search_name',
        'surname': 'surname',
        'phone': 'phone_number',
        'patient_number': 'patient_number',
        'aadhaar_last4': 'aadhaar_last4',
    }
    column = columns[search_by]
    first_row = page * PAGE_SIZE
    try:
        query = context['client'].table('clinic_patients').select(COLUMNS)
        query = query.eq('tenant_id', context['tenant_id']).ilike(column, '%' + value + '%')
        query = query.order('created_at', desc=True).order('id', desc=True)
        # One extra row tells us whether there is a next page.
        rows = query.range(first_row, first_row + PAGE_SIZE).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    return {'patients': rows[:PAGE_SIZE], 'page': page, 'has_more': len(rows) > PAGE_SIZE}


# POST /api/patients: registers a patient. The database function checks duplicates.
@router.post('', status_code=201)
def create_patient(body: PatientCreate, response: Response, context=Depends(patient_context)):
    response.headers['Cache-Control'] = 'no-store'
    fields = body.model_dump(mode='json')
    params = {'p_' + key: value for key, value in fields.items()}
    params['p_tenant_id'] = context['tenant_id']
    try:
        rows = context['client'].rpc('clinic_register_patient', params).execute().data
        if not rows:
            raise RuntimeError('No patient returned')
    except Exception as exc:
        raise storage_error(exc) from None
    patient = public_patient(rows[0])
    return {'patient': patient, 'queue_number': todays_queue_number(context, patient.get('id'))}


# GET /api/patients/{id}: returns one patient of this clinic.
@router.get('/{patient_id}')
def get_patient(patient_id: UUID, response: Response, context=Depends(patient_context)):
    response.headers['Cache-Control'] = 'no-store'
    try:
        query = context['client'].table('clinic_patients').select(COLUMNS)
        rows = one_patient(query, context, patient_id).limit(1).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    if not rows:
        raise HTTPException(404, 'Patient not found in your clinic.')
    return {'patient': rows[0]}


# PUT /api/patients/{id}: saves changes unless someone else changed the record first.
@router.put('/{patient_id}')
def update_patient(
    patient_id: UUID, body: PatientUpdate, response: Response, context=Depends(patient_context)
):
    response.headers['Cache-Control'] = 'no-store'
    changes = body.model_dump(mode='json', exclude={'expected_version'})
    try:
        query = context['client'].table('clinic_patients').update(changes)
        query = one_patient(query, context, patient_id).eq('version', body.expected_version)
        rows = query.execute().data
        if rows:
            return {'patient': public_patient(rows[0])}
        # Nothing was updated: find out if the patient is missing or was changed.
        query = context['client'].table('clinic_patients').select('id')
        present = one_patient(query, context, patient_id).limit(1).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    if not present:
        raise HTTPException(404, 'Patient not found in your clinic.')
    raise HTTPException(
        409, 'This patient was changed by another staff member. Reopen the record before saving.'
    )
