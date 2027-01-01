"""Doctor's view of today's queue (OPD): the list, and each patient's status."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError

from ..core.dates import clinic_today
from ..core.dependencies import get_doctor_context
from .routes import storage_error
from .schemas import QueueStatusChange

router = APIRouter(prefix='/api/doctor', tags=['Doctor'])


# GET /api/doctor/todays-opd: the patients of one day (today if none is given), with counts.
@router.get('/todays-opd')
def todays_opd(response: Response, day: date | None = None, context=Depends(get_doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    client, clinic_id = context['client'], context['tenant_id']
    params = {'p_tenant_id': clinic_id}
    # Only another day sends p_date, so that today's list works before SQL 023.
    if day:
        params['p_date'] = day.isoformat()
    try:
        patients = client.rpc('clinic_todays_opd', params).execute().data
    except APIError as exc:
        if exc.code in ('42883', 'PGRST202') and day:
            raise HTTPException(503, 'Apply SQL migration 023 to see other days.') from None
        if exc.code in ('42883', 'PGRST202'):
            raise HTTPException(503, 'OPD list is not ready. Apply SQL migration 011.') from None
        raise HTTPException(503, 'OPD list is unavailable. Please try again.') from None
    except Exception:
        raise HTTPException(503, 'OPD list is unavailable. Please try again.') from None
    follow_up = sum(1 for patient in patients if patient['visit_type'] == 'follow_up')
    return {
        'date': (day or clinic_today()).isoformat(),
        'total': len(patients),
        'new': len(patients) - follow_up,
        'follow_up': follow_up,
        'patients': patients,
    }


# PATCH queue status: waiting, called, completed or cancelled.
@router.patch('/queue/{queue_id}/status')
def change_status(
    queue_id: UUID,
    body: QueueStatusChange,
    response: Response,
    context=Depends(get_doctor_context),
):
    response.headers['Cache-Control'] = 'no-store'
    client, clinic_id = context['client'], context['tenant_id']
    params = {
        'p_tenant_id': clinic_id,
        'p_queue_id': str(queue_id),
        'p_status': body.status,
        'p_expected_version': body.expected_version,
    }
    try:
        return client.rpc('clinic_set_queue_status', params).execute().data
    except Exception as exc:
        # 42501 here means the database still allows staff only.
        if isinstance(exc, APIError) and exc.code == '42501':
            raise HTTPException(503, 'Apply SQL migration 015 to change the queue.') from None
        raise storage_error(exc) from None
