"""Shared setup for the project's tests.

Every part's test file starts the same way:

    from testkit import AppTestCase

``AppTestCase`` boots the whole assembled project once and gives each test its
own empty database, so a test never sees another test's rows.

The settings below are assigned on the config module on purpose: config values
are read when they are used, so a test can point the project at a throwaway
database without reloading anything.
"""
import atexit
import os
import tempfile
import unittest
import uuid
from pathlib import Path

_temp_directory = tempfile.TemporaryDirectory(prefix="bloodnet-tests-")
atexit.register(_temp_directory.cleanup)

os.environ["APP_ENV"] = "development"
os.environ["DATABASE_PATH"] = str(Path(_temp_directory.name) / "bootstrap.db")
os.environ["ADMIN_USERNAME"] = "test-admin"
os.environ["ADMIN_PASSWORD"] = "test-admin-password"
os.environ["STAFF_PASSWORD"] = "test-staff-password"
os.environ.pop("DATABASE_URL", None)

import config  # noqa: E402  (the environment has to be set first)

config.APP_ENV = "development"
config.IS_PRODUCTION = False
config.IS_POSTGRES = False
config.DATABASE_PATH = Path(_temp_directory.name) / "bootstrap.db"
config.ADMIN_USERNAME = "test-admin"
config.ADMIN_PASSWORD = "test-admin-password"
config.STAFF_PASSWORD = "test-staff-password"
config.ADMIN_RECOVERY_EMAIL = ""

from flask.testing import FlaskClient  # noqa: E402

import app as application  # noqa: E402

application.app.config["TESTING"] = True


class CsrfAwareClient(application.app.test_client_class or FlaskClient):
    """A test client that behaves like a page: it holds and sends the token.

    The project refuses a request that changes something without the token, so
    the client fetches one the first time it is used and adds the header to
    every request, exactly as static/js/csrf.js does in the browser.
    """

    def open(self, *args, **kwargs):
        if not getattr(self, "_fetching_token", False):
            if self.get_cookie("csrf_token") is None:
                self._fetching_token = True
                try:
                    super().open("/api/csrf-token")
                finally:
                    self._fetching_token = False
            cookie = self.get_cookie("csrf_token")
            if cookie is not None:
                headers = dict(kwargs.pop("headers", None) or {})
                headers.setdefault("X-CSRF-Token", cookie.value)
                kwargs["headers"] = headers
        return super().open(*args, **kwargs)


application.app.test_client_class = CsrfAwareClient

TEST_ADMIN_USERNAME = "test-admin"
TEST_ADMIN_PASSWORD = "test-admin-password"
TEST_PASSWORD = "test-password-8"


class AppTestCase(unittest.TestCase):
    def setUp(self):
        config.DATABASE_PATH = Path(
            _temp_directory.name,
            "{}.db".format(uuid.uuid4().hex),
        )
        application.init_db()
        self.client = application.app.test_client()
        self.login_admin()

    def login_admin(self):
        self.client.post("/api/logout")
        response = self.client.post(
            "/api/login",
            json={
                "username": TEST_ADMIN_USERNAME,
                "password": TEST_ADMIN_PASSWORD,
            },
        )
        self.assertEqual(response.status_code, 200, response.get_json())

    def logout(self):
        self.client.post("/api/logout")

    def register_and_approve(self, email, name, role, phone):
        self.login_admin()
        response = self.client.post(
            "/api/register",
            json={
                "email": email,
                "name": name,
                "password": TEST_PASSWORD,
                "phone": phone,
                "role": role,
            },
        )
        self.assertEqual(response.status_code, 201, response.get_json())

        pending_users = self.client.get("/api/admin/dashboard").get_json()[
            "pendingUsers"
        ]
        user = next(user for user in pending_users if user["username"] == email)
        self.assertEqual(user["organization_name"], name)
        self.assertEqual(user["phone"], phone)
        response = self.client.post(
            "/api/admin/users/{}/approve".format(user["user_id"])
        )
        self.assertEqual(response.status_code, 200)
        return user

    def login(self, email, role=None):
        self.client.post("/api/logout")
        payload = {"username": email, "password": TEST_PASSWORD}
        if role:
            payload["accountRole"] = role
        response = self.client.post("/api/login", json=payload)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response
