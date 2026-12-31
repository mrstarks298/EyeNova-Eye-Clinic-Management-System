"""Doctor's view of today's queue (OPD): the list, and each patient's status."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError

from ..core import supabase_client as db
from ..core.dates import clinic_today
from ..core.dependencies import bearer_scheme, get_current_user, require_clinic_doctor
from .routes import storage_error
from .schemas import QueueStatusChange

router = APIRouter(prefix='/api/doctor', tags=['Doctor'])


# GET /api/doctor/todays-opd: today's patients of the doctor's clinic, with counts.
@router.get('/todays-opd')
def todays_opd(
    response: Response,
    current_user=Depends(get_current_user),
    credentials=Depends(bearer_scheme),
):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    # The doctor's own token is used, so the database checks the doctor again.
    client = db.user_client(credentials.credentials)
    try:
        patients = client.rpc('clinic_todays_opd', {'p_tenant_id': clinic_id}).execute().data
    except APIError as exc:
        if exc.code in ('42883', 'PGRST202'):
            raise HTTPException(503, 'OPD list is not ready. Apply SQL migration 011.') from None
        raise HTTPException(503, 'OPD list is unavailable. Please try again.') from None
    except Exception:
        raise HTTPException(503, 'OPD list is unavailable. Please try again.') from None
    follow_up = sum(1 for patient in patients if patient['visit_type'] == 'follow_up')
    return {
        'date': clinic_today().isoformat(),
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
    current_user=Depends(get_current_user),
    credentials=Depends(bearer_scheme),
):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    client = db.user_client(credentials.credentials)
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
