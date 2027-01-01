"""Staff only: a patient's bills, and making a new one."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError

from ..core.dependencies import get_staff_context
from .schemas import NewBill

router = APIRouter(prefix='/api/billing', tags=['Billing'])


# Turns a database error into a clear answer without exposing patient details.
def storage_error(exc):
    code = exc.code if isinstance(exc, APIError) else None
    if code == '42501':
        return HTTPException(403, 'Your clinic access is unavailable. Sign in again.')
    if code == 'P0002':
        return HTTPException(404, 'The patient was not found in your clinic.')
    if code in ('22023', '23514', '22003'):
        return HTTPException(422, 'Check the amounts.')
    if code in ('42883', '42P01', 'PGRST202', 'PGRST205'):
        return HTTPException(503, 'Billing is not ready. Apply SQL migration 024.')
    return HTTPException(503, 'Billing is unavailable. Check the earlier bills before retrying.')


# Calls one database function for the staff member's clinic.
def call(context, function, params):
    try:
        params = {'p_tenant_id': context['tenant_id'], **params}
        return context['client'].rpc(function, params).execute().data
    except Exception as exc:
        raise storage_error(exc) from None


# GET: the patient, the clinic's details for the receipt, and the earlier bills.
@router.get('/patients/{patient_id}')
def patient_bills(patient_id: UUID, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    return call(context, 'clinic_patient_bills', {'p_patient_id': str(patient_id)})


# POST: saves the bill and returns it with its number.
@router.post('', status_code=201)
def create_bill(body: NewBill, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    params = {
        'p_patient_id': str(body.patient_id),
        'p_request_id': str(body.request_id),
        # Sent as text so that no paisa is lost.
        'p_consultation': str(body.consultation),
        'p_procedure': str(body.procedure),
        'p_medicine': str(body.medicine),
    }
    return call(context, 'clinic_create_bill', params)
