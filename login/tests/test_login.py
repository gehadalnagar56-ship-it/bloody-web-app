"""Tests for the login part: accounts, sessions, password reset."""
import sqlite3
from unittest import mock

import config
from login import mail as login_mail
from testkit import AppTestCase, TEST_PASSWORD


class LoginTests(AppTestCase):
    def test_guest_has_no_session(self):
        guest = self.client
        self.client.post("/api/logout")
        self.assertEqual(guest.get("/api/session").get_json(), {"authenticated": False})

        guest.post(
            "/api/login",
            json={"username": "test-admin", "password": "test-admin-password"},
        )
        body = guest.get("/api/session").get_json()
        self.assertTrue(body["authenticated"])
        self.assertEqual(body["role"], "System_Admin")

        guest.post("/api/logout")
        self.assertEqual(guest.get("/api/session").get_json(), {"authenticated": False})

    def test_landing_page_is_public(self):
        self.client.post("/api/logout")
        response = self.client.get("/")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn("/static/login/css/style.css", response.get_data(as_text=True))
        finally:
            response.close()

    def test_wrong_password_is_rejected_even_when_unicode(self):
        guest = self.client
        guest.post("/api/logout")
        response = guest.post(
            "/api/login",
            json={"username": "system_admin", "password": "كلمة١"},
        )
        self.assertEqual(response.status_code, 401)
        valid = guest.post(
            "/api/login",
            json={"username": "system_admin", "password": config.DEMO_ACCOUNTS["system_admin"][0]},
        )
        self.assertEqual(valid.status_code, 200)

    def test_registration_rejects_invalid_contact_data(self):
        response = self.client.post(
            "/api/register",
            json={
                "email": "not-an-email",
                "name": "Hospital",
                "password": "short",
                "phone": "123",
                "role": "Hospital_Staff",
            },
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.post(
            "/api/register",
            json={
                "email": "someone@example.com",
                "name": "Hospital",
                "password": TEST_PASSWORD,
                "phone": "+1 202 555 0190",
                "role": "System_Admin",
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_pending_account_cannot_login_until_approved(self):
        self.client.post(
            "/api/register",
            json={
                "email": "pending@example.com",
                "name": "Pending Hospital",
                "password": TEST_PASSWORD,
                "phone": "+1 202 555 0188",
                "role": "Hospital_Staff",
            },
        )
        self.client.post("/api/logout")
        response = self.client.post(
            "/api/login",
            json={"username": "pending@example.com", "password": TEST_PASSWORD},
        )
        self.assertEqual(response.status_code, 403)

    def test_users_login_from_either_account_tab(self):
        for email, name, role, phone, selected_role, redirect in (
            ("auto-hospital@example.com", "Auto Hospital", "Hospital_Staff", "+1 202 555 0201", "donation", "/hospital"),
            ("auto-bank@example.com", "Auto Bank", "Bank_Staff", "+1 202 555 0202", "hospital", "/donation-center"),
        ):
            self.register_and_approve(email, name, role, phone)
            self.client.post("/api/logout")
            response = self.client.post(
                "/api/login",
                json={
                    "username": email,
                    "password": TEST_PASSWORD,
                    "accountRole": selected_role,
                },
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(response.get_json()["redirect"], redirect)
            self.client.post("/api/logout")

    def _patch_reset_email(self, sent_codes, recovery_email="admin-recovery@example.com"):
        return (
            mock.patch.object(config, "ADMIN_RECOVERY_EMAIL", recovery_email),
            mock.patch.object(login_mail, "is_configured", return_value=True),
            mock.patch.object(
                login_mail,
                "send_reset_code",
                side_effect=lambda recipient, code: sent_codes.append((recipient, code)),
            ),
        )

    def test_password_reset_changes_password_and_consumes_code(self):
        sent_codes = []
        email_patch, configured_patch, send_patch = self._patch_reset_email(sent_codes)
        with email_patch, configured_patch, send_patch:
            request_response = self.client.post(
                "/api/password-reset/request",
                json={"email": "admin-recovery@example.com"},
            )
            self.assertEqual(request_response.status_code, 200)
            self.assertEqual(len(sent_codes), 1)
            self.assertEqual(sent_codes[0][0], "admin-recovery@example.com")

            confirmation = {
                "email": "admin-recovery@example.com",
                "code": sent_codes[0][1],
                "new_password": "updated-admin-password",
            }
            response = self.client.post(
                "/api/password-reset/confirm",
                json=confirmation,
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(
                self.client.post(
                    "/api/password-reset/confirm",
                    json=confirmation,
                ).status_code,
                400,
            )

        guest = self.client
        guest.post("/api/logout")
        old_password_response = guest.post(
            "/api/login",
            json={
                "username": "test-admin",
                "password": "test-admin-password",
            },
        )
        self.assertEqual(old_password_response.status_code, 401)
        new_password_response = guest.post(
            "/api/login",
            json={
                "username": "test-admin",
                "password": "updated-admin-password",
            },
        )
        self.assertEqual(new_password_response.status_code, 200)

    def test_password_reset_rejects_five_wrong_codes(self):
        sent_codes = []
        email_patch, configured_patch, send_patch = self._patch_reset_email(sent_codes)
        with email_patch, configured_patch, send_patch:
            request_response = self.client.post(
                "/api/password-reset/request",
                json={"email": "admin-recovery@example.com"},
            )
            self.assertEqual(request_response.status_code, 200)
            code = sent_codes[0][1]
            wrong_code = "000000" if code != "000000" else "000001"
            for _ in range(5):
                response = self.client.post(
                    "/api/password-reset/confirm",
                    json={
                        "email": "admin-recovery@example.com",
                        "code": wrong_code,
                        "new_password": "updated-admin-password",
                    },
                )
                self.assertEqual(response.status_code, 400)

            correct_code_response = self.client.post(
                "/api/password-reset/confirm",
                json={
                    "email": "admin-recovery@example.com",
                    "code": code,
                    "new_password": "updated-admin-password",
                },
            )
            self.assertEqual(correct_code_response.status_code, 400)

    def test_password_reset_rejects_expired_code(self):
        sent_codes = []
        email_patch, configured_patch, send_patch = self._patch_reset_email(sent_codes)
        with email_patch, configured_patch, send_patch:
            request_response = self.client.post(
                "/api/password-reset/request",
                json={"email": "admin-recovery@example.com"},
            )
            self.assertEqual(request_response.status_code, 200)

            connection = sqlite3.connect(config.DATABASE_PATH)
            try:
                connection.execute(
                    "UPDATE Password_Reset_Codes SET expires_at = ?",
                    ("2000-01-01T00:00:00+00:00",),
                )
                connection.commit()
            finally:
                connection.close()

            response = self.client.post(
                "/api/password-reset/confirm",
                json={
                    "email": "admin-recovery@example.com",
                    "code": sent_codes[0][1],
                    "new_password": "updated-admin-password",
                },
            )
        self.assertEqual(response.status_code, 400)

    def test_password_reset_hides_unknown_accounts_and_requires_email_config(self):
        guest = self.client
        guest.post("/api/logout")
        unavailable = guest.post(
            "/api/password-reset/request",
            json={"email": "admin-recovery@example.com"},
        )
        self.assertEqual(unavailable.status_code, 503)

        with (
            mock.patch.object(login_mail, "is_configured", return_value=True),
            mock.patch.object(login_mail, "send_reset_code") as send_email,
        ):
            response = guest.post(
                "/api/password-reset/request",
                json={"email": "not-registered@example.com"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["message"],
            "If an account exists for that email, a reset code has been sent.",
        )
        send_email.assert_not_called()
