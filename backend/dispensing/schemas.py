"""What the screen sends when medicines are given."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# One ticked prescription line.
class Item(BaseModel):
    model_config = ConfigDict(extra='forbid')
    medicine: str = Field(min_length=1, max_length=500)
    dose: str = Field(default='', max_length=500)
    quantity: int = Field(ge=1, le=9999, strict=True)


# The ticked lines of one prescription.
class Dispense(BaseModel):
    model_config = ConfigDict(extra='forbid')
    visit_id: UUID
    items: list[Item] = Field(min_length=1, max_length=50)
