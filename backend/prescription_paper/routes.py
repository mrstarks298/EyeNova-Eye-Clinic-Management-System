"""Doctor only: upload, list, view and choose the clinic's prescription paper."""

import base64
import logging
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool

from ..core import supabase_client as db
from ..core.dependencies import get_current_user, require_clinic_doctor
from ..core.requests import read_json_body
from .images import clean_paper_image

router = APIRouter(prefix='/api/clinic/paper-formats', tags=['Prescription paper'])
logger = logging.getLogger('eyenova.prescription_paper')

BUCKET = 'prescription-papers'
TABLE = 'clinic_paper_formats'
# An 8 MB picture becomes about 11 MB of text in the request.
MAX_REQUEST_BYTES = 11_500_000
# Columns sent to the browser. The storage location stays on the server.
COLUMNS = (
    'id,version,file_name,area_left,area_top,area_width,area_height,positions,is_current,created_at'
)


# One space on the page, in percent.
class Spot(BaseModel):
    model_config = ConfigDict(extra='forbid')
    x: float = Field(ge=0, le=100)
    y: float = Field(ge=0, le=100)
    w: float = Field(ge=1, le=100)
    h: float = Field(ge=1, le=100)


# The labels that can have their own space: patient details and prescription fields.
Label = Literal[
    # Blocks of the template that hold several fields.
    'vision',
    'acc',
    'anterior',
    'fundus',
    'name',
    'age',
    'sex',
    'date',
    'number',
    'village',
    'chief_complaints',
    'systemic_history',
    'ocular_history',
    'anterior_od',
    'anterior_os',
    'fundus_od',
    'fundus_os',
    'impressions',
    'rx',
    'advice',
    'referred_by',
    'pva_od',
    'bcva_od',
    'pr_od',
    'acc_od_sph',
    'acc_od_cyl',
    'acc_od_axis',
    'pva_os',
    'bcva_os',
    'pr_os',
    'acc_os_sph',
    'acc_os_cyl',
    'acc_os_axis',
    'acc_add',
]


# The writing area and the detail positions of a paper.
class PaperSettings(BaseModel):
    model_config = ConfigDict(extra='forbid')
    area_left: float = Field(ge=0, le=90)
    area_top: float = Field(ge=0, le=90)
    area_width: float = Field(ge=10, le=100)
    area_height: float = Field(ge=10, le=100)
    positions: dict[Label, Spot] = {}

    # The area must stay inside the page.
    @model_validator(mode='after')
    def inside_page(self):
        if self.area_left + self.area_width > 100 or self.area_top + self.area_height > 100:
            raise ValueError('The empty area goes outside the page.')
        return self


# The upload request: the settings and the picture.
class PaperUpload(PaperSettings):
    image_base64: str = Field(min_length=1, max_length=11_200_000)
    file_name: str = Field(min_length=1, max_length=200)


# Which saved version to use.
class PaperChoice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: UUID


# Turns a database or storage error into a clear HTTP error.
def storage_error(exc):
    if isinstance(exc, APIError):
        if exc.code == 'P0002':
            return HTTPException(404, 'That paper was not found in your clinic.')
        if exc.code in ('42703', 'PGRST204'):
            return HTTPException(503, 'Paper storage is not ready. Apply SQL migration 013.')
        if exc.code in ('42P01', 'PGRST202', 'PGRST205'):
            return HTTPException(503, 'Paper storage is not ready. Apply SQL migration 010.')
    return HTTPException(503, 'Paper storage is unavailable. Please try again.')


# Removes the columns that the browser must not receive.
def public_paper(row):
    return {key: row.get(key) for key in COLUMNS.split(',')}


# Stores the picture, then records it as the new version in use.
def save_paper(clinic_id, user_id, upload):
    image = clean_paper_image(upload.image_base64)
    client = db.new_client(db.SECRET_KEY)
    path = f'{clinic_id}/{uuid4()}.jpg'
    try:
        client.storage.from_(BUCKET).upload(path, image, {'content-type': 'image/jpeg'})
    except Exception as exc:
        raise storage_error(exc) from None
    params = {
        'p_tenant_id': clinic_id,
        'p_user_id': user_id,
        'p_file_name': upload.file_name,
        'p_storage_path': path,
        'p_area_left': upload.area_left,
        'p_area_top': upload.area_top,
        'p_area_width': upload.area_width,
        'p_area_height': upload.area_height,
    }
    try:
        rows = client.rpc('clinic_add_paper_format', params).execute().data
        if not rows:
            raise RuntimeError('No paper returned')
    except Exception as exc:
        remove_file(client, path)
        raise storage_error(exc) from None
    # The function above stores the area; the positions of the items are added to its row.
    positions = upload.model_dump(include={'positions'})['positions']
    if positions:
        rows = update_row(client, clinic_id, rows[0]['id'], {'positions': positions})
    return {'paper': public_paper(rows[0])}


# Changes one saved paper of this clinic and returns it.
def update_row(client, clinic_id, paper_id, changes):
    try:
        query = client.table(TABLE).update(changes)
        rows = query.eq('tenant_id', clinic_id).eq('id', str(paper_id)).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    if not rows:
        raise HTTPException(404, 'That paper was not found in your clinic.')
    return rows


# Removes a picture whose record could not be saved.
def remove_file(client, path):
    try:
        client.storage.from_(BUCKET).remove([path])
    except Exception:
        logger.error('Unused paper file needs removal: %s', path)


# GET: all saved versions of this clinic, newest first.
@router.get('')
def list_papers(response: Response, current_user: dict = Depends(get_current_user)):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    try:
        query = db.new_client(db.SECRET_KEY).table(TABLE).select('*')
        rows = query.eq('tenant_id', clinic_id).order('version', desc=True).limit(50).execute().data
    except Exception as exc:
        raise storage_error(exc) from None
    return {'papers': [public_paper(row) for row in rows]}


# POST: reads the request within the size limit, checks it and saves the paper.
@router.post('', status_code=201)
async def upload_paper(
    request: Request, response: Response, current_user: dict = Depends(get_current_user)
):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    body = await read_json_body(
        request,
        MAX_REQUEST_BYTES,
        'Send the paper as JSON.',
        'The picture must be 8 MB or smaller.',
    )
    try:
        upload = PaperUpload.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, 'Check the picture and the empty area.') from None
    return await run_in_threadpool(save_paper, clinic_id, current_user['user']['id'], upload)


# GET one version's picture, only from the doctor's own clinic.
@router.get('/{paper_id}/image')
def paper_image(paper_id: UUID, response: Response, current_user: dict = Depends(get_current_user)):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    try:
        client = db.new_client(db.SECRET_KEY)
        query = client.table(TABLE).select('storage_path')
        rows = query.eq('tenant_id', clinic_id).eq('id', str(paper_id)).limit(1).execute().data
        if not rows:
            raise HTTPException(404, 'That paper was not found in your clinic.')
        image = client.storage.from_(BUCKET).download(rows[0]['storage_path'])
    except HTTPException:
        raise
    except Exception as exc:
        raise storage_error(exc) from None
    return {'image_base64': 'data:image/jpeg;base64,' + base64.b64encode(image).decode('ascii')}


# PUT: changes the area and positions of a saved paper, without uploading it again.
@router.put('/{paper_id:uuid}')
def change_paper(
    paper_id: UUID,
    body: PaperSettings,
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    changes = body.model_dump()
    rows = update_row(db.new_client(db.SECRET_KEY), clinic_id, paper_id, changes)
    return {'paper': public_paper(rows[0])}


# PUT: use an earlier version again.
@router.put('/current')
def use_paper(
    body: PaperChoice, response: Response, current_user: dict = Depends(get_current_user)
):
    clinic_id = require_clinic_doctor(current_user)
    response.headers['Cache-Control'] = 'no-store'
    params = {'p_tenant_id': clinic_id, 'p_id': str(body.id)}
    try:
        rows = db.new_client(db.SECRET_KEY).rpc('clinic_use_paper_format', params).execute().data
        if not rows:
            raise RuntimeError('No paper returned')
    except Exception as exc:
        raise storage_error(exc) from None
    return {'paper': public_paper(rows[0])}
