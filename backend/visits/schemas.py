"""Small request models; clinic, day and queue numbers come from the server."""

from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


# Body of the create-visit request.
class VisitCreate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    patient_id: UUID
    visit_type: Literal['new', 'follow_up']
    creation_request_id: UUID


# Body of the remove-from-queue request.
class QueueRemoval(BaseModel):
    model_config = ConfigDict(extra='forbid')
    expected_version: int = Field(ge=1, strict=True)


# Body of the queue status change request.
class QueueStatusChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['waiting', 'called', 'completed', 'cancelled']
    expected_version: int = Field(ge=1, strict=True)
