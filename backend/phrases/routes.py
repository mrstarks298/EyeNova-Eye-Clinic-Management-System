"""Doctor only: the clinic's phrase buttons beside the prescription."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..core.dependencies import get_doctor_context

router = APIRouter(prefix='/api/doctor/phrases', tags=['Phrases'])

# The boxes that have phrase buttons.
Box = Literal[
    'chief_complaints',
    'anterior_od',
    'anterior_os',
    'systemic_history',
    'ocular_history',
    'rx',
]
Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


# items None: back to the starter phrases.
class PhraseList(BaseModel):
    model_config = ConfigDict(extra='forbid')
    items: list[Phrase] | None = Field(max_length=300)


def call(context, function, params):
    try:
        params = {'p_tenant_id': context['tenant_id'], **params}
        return context['client'].rpc(function, params).execute().data
    except APIError as exc:
        if exc.code in ('42883', '42P01', 'PGRST202', 'PGRST205'):
            raise HTTPException(503, 'Your own phrases are not ready. Apply SQL migration 029.') from None
        raise HTTPException(503, 'The phrases could not be saved or read. Try again.') from None
    except Exception:
        raise HTTPException(503, 'The phrases could not be saved or read. Try again.') from None


@router.get('')
def phrases(response: Response, context=Depends(get_doctor_context)):
    response.headers['Cache-Control'] = 'no-store'
    return {'phrases': call(context, 'clinic_get_phrases', {})}


@router.put('/{box}')
def save_phrases(
    box: Box, body: PhraseList, response: Response, context=Depends(get_doctor_context)
):
    response.headers['Cache-Control'] = 'no-store'
    call(context, 'clinic_save_phrases', {'p_field': box, 'p_items': body.items})
    return {'saved': True}
