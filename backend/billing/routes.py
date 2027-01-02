"""Staff only: a patient's bills; making, correcting and deleting one."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Response
from postgrest.exceptions import APIError

from ..core.dependencies import get_staff_context
from .schemas import BillCorrection, BillVersion, NewBill

router = APIRouter(prefix='/api/billing', tags=['Billing'])


# Turns a database error into a clear answer without exposing patient details.
def storage_error(exc):
    code = exc.code if isinstance(exc, APIError) else None
    if code == '42501':
        return HTTPException(403, 'Your clinic access is unavailable. Sign in again.')
    if code == 'P0002':
        return HTTPException(404, 'Not found in your clinic.')
    if code == 'P0003':
        return HTTPException(409, 'This bill was changed meanwhile. Check it and try again.')
    if code in ('22023', '23514', '22003'):
        return HTTPException(422, 'Check the amounts.')
    if code in ('42883', '42P01', 'PGRST202', 'PGRST205'):
        return HTTPException(503, 'Billing is not ready. Apply SQL migrations 024 and 025.')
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


# A bill number as the database writes it.
BillNumber = Path(pattern=r'^BILL-[0-9]{8}-[0-9]{4,}$')


# PUT: corrects the amounts. The amounts before are kept with the bill.
@router.put('/{bill_number}')
def correct_bill(
    body: BillCorrection,
    response: Response,
    bill_number: str = BillNumber,
    context=Depends(get_staff_context),
):
    response.headers['Cache-Control'] = 'no-store'
    params = {
        'p_bill_number': bill_number,
        'p_version': body.version,
        'p_consultation': str(body.consultation),
        'p_procedure': str(body.procedure),
        'p_medicine': str(body.medicine),
    }
    return call(context, 'clinic_correct_bill', params)


# POST: marks a bill as deleted. It is not erased.
@router.post('/{bill_number}/delete')
def delete_bill(
    body: BillVersion,
    response: Response,
    bill_number: str = BillNumber,
    context=Depends(get_staff_context),
):
    response.headers['Cache-Control'] = 'no-store'
    params = {'p_bill_number': bill_number, 'p_version': body.version}
    return call(context, 'clinic_delete_bill', params)
