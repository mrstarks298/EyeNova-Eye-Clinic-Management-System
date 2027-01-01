"""Staff only: a patient's prescriptions, and recording the medicines given."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError

from ..core.dependencies import get_staff_context
from .rx_lines import medicine_lines
from .schemas import Dispense

router = APIRouter(prefix='/api/dispensing', tags=['Dispense medicine'])


# Turns a database error into a clear answer without exposing patient details.
def storage_error(exc):
    code = exc.code if isinstance(exc, APIError) else None
    if code == '42501':
        return HTTPException(403, 'Your clinic access is unavailable. Sign in again.')
    if code == 'P0002':
        return HTTPException(404, 'The patient or prescription was not found in your clinic.')
    if code == '23505':
        return HTTPException(409, 'Already dispensed. Open the patient again to see it.')
    if code in ('22023', '23514', '22P02'):
        return HTTPException(422, 'Check the medicines and quantities.')
    if code in ('42883', '42P01', 'PGRST202', 'PGRST205'):
        return HTTPException(503, 'Dispensing is not ready. Apply SQL migration 022.')
    return HTTPException(503, 'Dispensing is unavailable. Please try again.')


# Calls one database function for the staff member's clinic.
def call(context, function, params):
    try:
        params = {'p_tenant_id': context['tenant_id'], **params}
        return context['client'].rpc(function, params).execute().data
    except Exception as exc:
        raise storage_error(exc) from None


# Marks each prescription line with what was already given from it.
def with_lines(prescription, dispensed):
    given = {
        (row['medicine'], row['dose']): row
        for row in dispensed
        if row['visit_id'] == prescription['visit_id']
    }
    return {
        'visit_id': prescription['visit_id'],
        'visit_date': prescription['visit_date'],
        'lines': [
            line | {'given': given.get((line['medicine'], line['dose']))}
            for line in medicine_lines(prescription['rx'])
        ],
    }


# GET: the patient, their prescriptions line by line, and the dispensing history.
@router.get('/patients/{patient_id}')
def patient_record(patient_id: UUID, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    record = call(context, 'clinic_dispensing_record', {'p_patient_id': str(patient_id)})
    dispensed = record['dispensed']
    return {
        'patient': record['patient'],
        'prescriptions': [with_lines(item, dispensed) for item in record['prescriptions']],
        'history': dispensed,
    }


# POST: records the ticked medicines.
@router.post('', status_code=201)
def dispense(body: Dispense, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    params = {
        'p_visit_id': str(body.visit_id),
        'p_items': [item.model_dump() for item in body.items],
    }
    return {'dispensed': call(context, 'clinic_dispense', params)}
