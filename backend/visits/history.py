"""Staff only: a patient's earlier visits with the medicines of each."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response

from ..core.dependencies import get_staff_context
from ..dispensing.routes import call, storage_error, with_lines

router = APIRouter(prefix='/api/visits', tags=['Visits and queue'])


# The patient's visits, newest first. Staff may read the visits of their own clinic.
def visits_of(context, patient_id):
    try:
        query = context['client'].table('clinic_visits').select('id,visit_date,visit_type,status')
        query = query.eq('tenant_id', context['tenant_id']).eq('patient_id', str(patient_id))
        query = query.neq('status', 'cancelled').order('visit_date', desc=True)
        return query.order('created_at', desc=True).limit(20).execute().data
    except Exception as exc:
        raise storage_error(exc) from None


# GET: the visits, and the medicine lines of those that have a prescription.
@router.get('/patients/{patient_id}/history')
def visit_history(patient_id: UUID, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    record = call(context, 'clinic_dispensing_record', {'p_patient_id': str(patient_id)})
    return {
        'visits': visits_of(context, patient_id),
        'prescriptions': [
            with_lines(item, record['dispensed']) for item in record['prescriptions']
        ],
    }
