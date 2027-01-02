"""Passwords: change your own, and the doctor's way back in with a recovery code."""

import hashlib
import hmac
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Response
from postgrest.exceptions import APIError

from ..auth.routes import check_password, find_login
from ..core import supabase_client as db
from ..core.dependencies import get_current_user, require_clinic_doctor
from ..core.supabase_client import AuthApiError
from .schemas import ForgotPassword, OwnPassword, ConfirmPassword

router = APIRouter(prefix='/api', tags=['Passwords'])

# Letters and digits that are not easily mistaken for each other (no I, O, 0, 1).
CODE_LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
CODE_LENGTH = 16
TABLE = 'clinic_recovery_codes'


# 16 random characters, written in groups of four.
def new_code():
    letters = ''.join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))
    return '-'.join(letters[i : i + 4] for i in range(0, CODE_LENGTH, 4))


# Spaces, dashes and small letters do not matter when the code is typed.
def code_hash(code):
    plain = re.sub(r'[^A-Z0-9]', '', code.upper())
    return hashlib.sha256(plain.encode()).hexdigest()


def wrong_code():
    return HTTPException(422, 'The User ID or recovery code is not correct.')


def failed(exc):
    if isinstance(exc, APIError) and exc.code in ('42P01', 'PGRST205'):
        return HTTPException(503, 'Recovery codes are not ready. Apply SQL migration 028.')
    if isinstance(exc, AuthApiError):
        if exc.status == 429:
            return HTTPException(429, 'Too many attempts. Try again later.')
        if getattr(exc, 'code', None) in ('weak_password', 'validation_failed', 'same_password'):
            return HTTPException(422, 'Choose a different, stronger password.')
    return HTTPException(503, 'The password service is unavailable. Try again.')


def set_password(user_id, password):
    db.new_client(db.SECRET_KEY).auth.admin.update_user_by_id(user_id, {'password': password})


# The signed-in person proves they know the current password.
def confirm_password(user, password):
    try:
        profile, email = find_login(user['login_id'])
        check_password(email, password, profile['id'])
    except AuthApiError as exc:
        if exc.status == 429:
            raise failed(exc) from None
        raise HTTPException(422, 'The current password is not correct.') from None
    except HTTPException:
        raise HTTPException(422, 'The current password is not correct.') from None
    except Exception as exc:
        raise failed(exc) from None


# Replaces the person's code with a new one. Only its hash is stored.
def store_new_code(user_id):
    code = new_code()
    row = {'user_id': user_id, 'code_hash': code_hash(code)}
    db.new_client(db.SECRET_KEY).table(TABLE).upsert(row).execute()
    return code


# POST: change your own password.
@router.post('/account/password')
def change_password(body: OwnPassword, response: Response, user=Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    confirm_password(user['user'], body.current_password.get_secret_value())
    try:
        set_password(user['user']['id'], body.new_password.get_secret_value())
    except Exception as exc:
        raise failed(exc) from None
    return {'changed': True}


# POST: a new recovery code for the doctor. It is shown this once.
@router.post('/account/recovery-code')
def recovery_code(body: ConfirmPassword, response: Response, user=Depends(get_current_user)):
    response.headers['Cache-Control'] = 'no-store'
    require_clinic_doctor(user)
    confirm_password(user['user'], body.current_password.get_secret_value())
    try:
        return {'recovery_code': store_new_code(user['user']['id'])}
    except Exception as exc:
        raise failed(exc) from None


# The ID of the active doctor with this User ID and this code, or None.
def doctor_with_code(login_id, code):
    admin = db.new_client(db.SECRET_KEY)
    profiles = (
        admin.table('auth_users')
        .select('id,is_active,auth_memberships!inner(role,is_active)')
        .eq('login_id', login_id)
        .limit(1)
        .execute()
        .data
    )
    if not profiles or not profiles[0]['is_active']:
        return None
    memberships = profiles[0]['auth_memberships']
    if not any(m['role'] == 'doctor' and m['is_active'] for m in memberships):
        return None
    user_id = profiles[0]['id']
    rows = admin.table(TABLE).select('code_hash').eq('user_id', user_id).limit(1).execute().data
    if rows and hmac.compare_digest(rows[0]['code_hash'], code_hash(code)):
        return user_id
    return None


# POST (no login): a new password with the recovery code. The code works once; a new one is given.
@router.post('/auth/forgot')
def forgot_password(body: ForgotPassword, response: Response):
    response.headers['Cache-Control'] = 'no-store'
    try:
        user_id = doctor_with_code(body.login_id.strip().lower(), body.recovery_code)
        if not user_id:
            raise wrong_code()
        set_password(user_id, body.new_password.get_secret_value())
        return {'recovery_code': store_new_code(user_id)}
    except HTTPException:
        raise
    except Exception as exc:
        raise failed(exc) from None
