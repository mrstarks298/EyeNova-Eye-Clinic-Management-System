"""Public doctor/clinic registration; staff are created only by signed-in doctors."""

import logging
import re
from uuid import uuid4
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, ValidationError, field_validator
from postgrest.exceptions import APIError
from starlette.concurrency import run_in_threadpool
from ..core import supabase_client as db
from ..core.requests import read_json_body
from ..staff.routes import StaffCreateRequest
from ..clinic.routes import normalize_clinic_logo, MAX_LOGO_REQUEST_BYTES
from ..core.supabase_client import AuthApiError

router = APIRouter(prefix="/api/auth")
logger = logging.getLogger("eyenova.registration")


# Fields of the doctor signup form (name, User ID and password come from StaffCreateRequest).
class RegistrationRequest(StaffCreateRequest):
    clinic_name: str = Field(min_length=1, max_length=150)
    clinic_address: str = Field(default="", max_length=1000)
    clinic_phone_number: str = Field(default="", max_length=25)
    logo_base64: str | None = Field(default=None, max_length=1_398_140)

    # Removes extra spaces from clinic fields.
    @field_validator("clinic_name", "clinic_address", "clinic_phone_number")
    @classmethod
    def clean_clinic_field(cls, value):
        return value.strip()

    # Clinic name must not be empty.
    @field_validator("clinic_name")
    @classmethod
    def nonblank_clinic(cls, value):
        if not value:
            raise ValueError("Enter your clinic or hospital name.")
        return value

    # Clinic phone, if given, must have 7 to 15 digits.
    @field_validator("clinic_phone_number")
    @classmethod
    def valid_phone(cls, value):
        if value and (
            not re.fullmatch(r"\+?[0-9 ()-]+", value)
            or not 7 <= len(re.sub(r"\D", "", value)) <= 15
        ):
            raise ValueError("Enter a phone number with 7–15 digits.")
        return value


# Removes what a failed signup had already created.
def cleanup_registration(admin, user_id, clinic_id):
    """Compensate only this attempt's generated records; never delete existing accounts."""
    try:
        admin.auth.admin.delete_user(user_id)
    except Exception:
        logger.error(
            "Registration cleanup needs reconciliation: user=%s clinic=%s", user_id, clinic_id
        )
        for table, identity in (("auth_users", user_id), ("saas_tenants", clinic_id)):
            try:
                admin.table(table).update({"is_active": False}).eq("id", identity).execute()
            except Exception:
                logger.error("Registration deactivation failed: table=%s id=%s", table, identity)
        return
    try:
        admin.table("saas_tenants").delete().eq("id", clinic_id).execute()
    except Exception:
        logger.error("Registration clinic cleanup failed: clinic=%s", clinic_id)
        try:
            admin.table("saas_tenants").update({"is_active": False}).eq("id", clinic_id).execute()
        except Exception:
            logger.error("Registration clinic deactivation failed: clinic=%s", clinic_id)


# Stops the signup before anything is created: the database must be ready and the User ID free.
def check_can_register(admin, login_id):
    admin.table("saas_tenants").select("id,address,phone_number,logo_base64").limit(1).execute()
    if admin.table("auth_users").select("id").eq("login_id", login_id).limit(1).execute().data:
        raise HTTPException(409, "This User ID is already in use. Choose another.")


# Creates the doctor's login in Supabase Auth and returns its ID.
def create_login(admin, password):
    identity = admin.auth.admin.create_user(
        {
            "email": f"doctor-{uuid4().hex}@accounts.eyenova.invalid",
            "password": password,
            "email_confirm": True,
        }
    ).user
    if not identity:
        raise RuntimeError("No identity returned")
    return str(identity.id)


# Inserts the clinic, the doctor's profile and the membership that joins the two.
def create_clinic_records(admin, user_id, clinic_id, body, logo):
    clinic = {
        "id": clinic_id,
        "tenant_name": body.clinic_name,
        "tenant_slug": "clinic_" + uuid4().hex,
        "address": body.clinic_address or None,
        "phone_number": body.clinic_phone_number or None,
        "logo_base64": logo,
        "is_active": True,
    }
    profile = {
        "id": user_id,
        "login_id": body.login_id,
        "full_name": body.full_name,
        "is_active": True,
    }
    membership = {"tenant_id": clinic_id, "user_id": user_id, "role": "doctor", "is_active": True}
    admin.table("saas_tenants").insert(clinic).execute()
    admin.table("auth_users").insert(profile).execute()
    admin.table("auth_memberships").insert(membership).execute()


# Turns a failed signup into the answer for the browser.
def registration_error(exc):
    if isinstance(exc, APIError):
        if exc.code == "23505":
            return HTTPException(409, "This User ID is already in use. Choose another.")
        if exc.code in ("42703", "PGRST204", "PGRST200"):
            return HTTPException(
                503,
                "Registration storage is not ready. Apply SQL migrations 002 and 003, then try again.",
            )
    if isinstance(exc, AuthApiError):
        if exc.status == 429:
            return HTTPException(429, "Too many registration attempts. Try again later.")
        if getattr(exc, "code", None) in ("weak_password", "validation_failed"):
            return HTTPException(422, "Password does not meet the configured account policy.")
    return HTTPException(
        503,
        "Registration unavailable. Try signing in before retrying if your connection was interrupted.",
    )


# Creates the login, clinic, profile and doctor membership; cleans up if a step fails.
def register_doctor(body):
    # Validate the actual image before creating any account or clinic records.
    logo = normalize_clinic_logo(body.logo_base64) if body.logo_base64 else None
    clinic_id = str(uuid4())
    user_id = None
    admin = None
    try:
        admin = db.new_client(db.SECRET_KEY)
        check_can_register(admin, body.login_id)
        user_id = create_login(admin, body.password.get_secret_value())
        create_clinic_records(admin, user_id, clinic_id, body, logo)
    except Exception as exc:
        if user_id:
            cleanup_registration(admin, user_id, clinic_id)
        if isinstance(exc, HTTPException):
            raise
        raise registration_error(exc) from None
    return {
        "message": "Account created. Sign in with your User ID and password.",
        "user": {"id": user_id, "login_id": body.login_id, "full_name": body.full_name},
        "clinic": {"id": clinic_id, "tenant_name": body.clinic_name},
        "role": "doctor",
    }


# POST /api/auth/register: checks the request size and fields, then registers the doctor.
@router.post(
    "/register",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": RegistrationRequest.model_json_schema()}},
        }
    },
)
async def register(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    raw = await read_json_body(
        request,
        MAX_LOGO_REQUEST_BYTES,
        "Send registration as JSON.",
        "Registration is too large. Use a logo no larger than 1 MB.",
    )
    try:
        body = RegistrationRequest.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(
            422,
            "Check the required fields, User ID, phone number and password. Extra fields are not accepted.",
        ) from None
    return await run_in_threadpool(register_doctor, body)
