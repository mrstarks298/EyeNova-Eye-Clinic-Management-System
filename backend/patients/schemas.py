"""Patient form validation. Age is derived; the database stores birth details."""

import re
from datetime import date
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..core.dates import clinic_today


# Patient fields shared by create and edit.
class PatientDetails(BaseModel):
    model_config = ConfigDict(extra='forbid')
    first_name: str = Field(min_length=1, max_length=100)
    surname: str = Field(min_length=1, max_length=100)
    date_of_birth: date | None = None
    estimated_birth_year: int | None = Field(default=None, strict=True)
    phone_number: str = Field(max_length=30)
    address: str | None = Field(default=None, max_length=1000)
    gender: Literal['male', 'female', 'other'] | None = None
    village: str = Field(min_length=1, max_length=150)
    # Only the last 4 digits of Aadhaar are ever entered.
    aadhaar_last4: str | None = Field(default=None, max_length=4)

    # Removes extra spaces.
    @field_validator('first_name', 'surname', 'address', 'village')
    @classmethod
    def trim_text(cls, value):
        return value.strip() if value is not None else value

    # First name must not be empty.
    @field_validator('first_name')
    @classmethod
    def required_name(cls, value):
        if not value:
            raise ValueError('Enter the patient’s first name.')
        return value

    # Village or town must not be only spaces.
    @field_validator('village')
    @classmethod
    def required_village(cls, value):
        if not value:
            raise ValueError('Enter the village or town.')
        return value

    # Surname must not be only spaces.
    @field_validator('surname')
    @classmethod
    def required_surname(cls, value):
        if not value:
            raise ValueError('Enter the surname.')
        return value

    # Keeps a 10-digit Indian mobile number; a +91, 91 or 0 in front is removed.
    @field_validator('phone_number')
    @classmethod
    def normalize_mobile(cls, value):
        value = value.strip()
        if not re.fullmatch(r'\+?[0-9 ()-]+', value):
            raise ValueError('Enter a 10-digit mobile number.')
        digits = re.sub(r'[^0-9]', '', value)
        digits = re.sub(r'^(91|0)(?=[0-9]{10}$)', '', digits)
        if not re.fullmatch(r'[6-9][0-9]{9}', digits):
            raise ValueError('Enter a 10-digit mobile number.')
        return digits

    # Aadhaar is optional; when given it must be exactly 4 digits.
    @field_validator('aadhaar_last4')
    @classmethod
    def valid_aadhaar_last4(cls, value):
        if value is None or not value.strip():
            return None
        value = value.strip()
        if not re.fullmatch(r'[0-9]{4}', value):
            raise ValueError('Enter only the last 4 digits of Aadhaar, or leave it empty.')
        return value

    # Exactly one of date of birth or estimated birth year, within 130 years.
    @model_validator(mode='after')
    def birth_details(self):
        today = clinic_today()
        if (self.date_of_birth is None) == (self.estimated_birth_year is None):
            raise ValueError('Provide a date of birth or an estimated birth year, not both.')
        if self.date_of_birth is not None:
            if self.date_of_birth > today or self.date_of_birth.year < today.year - 130:
                raise ValueError(
                    'Check the date of birth; it must be within the last 130 birth years.'
                )
        elif not today.year - 130 <= self.estimated_birth_year <= today.year:
            raise ValueError('Check the estimated birth year.')
        return self


# New patient: adds a retry ID and the "different person" confirmation.
class PatientCreate(PatientDetails):
    registration_request_id: UUID
    allow_possible_duplicate: bool = Field(default=False, strict=True)


# Edit: adds the record version that was read.
class PatientUpdate(PatientDetails):
    expected_version: int = Field(ge=1, strict=True)
