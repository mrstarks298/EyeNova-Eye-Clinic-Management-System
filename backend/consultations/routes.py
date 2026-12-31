"""Doctor only: open and save the prescription notes of a visit; read earlier visits."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError

from ..core import supabase_client as db
from ..core.dependencies import bearer_scheme, get_current_user, require_clinic_doctor
from .schemas import SaveNotes

router = APIRouter(prefix='/api/doctor/visits', tags=['Prescription'])


# Allows the doctor only. The database checks the doctor again with the doctor's own token.
def doctor_context(current_user=Depends(get_current_user), credentials=Depends(bearer_scheme)):
    clinic_id = require_clinic_doctor(current_user)
    client = db.user_client(credentials.credentials)
    return {'client': client, 'tenant_id': clinic_id}


# Turns a database error into a clear HTTP error without exposing patient details.
def storage_error(exc):
    if isinstance(exc, APIError):
        if exc.code == 'P0002':
            return HTTPException(404, 'This visit was not found in your clinic.')
        if exc.code == 'P0003':
            return HTTPException(409, 'These notes were saved elsewhere. Open the patient again.')
        if exc.code in ('42883', 'PGRST202', 'PGRST205', '42P01'):
            return HTTPException(503, 'Prescription storage is not ready. Apply SQL migration 012.')
    return HTTPException(503, 'Prescription storage is unavailable. Please try again.')


# Calls one database function.
def call(context, function, params):
    try:
        params = {'p_tenant_id': context['tenant_id'], **params}
        return context['client'].rpc(function, params).execute().data
    except Exception as exc:
        raise storage_error(exc) from None


# GET: the patient and the saved notes of one visit.
@router.get('/{visit_id}/consultation')
def open_consultation(visit_id: UUID, response: Response, context=Depends(doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    return call(context, 'clinic_open_consultation', {'p_visit_id': str(visit_id)})


# PUT: saves the notes.
@router.put('/{visit_id}/consultation')
def save_consultation(
    visit_id: UUID, body: SaveNotes, response: Response, context=Depends(doctor_context)
):
    response.headers['Cache-Control'] = 'no-store'
    params = {
        'p_visit_id': str(visit_id),
        'p_notes': body.notes.model_dump(),
        'p_version': body.version,
    }
    return {'version': call(context, 'clinic_save_consultation', params)}


# GET: what was written at this patient's earlier visits, newest first.
@router.get('/{visit_id}/history')
def previous_visits(visit_id: UUID, response: Response, context=Depends(doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    visits = call(context, 'clinic_previous_consultations', {'p_visit_id': str(visit_id)})
    return {'visits': visits}
