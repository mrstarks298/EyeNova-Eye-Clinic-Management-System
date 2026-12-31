"""Verified user identity, one-clinic resolution and doctor permission checks."""

import copy
import hashlib
import time

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from ..core import supabase_client as db
from ..core.supabase_client import AuthApiError

bearer_scheme = HTTPBearer(auto_error=False)

# A checked login is remembered for a short time, so that Supabase is not asked on every click.
# A disabled account or a logged-out token can therefore still work for this many seconds.
REMEMBER_SECONDS = 60
MOST_REMEMBERED = 500
# Kept only in the server's memory: hash of the token -> (time to forget, account).
_remembered = {}


# Empties the memory, so that the next request is checked with Supabase again.
def forget_logins():
    _remembered.clear()


# The account remembered for this token, or None.
def recall(key):
    entry = _remembered.get(key)
    if entry is None or entry[0] <= time.monotonic():
        return None
    # A copy, so that a request cannot change what the next one receives.
    return copy.deepcopy(entry[1])


# Stores a successfully checked account.
def remember(key, account):
    if len(_remembered) >= MOST_REMEMBERED:
        _remembered.clear()
    _remembered[key] = (time.monotonic() + REMEMBER_SECONDS, copy.deepcopy(account))


# Finds the one active clinic and role of a user; refuses anything else.
def resolve_account_clinic(user_id):
    """Use only the verified identity; never a tenant supplied by the browser."""
    admin = db.new_client(db.SECRET_KEY)
    memberships = (
        admin.table("auth_memberships")
        .select("tenant_id,role,is_active,saas_tenants!inner(id,tenant_name,is_active)")
        .eq("user_id", str(user_id))
        .execute()
        .data
    )
    # Count inactive rows too: an account cannot belong to a second clinic.
    if len(memberships) != 1:
        raise HTTPException(
            403, "Account must belong to exactly one clinic. Contact your clinic administrator."
        )
    membership = memberships[0]
    clinic = membership["saas_tenants"]
    if not membership["is_active"] or not clinic["is_active"]:
        raise HTTPException(403, "Your clinic access is inactive.")
    if membership["role"] not in ("doctor", "staff") or membership["tenant_id"] != clinic["id"]:
        raise HTTPException(403, "Your clinic account configuration is invalid.")
    return {
        "clinic": {"id": clinic["id"], "tenant_name": clinic["tenant_name"]},
        "role": membership["role"],
        # Retained for earlier API consumers; always exactly one authorized entry.
        "memberships": memberships,
    }


# The one answer for a missing, wrong or ended token.
def unauthorized():
    return HTTPException(
        status_code=401,
        detail="Invalid or expired access token. Please log in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )


# Asks Supabase who the token belongs to, then reads their profile, clinic and role.
def fetch_account(token):
    # Each request gets its own client.
    client = db.new_client(db.PUBLISHABLE_KEY)
    # Validate the token with Supabase Auth.
    result = client.auth.get_user(token)
    if result.user is None:
        raise unauthorized()
    user_id = str(result.user.id)
    # Database requests now run as this user, so Row Level Security still applies.
    client.postgrest.auth(token)
    profiles = (
        client.table("auth_users")
        .select("id,login_id,full_name,is_active")
        .eq("id", user_id)
        .eq("is_active", True)
        .limit(1)
        .execute()
        .data
    )
    if not profiles:
        raise HTTPException(403, "Your application account is unavailable or inactive.")
    return {
        "user": {key: profiles[0][key] for key in ("id", "login_id", "full_name")},
        **resolve_account_clinic(user_id),
    }


# Turns a failed check into the answer for the browser.
def check_error(exc):
    if isinstance(exc, AuthApiError):
        if exc.status == 429:
            return HTTPException(429, "Too many requests. Try again later.")
        if exc.status >= 500:
            return HTTPException(503, "Authentication service unavailable.")
        return unauthorized()
    return HTTPException(503, "Account verification unavailable. Check backend configuration.")


# Returns the signed-in user with clinic and role. Used by every protected route.
def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
):
    if credentials is None:
        raise unauthorized()
    token = credentials.credentials
    key = hashlib.sha256(token.encode()).hexdigest()
    account = recall(key)
    if account:
        return account
    try:
        account = fetch_account(token)
    except HTTPException:
        raise
    except Exception as exc:
        raise check_error(exc) from None
    # Only a successful check reaches this line; failures are never remembered.
    remember(key, account)
    return account


# Allows staff only; gives a database client limited to what that user may see.
def get_staff_context(current_user=Depends(get_current_user), credentials=Depends(bearer_scheme)):
    """A verified staff identity plus a fresh client that keeps RLS effective."""
    if current_user['role'] != 'staff':
        raise HTTPException(403, 'Only clinic staff can manage visits and the queue.')
    client = db.user_client(credentials.credentials)
    return {'client': client, 'tenant_id': current_user['clinic']['id']}


# The same for doctor routes: the database checks the doctor again with their own token.
def get_doctor_context(current_user=Depends(get_current_user), credentials=Depends(bearer_scheme)):
    clinic_id = require_clinic_doctor(current_user)
    return {'client': db.user_client(credentials.credentials), 'tenant_id': clinic_id}


# Allows the clinic doctor only and returns the clinic ID.
def require_clinic_doctor(current_user):
    # get_current_user resolved this clinic from the verified identity.
    if current_user["role"] != "doctor":
        raise HTTPException(403, "Only a doctor in this clinic can manage staff.")
    return current_user["clinic"]["id"]
