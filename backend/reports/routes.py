"""Daily report (staff); Patient History, End of Day and backup (doctor). All read only."""

from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from postgrest.exceptions import APIError

from ..core.dates import clinic_today
from ..core.dependencies import get_doctor_context, get_staff_context
from .excel import workbook

router = APIRouter(prefix='/api', tags=['Reports and records'])


# Calls one database function for the signed-in person's clinic. The database checks the role.
def call(context, function, params):
    try:
        params = {'p_tenant_id': context['tenant_id'], **params}
        return context['client'].rpc(function, params).execute().data
    except APIError as exc:
        if exc.code == '42501':
            raise HTTPException(403, 'Your clinic access is unavailable. Sign in again.') from None
        if exc.code in ('42883', '42P01', '42703', 'PGRST202', 'PGRST205'):
            raise HTTPException(
                503, 'Reports are not ready. Apply SQL migrations 025 to 027.'
            ) from None
        raise HTTPException(503, 'The records could not be read. Try again.') from None
    except Exception:
        raise HTTPException(503, 'The records could not be read. Try again.') from None


# Records of a period; an empty date means no limit on that side.
def records(context, first=None, last=None, patient_id=None):
    params = {
        'p_from': first.isoformat() if first else None,
        'p_to': last.isoformat() if last else None,
        'p_patient_id': str(patient_id) if patient_id else None,
    }
    return call(context, 'clinic_records', params)


# ---------- Staff: daily report ----------
def day_report(context, day):
    return call(context, 'clinic_daily_report', {'p_date': day.isoformat()})


@router.get('/reports/day')
def daily_report(response: Response, day: date | None = None, context=Depends(get_staff_context)):
    response.headers['Cache-Control'] = 'no-store'
    day = day or clinic_today()
    return {'date': day.isoformat(), **day_report(context, day)}


@router.get('/reports/day/excel')
def daily_report_file(
    response: Response,
    kind: Literal['dispensed', 'bills'],
    day: date,
    context=Depends(get_staff_context),
):
    response.headers['Cache-Control'] = 'no-store'
    report = day_report(context, day)
    return workbook(f'{kind}_{day.isoformat()}.xlsx', {kind: report[kind]})


# ---------- Doctor: patient history ----------
@router.get('/records/patients')
def find_patients(
    response: Response,
    q: str = Query(min_length=2, max_length=100),
    context=Depends(get_doctor_context),
):
    response.headers['Cache-Control'] = 'no-store'
    return {'patients': call(context, 'clinic_doctor_find_patients', {'p_text': q})}


def one_patient(context, patient_id):
    found = records(context, patient_id=patient_id)
    if not found['patients']:
        raise HTTPException(404, 'The patient was not found in your clinic.')
    return found


@router.get('/records/patients/{patient_id}')
def patient_history(patient_id: UUID, response: Response, context=Depends(get_doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    return one_patient(context, patient_id)


@router.get('/records/patients/{patient_id}/excel')
def patient_history_file(
    patient_id: UUID, response: Response, context=Depends(get_doctor_context)
):
    response.headers['Cache-Control'] = 'no-store'
    found = one_patient(context, patient_id)
    number = found['patients'][0]['patient_number']
    return workbook(f'history_{number}.xlsx', found)


# ---------- Doctor: end of day and all patients ----------
@router.get('/records/day')
def end_of_day(response: Response, day: date | None = None, context=Depends(get_doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    day = day or clinic_today()
    return {'date': day.isoformat(), **records(context, day, day)}


# scope: the patients of one day, everyone up to that day, or everyone.
@router.get('/records/excel')
def records_file(
    response: Response,
    scope: Literal['day', 'till', 'all'],
    day: date | None = None,
    context=Depends(get_doctor_context),
):
    response.headers['Cache-Control'] = 'no-store'
    day = day or clinic_today()
    first = day if scope == 'day' else None
    last = None if scope == 'all' else day
    name = {'day': 'patients_of', 'till': 'all_patients_till', 'all': 'all_patients'}[scope]
    return workbook(f'{name}_{day.isoformat()}.xlsx', records(context, first, last))


# ---------- Doctor: backup ----------
@router.get('/records/backup')
def backup(response: Response, context=Depends(get_doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    return {'date': clinic_today().isoformat(), **records(context)}
