"""Local tests with fake Supabase clients; never create a real account."""

import asyncio
import sys
import os
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

os.environ.update(
    SUPABASE_URL="https://example.supabase.co",
    SUPABASE_PUBLISHABLE_KEY="sb_publishable_placeholder",
    SUPABASE_SECRET_KEY="sb_secret_placeholder",
)
ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from backend.auth import routes as auth
from backend.staff import routes as staff
from backend.core import dependencies, supabase_client as db
from backend.app import main
from fastapi import HTTPException, Response, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

TENANT = "90ec890a-f06c-4be5-a854-b6bd022eb307"
USER = "daab34a0-e1d9-464d-a159-7441a31391c6"
DOCTOR = {
    "user": {"id": USER},
    "clinic": {"id": TENANT, "tenant_name": "EyeNova Clinic"},
    "role": "doctor",
}


def request(query=b""):
    return Request({"type": "http", "query_string": query, "headers": []})


def membership(tenant=TENANT, role="doctor", active=True, clinic_active=True):
    return {
        "tenant_id": tenant,
        "role": role,
        "is_active": active,
        "saas_tenants": {"id": tenant, "tenant_name": "EyeNova Clinic", "is_active": clinic_active},
    }


def query(data=None):
    q = Mock()
    for method in ("select", "eq", "limit", "insert", "update"):
        getattr(q, method).return_value = q
    q.execute.return_value = NS(data=data or [])
    return q


class AccountsTests(unittest.TestCase):
    def setUp(self):
        self.original = db.new_client
        self.admin = Mock()
        db.new_client = Mock(return_value=self.admin)
        self.users = query()
        self.memberships = query()
        self.admin.table.side_effect = lambda name: {
            "auth_users": self.users,
            "auth_memberships": self.memberships,
        }[name]
        self.admin.auth.admin.create_user.return_value = NS(user=NS(id=USER))
        self.body = staff.StaffCreateRequest(
            full_name="Priya Sharma", login_id="priya_staff", password="Example123"
        )

    def tearDown(self):
        db.new_client = self.original

    def test_staff_cannot_create(self):
        actor = {"clinic": {"id": TENANT}, "role": "staff"}
        with self.assertRaises(HTTPException) as caught:
            staff.create_staff(self.body, Response(), actor)
        self.assertEqual(caught.exception.status_code, 403)
        db.new_client.assert_not_called()

    def test_request_cannot_select_another_clinic(self):
        with self.assertRaises(ValidationError):
            staff.StaffCreateRequest(
                **self.body.model_dump(), tenant_id="11111111-2222-4333-8444-555555555555"
            )
        self.admin.auth.admin.create_user.assert_not_called()

    def test_staff_is_always_created_in_the_logged_in_doctors_clinic(self):
        other = "11111111-2222-4333-8444-555555555555"
        actor = {"clinic": {"id": other}, "role": "doctor"}
        result = staff.create_staff(self.body, Response(), actor)
        self.assertEqual(result["tenant_id"], other)
        self.assertEqual(self.memberships.insert.call_args.args[0]["tenant_id"], other)

    def test_role_override_is_rejected(self):
        with self.assertRaises(ValidationError):
            staff.StaffCreateRequest(**self.body.model_dump(), role="doctor")

    def test_password_and_user_id_rules(self):
        for changes in (
            {"password": "letters_only"},
            {"password": "short1"},
            {"full_name": "   "},
            {"login_id": "1invalid"},
        ):
            values = {
                "full_name": "Priya",
                "login_id": "priya",
                "password": "Example123",
                **changes,
            }
            with self.assertRaises(ValidationError):
                staff.StaffCreateRequest(**values)

    def test_create_forces_staff_role_and_does_not_return_credentials(self):
        response = Response()
        result = staff.create_staff(self.body, response, DOCTOR)
        self.assertEqual(result["role"], "staff")
        self.assertEqual(result["tenant_id"], TENANT)
        inserted = self.memberships.insert.call_args.args[0]
        self.assertEqual(inserted["role"], "staff")
        self.assertEqual(inserted["tenant_id"], TENANT)
        self.assertNotIn("password", str(result))
        self.assertNotIn("email", str(result))
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_duplicate_user_id_does_not_create_auth_identity(self):
        self.users.execute.return_value = NS(data=[{"id": USER}])
        with self.assertRaises(HTTPException) as caught:
            staff.create_staff(self.body, Response(), DOCTOR)
        self.assertEqual(caught.exception.status_code, 409)
        self.admin.auth.admin.create_user.assert_not_called()

    def test_failed_membership_cleans_up_new_auth_identity(self):
        self.memberships.execute.side_effect = RuntimeError("private DB detail")
        with self.assertRaises(HTTPException) as caught:
            staff.create_staff(self.body, Response(), DOCTOR)
        self.assertEqual(caught.exception.status_code, 503)
        self.admin.auth.admin.delete_user.assert_called_once_with(USER)
        self.assertNotIn("private DB detail", caught.exception.detail)

    def test_cleanup_failure_attempts_to_disable_profile(self):
        self.admin.auth.admin.delete_user.side_effect = RuntimeError()
        staff.cleanup_new_staff(self.admin, USER)
        self.users.update.assert_called_once_with({"is_active": False})

    def test_list_is_scoped_to_authenticated_clinic(self):
        self.memberships.execute.return_value = NS(
            data=[
                {
                    "id": "membership",
                    "is_active": True,
                    "auth_users": {
                        "id": USER,
                        "login_id": "priya",
                        "full_name": "Priya",
                        "is_active": True,
                        "created_at": "2026-12-26",
                    },
                }
            ]
        )
        result = staff.list_staff(Response(), request(), DOCTOR)
        self.assertEqual(result["staff"][0]["login_id"], "priya")
        self.memberships.eq.assert_any_call("tenant_id", TENANT)
        self.memberships.eq.assert_any_call("role", "staff")

    def test_staff_cannot_list_other_accounts(self):
        with self.assertRaises(HTTPException):
            staff.list_staff(Response(), request(), {"role": "staff", "clinic": {"id": TENANT}})
        db.new_client.assert_not_called()

    def test_list_rejects_caller_selected_tenant(self):
        with self.assertRaises(HTTPException) as caught:
            staff.list_staff(Response(), request(b"tenant_id=other"), DOCTOR)
        self.assertEqual(caught.exception.status_code, 400)
        db.new_client.assert_not_called()

    def test_one_active_membership_resolves_clinic_and_role(self):
        self.memberships.execute.return_value = NS(data=[membership()])
        context = dependencies.resolve_account_clinic(USER)
        self.assertEqual(context["clinic"]["id"], TENANT)
        self.assertEqual(context["role"], "doctor")
        self.assertEqual(len(context["memberships"]), 1)
        self.memberships.eq.assert_called_with("user_id", USER)

    def test_multiple_memberships_are_rejected_even_if_one_is_inactive(self):
        for extra in (
            membership("other"),
            membership("other", active=False),
            membership(TENANT, role="staff"),
        ):
            self.memberships.execute.return_value = NS(data=[membership(), extra])
            with self.assertRaises(HTTPException) as caught:
                dependencies.resolve_account_clinic(USER)
            self.assertEqual(caught.exception.status_code, 403)

    def test_missing_or_inactive_clinic_is_rejected(self):
        for rows in ([], [membership(active=False)], [membership(clinic_active=False)]):
            self.memberships.execute.return_value = NS(data=rows)
            with self.assertRaises(HTTPException) as caught:
                dependencies.resolve_account_clinic(USER)
            self.assertEqual(caught.exception.status_code, 403)

    def test_invalid_role_or_mismatched_clinic_is_rejected(self):
        invalid = membership()
        invalid["saas_tenants"]["id"] = "other"
        for rows in ([membership(role="admin")], [invalid]):
            self.memberships.execute.return_value = NS(data=rows)
            with self.assertRaises(HTTPException):
                dependencies.resolve_account_clinic(USER)

    def test_login_and_me_return_one_server_resolved_clinic(self):
        profile = {"id": USER, "login_id": "doctor01", "full_name": "Doctor", "is_active": True}
        self.users.execute.return_value = NS(data=[profile])
        self.memberships.execute.return_value = NS(data=[membership()])
        self.admin.auth.admin.get_user_by_id.return_value = NS(
            user=NS(email="internal@example.com")
        )
        auth_client = Mock()
        auth_client.auth.sign_in_with_password.return_value = NS(
            user=NS(id=USER), session=NS(access_token="test-token", expires_in=3600)
        )
        auth_client.auth.get_user.return_value = NS(user=NS(id=USER))
        auth_client.table.return_value = self.users
        db.new_client.side_effect = lambda key: (
            auth_client if key == db.PUBLISHABLE_KEY else self.admin
        )
        result = auth.login(
            auth.LoginRequest(login_id="doctor01", password="Example123"), Response()
        )
        self.assertEqual(result["clinic"]["id"], TENANT)
        self.assertEqual(result["role"], "doctor")
        credentials = dependencies.HTTPAuthorizationCredentials(
            scheme="Bearer", credentials="test-token"
        )
        result = dependencies.get_current_user(credentials)
        self.assertEqual(result["clinic"]["id"], TENANT)
        self.assertEqual(result["role"], "doctor")
        self.memberships.execute.return_value = NS(
            data=[membership(), membership("other", active=False)]
        )
        # A checked login is remembered for a short time; forget it to check again.
        dependencies.forget_logins()
        with self.assertRaises(HTTPException) as caught:
            dependencies.get_current_user(credentials)
        self.assertEqual(caught.exception.status_code, 403)

    def test_missing_bearer_token_is_401(self):
        with self.assertRaises(HTTPException) as caught:
            dependencies.get_current_user(None)
        self.assertEqual(caught.exception.status_code, 401)

    def test_validation_errors_do_not_echo_password(self):
        exc = RequestValidationError(
            [
                {
                    "loc": ("body", "password"),
                    "msg": "Invalid password",
                    "type": "value_error",
                    "input": "private-password",
                }
            ]
        )
        result = asyncio.run(main.safe_validation_error(None, exc))
        self.assertEqual(result.status_code, 422)
        self.assertNotIn(b"private-password", result.body)


if __name__ == "__main__":
    unittest.main()
