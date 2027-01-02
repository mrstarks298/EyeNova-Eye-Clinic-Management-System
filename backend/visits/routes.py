"""Staff visit creation and today's queue. Atomic writes live in narrow SQL RPCs."""

from datetime import date
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from postgrest.exceptions import APIError
from ..core.dependencies import get_staff_context
from ..core.dates import clinic_today
from .schemas import QueueRemoval, VisitCreate

router = APIRouter(prefix='/api/visits', tags=['Visits and queue'])
PATIENT_FIELDS = 'id,patient_number,first_name,surname'
VISIT_FIELDS = 'id,patient_id,visit_date,visit_type,status,version'
QUEUE_FIELDS = 'id,queue_date,queue_number,status,version'


# Turns a database error into a clear HTTP error.
def storage_error(exc):
    if isinstance(exc, APIError):
        if exc.code in ('42P01', '42703', 'PGRST202', 'PGRST204', 'PGRST205'):
            return HTTPException(
                503, 'Visit storage is not ready. Apply SQL migration 006 in Supabase SQL Editor.'
            )
        if exc.code == '42501':
            return HTTPException(403, 'Your clinic visit access is unavailable. Sign in again.')
        if exc.code == 'P0002':
            return HTTPException(404, 'Patient or queue entry not found in your clinic.')
        if exc.code in ('P0003', '23505'):
            return HTTPException(
                409,
                'This visit or queue entry changed. Refresh the patient or today’s queue before retrying.',
            )
        if exc.code in ('22023', '23514', '23502', '22003'):
            return HTTPException(
                422,
                'Check the visit type or status change.',
            )
    return HTTPException(
        503, 'Visit service unavailable. Refresh today’s queue before retrying a change.'
    )


# Starts a query limited to one clinic.
def same_clinic(client, table, fields, tenant_id):
    return client.table(table).select(fields).eq('tenant_id', tenant_id)


# GET visit context: patient, last completed visit and today's visit if any.
@router.get('/patients/{patient_id}/context')
def visit_context(patient_id: UUID, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    client, tenant = context['client'], context['tenant_id']
    day = clinic_today().isoformat()
    try:
        patients = (
            same_clinic(client, 'clinic_patients', PATIENT_FIELDS, tenant)
            .eq('id', str(patient_id))
            .limit(1)
            .execute()
            .data
        )
        if not patients:
            raise HTTPException(404, 'Patient not found in your clinic.')
        prior = (
            same_clinic(client, 'clinic_visits', VISIT_FIELDS, tenant)
            .eq('patient_id', str(patient_id))
            .eq('status', 'completed')
            .lt('visit_date', day)
            .order('visit_date', desc=True)
            .order('created_at', desc=True)
            .limit(1)
            .execute()
            .data
        )
        today = (
            same_clinic(client, 'clinic_visits', VISIT_FIELDS, tenant)
            .eq('patient_id', str(patient_id))
            .eq('visit_date', day)
            # A completed visit is finished: the patient can be added again.
            .in_('status', ['registered', 'in_consultation'])
            .limit(1)
            .execute()
            .data
        )
        existing = None
        if today:
            queue = (
                same_clinic(client, 'clinic_queue_entries', QUEUE_FIELDS, tenant)
                .eq('visit_id', today[0]['id'])
                .limit(1)
                .execute()
                .data
            )
            if not queue:
                raise RuntimeError('Visit has no queue entry')
            existing = {'visit': today[0], 'queue_entry': queue[0]}
        return {
            'patient': patients[0],
            'visit_date': day,
            'has_previous_visits': bool(prior),
            'last_completed_visit': prior[0] if prior else None,
            # The search finds a registered patient, so the visit is a follow-up.
            'default_visit_type': 'follow_up',
            'today_visit': existing,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise storage_error(exc) from None


# POST /api/visits: creates the visit and queue number together.
@router.post('', status_code=201)
def create_visit(body: VisitCreate, response: Response, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    params = {
        'p_tenant_id': context['tenant_id'],
        'p_patient_id': str(body.patient_id),
        'p_visit_type': body.visit_type,
        'p_creation_request_id': str(body.creation_request_id),
    }
    try:
        return context['client'].rpc('clinic_create_visit', params).execute().data
    except Exception as exc:
        raise storage_error(exc) from None


# GET /api/visits/queue: one day's queue of this clinic (today if none is given), 25 per page.
@router.get('/queue')
def today_queue(
    response: Response,
    status: Literal['all', 'waiting', 'called', 'completed', 'cancelled'] = 'all',
    page: int = Query(default=0, ge=0, le=400),
    day: date | None = None,
    context=Depends(get_staff_context),
):
    response.headers['Cache-Control'] = 'no-store'
    day = (day or clinic_today()).isoformat()
    fields = (
        QUEUE_FIELDS
        + ',clinic_visits!inner('
        + VISIT_FIELDS
        + ',clinic_patients!inner('
        + PATIENT_FIELDS
        + '))'
    )
    try:
        query = same_clinic(
            context['client'], 'clinic_queue_entries', fields, context['tenant_id']
        ).eq('queue_date', day)
        if status != 'all':
            query = query.eq('status', status)
        rows = query.order('queue_number').range(page * 25, page * 25 + 25).execute().data
        entries = []
        for row in rows[:25]:
            visit = dict(row['clinic_visits'])
            patient = visit.pop('clinic_patients')
            entries.append(
                {
                    'queue_entry': {key: row[key] for key in QUEUE_FIELDS.split(',')},
                    'visit': visit,
                    'patient': patient,
                }
            )
        return {'queue': entries, 'queue_date': day, 'page': page, 'has_more': len(rows) > 25}
    except Exception as exc:
        raise storage_error(exc) from None


# POST: takes a waiting patient out of today's queue. The database decides if that is allowed.
@router.post('/queue/{queue_id}/remove')
def remove_from_queue(queue_id: UUID, body: QueueRemoval, context=Depends(get_staff_context)):
    params = {
        'p_tenant_id': context['tenant_id'],
        'p_queue_id': str(queue_id),
        'p_expected_version': body.expected_version,
    }
    try:
        return context['client'].rpc('clinic_remove_from_queue', params).execute().data
    except APIError as exc:
        # P0001 carries the reason in plain words, written in migration 026.
        if exc.code == 'P0001':
            raise HTTPException(409, f'{exc.message}, so this patient stays in the queue.') from None
        if exc.code == 'PGRST202':
            raise HTTPException(503, 'Apply SQL migration 026 in Supabase SQL Editor.') from None
        raise storage_error(exc) from None
    except Exception as exc:
        raise storage_error(exc) from None
