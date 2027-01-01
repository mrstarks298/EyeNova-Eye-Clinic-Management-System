"""What the screen sends when a bill is made. Amounts are in rupees."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


# One charge: not negative, at most two decimal places.
def charge():
    return Field(default=Decimal(0), ge=0, max_digits=11, decimal_places=2)


class NewBill(BaseModel):
    model_config = ConfigDict(extra='forbid')
    patient_id: UUID
    # Stays the same if the screen repeats the request, so that only one bill is made.
    request_id: UUID
    consultation: Decimal = charge()
    procedure: Decimal = charge()
    medicine: Decimal = charge()

    @model_validator(mode='after')
    def something_charged(self):
        if self.consultation + self.procedure + self.medicine <= 0:
            raise ValueError('Enter at least one charge.')
        return self
