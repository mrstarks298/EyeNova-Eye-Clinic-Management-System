"""The doctor creates, lists, disables and resets the staff logins of their own clinic."""

import logging
import re
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from postgrest.exceptions import APIError as DatabaseAPIError
from ..core import supabase_client as db
from ..core.supabase_client import AuthApiError
from ..core.dependencies import forget_logins, get_current_user, require_clinic_doctor
from ..accounts.schemas import Active, ResetPassword

router = APIRouter(prefix="/api/staff")
logger = logging.getLogger("eyenova.accounts")


# Fields needed to create a staff account.
class StaffCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=150)
    login_id: str = Field(min_length=3, max_length=30)
    password: SecretStr = Field(min_length=8, max_length=128)

    # Full name must not be empty.
    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("Enter the staff member's full name.")
        return value

    # User ID: 3 to 30 lower case letters, numbers or underscores, starting with a letter.
    @field_validator("login_id")
    @classmethod
    def validate_login_id(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]{2,29}", value):
            raise ValueError(
                "Use 3–30 lowercase letters, numbers or underscores; start with a letter."
            )
        return value

    # Password needs a letter and a number (length is checked above).
    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        password = value.get_secret_value()
        if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
            raise ValueError("Password must include a letter and a number.")
        return value


# GET /api/staff: doctor lists the staff of their own clinic.
@router.get("")
def list_staff(
    response: Response,
    request: Request,
    current_user: dict = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    tenant_id = require_clinic_doctor(current_user)
    if "tenant_id" in request.query_params:
        raise HTTPException(400, "Clinic is determined automatically from your account.")
    try:
        admin = db.new_client(db.SECRET_KEY)
        rows = (
            admin.table("auth_memberships")
            .select("id,is_active,auth_users!inner(id,login_id,full_name,is_active,created_at)")
            .eq("tenant_id", str(tenant_id))
            .eq("role", "staff")
            .execute()
            .data
        )
        return {
            "staff": [
                {
                    "id": row["auth_users"]["id"],
                    "login_id": row["auth_users"]["login_id"],
                    "full_name": row["auth_users"]["full_name"],
                    "is_active": row["is_active"] and row["auth_users"]["is_active"],
                    "created_at": row["auth_users"]["created_at"],
                }
                for row in rows
            ]
        }
    except Exception:
        raise HTTPException(503, "Staff list unavailable. Please try again.") from None


# Removes a half-created staff account.
def cleanup_new_staff(admin, user_id):
    """Deleting the newly created Auth identity cascades its new profile/membership."""
    try:
        admin.auth.admin.delete_user(user_id)
    except Exception:
        # Never log credentials. Flag the identity for operator reconciliation.
        logger.error("Staff provisioning cleanup failed for new identity %s", user_id)
        try:
            admin.table("auth_users").update({"is_active": False}).eq("id", user_id).execute()
        except Exception:
            logger.error("Unable to deactivate incomplete profile %s", user_id)


# True when some account already uses this User ID.
def login_id_taken(admin, login_id):
    return bool(
        admin.table("auth_users").select("id").eq("login_id", login_id).limit(1).execute().data
    )


# Creates a login in Supabase Auth and returns its ID. Also used by doctor registration.
# Accounts sign in with a User ID, so Auth gets a unique alias that can receive no e-mail.
def create_login(admin, role, password):
    identity = admin.auth.admin.create_user(
        {
            "email": f"{role}-{uuid4().hex}@accounts.eyenova.invalid",
            "password": password,
            "email_confirm": True,
        }
    ).user
    if not identity:
        raise RuntimeError("No identity returned")
    return str(identity.id)


# Inserts the staff member's profile and the membership that joins them to the clinic.
def create_staff_records(admin, user_id, clinic_id, body):
    profile = {
        "id": user_id,
        "login_id": body.login_id,
        "full_name": body.full_name,
        "is_active": True,
    }
    membership = {"tenant_id": clinic_id, "user_id": user_id, "role": "staff", "is_active": True}
    admin.table("auth_users").insert(profile).execute()
    admin.table("auth_memberships").insert(membership).execute()


# Turns a failed change to a staff account into the answer for the browser.
def staff_error(exc, otherwise="Staff account could not be created. Please try again."):
    if isinstance(exc, DatabaseAPIError) and exc.code == "23505":
        return HTTPException(409, "This User ID is already in use. Choose another.")
    if isinstance(exc, AuthApiError):
        if exc.status == 429:
            return HTTPException(429, "Too many requests. Try again later.")
        if getattr(exc, "code", None) in ("weak_password", "validation_failed"):
            return HTTPException(422, "Password does not meet the configured account policy.")
    return HTTPException(503, otherwise)


# POST /api/staff: doctor creates a staff login in their own clinic.
@router.post("", status_code=201)
def create_staff(
    body: StaffCreateRequest,
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    tenant_id = require_clinic_doctor(current_user)
    created_user_id = None
    admin = None
    try:
        admin = db.new_client(db.SECRET_KEY)
        if login_id_taken(admin, body.login_id):
            raise HTTPException(409, "This User ID is already in use. Choose another.")
        created_user_id = create_login(admin, "staff", body.password.get_secret_value())
        create_staff_records(admin, created_user_id, str(tenant_id), body)
    except HTTPException:
        raise
    except Exception as exc:
        if created_user_id and admin:
            cleanup_new_staff(admin, created_user_id)
        raise staff_error(exc) from None
    return {
        "user": {"id": created_user_id, "login_id": body.login_id, "full_name": body.full_name},
        "tenant_id": str(tenant_id),
        "role": "staff",
    }


# Refuses unless this person is staff of the doctor's own clinic.
def own_staff(admin, clinic_id, user_id):
    query = admin.table("auth_memberships").select("id").eq("tenant_id", str(clinic_id))
    rows = query.eq("user_id", str(user_id)).eq("role", "staff").limit(1).execute().data
    if not rows:
        raise HTTPException(404, "That staff member was not found in your clinic.")


# PUT: the doctor gives a staff member a new password.
@router.put("/{user_id}/password")
def reset_staff_password(
    user_id: UUID,
    body: ResetPassword,
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    tenant_id = require_clinic_doctor(current_user)
    try:
        admin = db.new_client(db.SECRET_KEY)
        own_staff(admin, tenant_id, user_id)
        password = body.new_password.get_secret_value()
        admin.auth.admin.update_user_by_id(str(user_id), {"password": password})
    except HTTPException:
        raise
    except Exception as exc:
        raise staff_error(exc, "The password could not be changed. Please try again.") from None
    return {"changed": True}


# PUT: the doctor disables a staff login, or enables it again.
@router.put("/{user_id}/active")
def set_staff_active(
    user_id: UUID,
    body: Active,
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    tenant_id = require_clinic_doctor(current_user)
    change = {"is_active": body.is_active}
    try:
        admin = db.new_client(db.SECRET_KEY)
        own_staff(admin, tenant_id, user_id)
        admin.table("auth_memberships").update(change).eq("user_id", str(user_id)).execute()
        admin.table("auth_users").update(change).eq("id", str(user_id)).execute()
    except HTTPException:
        raise
    except Exception as exc:
        raise staff_error(exc, "The account could not be changed. Please try again.") from None
    # A remembered login must not keep a disabled account working.
    forget_logins()
    return {"is_active": body.is_active}
