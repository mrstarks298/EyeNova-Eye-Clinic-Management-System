"""Shared password login for doctors/staff and authenticated account lookup."""

import re
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, SecretStr
from ..core import supabase_client as db
from ..core.supabase_client import AuthApiError
from ..core.dependencies import get_current_user, resolve_account_clinic

router = APIRouter(prefix="/api/auth")


# Fields the login request must contain.
class LoginRequest(BaseModel):
    login_id: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=1, max_length=1024)


# One answer for every wrong User ID or password, so that nobody learns which was wrong.
def invalid_login():
    return HTTPException(status_code=401, detail="Invalid user ID or password.")


# The active profile with this User ID, and the e-mail alias Supabase Auth knows it by.
def find_login(login_id):
    # Server-only client for application-profile lookups.
    admin = db.new_client(db.SECRET_KEY)
    profiles = (
        admin.table("auth_users")
        .select("id,login_id,full_name,is_active")
        .eq("login_id", login_id)
        .limit(1)
        .execute()
        .data
    )
    if not profiles or not profiles[0]["is_active"]:
        raise invalid_login()
    # public.auth_users.id must equal the managed Auth user's ID.
    identity = admin.auth.admin.get_user_by_id(profiles[0]["id"]).user
    if not identity or not identity.email:
        raise invalid_login()
    return profiles[0], identity.email


# Lets Supabase check the password and returns the new session.
def check_password(email, password, user_id):
    # Separate client for this user's password verification.
    auth = db.new_client(db.PUBLISHABLE_KEY)
    result = auth.auth.sign_in_with_password({"email": email, "password": password})
    if not result.session or not result.user or str(result.user.id) != user_id:
        raise invalid_login()
    return result.session


# Turns a failed login into the answer for the browser, without internal details.
def login_error(exc):
    if isinstance(exc, AuthApiError):
        if exc.status == 429:
            return HTTPException(429, "Too many attempts. Try again later.")
        if exc.status >= 500:
            return HTTPException(503, "Authentication service unavailable.")
        return invalid_login()
    return HTTPException(503, "Login service unavailable. Check backend configuration.")


# POST /api/auth/login: checks User ID and password; returns token, user, clinic and role.
@router.post("/login")
def login(body: LoginRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    # Normalize the user ID only. Preserve the password exactly.
    login_id = body.login_id.strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,29}", login_id):
        raise invalid_login()
    try:
        profile, email = find_login(login_id)
        session = check_password(email, body.password.get_secret_value(), profile["id"])
        clinic_context = resolve_account_clinic(profile["id"])
        return {
            "access_token": session.access_token,
            "token_type": "bearer",
            "expires_in": session.expires_in,
            "user": {key: profile[key] for key in ("id", "login_id", "full_name")},
            **clinic_context,
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise login_error(exc) from None


# GET /api/auth/me: returns the signed-in user, clinic and role.
@router.get("/me")
def get_my_account(
    response: Response,
    current_user: dict = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "no-store"
    return current_user
