"""What the password screens send. SecretStr keeps passwords out of logs."""

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr


# A new password needs 8 characters with a letter and a number.
def strong(value):
    password = value.get_secret_value()
    long_enough = 8 <= len(password) <= 128
    if not long_enough or not re.search(r'[A-Za-z]', password) or not re.search(r'[0-9]', password):
        raise ValueError('The new password needs 8 characters with a letter and a number.')
    return value


NewPassword = Annotated[SecretStr, AfterValidator(strong)]


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ConfirmPassword(Strict):
    current_password: SecretStr = Field(min_length=1, max_length=1024)


class OwnPassword(ConfirmPassword):
    new_password: NewPassword


class ResetPassword(Strict):
    new_password: NewPassword


class Active(Strict):
    is_active: bool = Field(strict=True)


class ForgotPassword(Strict):
    login_id: str = Field(min_length=1, max_length=100)
    recovery_code: str = Field(min_length=1, max_length=40)
    new_password: NewPassword
