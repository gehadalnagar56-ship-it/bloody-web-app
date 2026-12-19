"""Tests for the CSV exports and the security work: CSRF, lockout, the language switch."""
import csv
import io
import pathlib

import config
from data.db import get_db
from testkit import AppTestCase, application

BANK_EMAIL = "bank-one@example.com"
HOSPITAL_EMAIL = "hospital-one@example.com"


class ExportTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )
        self.register_and_approve(
            BANK_EMAIL,
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        self.login(HOSPITAL_EMAIL)
        self.client.post(
            "/api/hospital/requests",
            json={"bloodType": "O-", "quantity": 2, "urgency": "urgent"},
        )
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/donors",
            json={"name": "Export Donor", "bloodType": "O-"},
        )
        self.login_admin()

    def rows(self, kind):
        response = self.client.get("/api/admin/export/{}.csv".format(kind))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/csv")
        self.assertIn(
            'attachment; filename="{}.csv"'.format(kind),
            response.headers["Content-Disposition"],
        )
        text = response.get_data(as_text=True)
        return list(csv.reader(io.StringIO(text)))

    def test_requests_export_has_a_header_and_the_rows(self):
        table = self.rows("requests")
        self.assertEqual(
            table[0],
            ["request_id", "hospital_name", "blood_type", "quantity", "urgency",
             "status", "request_date", "accepted_by"],
        )
        self.assertEqual(len(table), 2)
        self.assertEqual(table[1][1], "Hospital One")
        self.assertEqual(table[1][2], "O-")
        self.assertEqual(table[1][4], "urgent")

    def test_stock_export_lists_both_sides(self):
        table = self.rows("stock")
        self.assertEqual(table[0], ["organization", "city", "blood_type", "quantity"])
        self.assertTrue(any(row[0] == "Blood Center One" for row in table[1:]))
        self.assertTrue(any(row[0] == "Hospital One" for row in table[1:]))

    def test_donors_export_says_who_is_eligible(self):
        table = self.rows("donors")
        self.assertEqual(
            table[0],
            ["donor_id", "donor_name", "phone", "blood_type", "last_donation_date", "eligible"],
        )
        donor = next(row for row in table[1:] if row[1] == "Export Donor")
        self.assertEqual(donor[3], "O-")
        self.assertEqual(donor[5], "yes")

    def test_an_unknown_export_is_a_404(self):
        self.assertEqual(
            self.client.get("/api/admin/export/secrets.csv").status_code,
            404,
        )

    def test_exports_are_admin_only(self):
        self.login(BANK_EMAIL)
        for kind in ("requests", "stock", "donors"):
            self.assertEqual(
                self.client.get("/api/admin/export/{}.csv".format(kind)).status_code,
                403,
                kind,
            )


class CsrfTests(AppTestCase):
    def test_a_post_without_the_token_is_refused(self):
        response = self.client.post(
            "/api/hospital/requests",
            json={"bloodType": "A+", "quantity": 1},
            headers={"X-CSRF-Token": ""},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("token", response.get_json()["message"].lower())

    def test_a_post_with_a_wrong_token_is_refused(self):
        response = self.client.post(
            "/api/login",
            json={"username": "nobody", "password": "whatever"},
            headers={"X-CSRF-Token": "not-the-token"},
        )
        self.assertEqual(response.status_code, 400)

    def test_a_post_with_the_token_goes_through(self):
        self.login_admin()
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 200)

    def test_the_token_endpoint_hands_out_a_cookie(self):
        client = application.app.test_client()
        body = client.get("/api/csrf-token").get_json()
        self.assertTrue(body["csrf_token"])
        self.assertIsNotNone(client.get_cookie("csrf_token"))

    def test_reading_a_page_needs_no_token(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_the_token_survives_a_logout(self):
        self.login_admin()
        before = self.client.get_cookie("csrf_token").value
        self.client.post("/api/logout")
        self.assertEqual(self.client.get_cookie("csrf_token").value, before)

    def test_every_page_loads_the_token_script(self):
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )
        self.register_and_approve(
            BANK_EMAIL,
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        for path, email in (
            ("/", None),
            ("/admin", None),
            ("/hospital", HOSPITAL_EMAIL),
            ("/donation-center", BANK_EMAIL),
        ):
            if email:
                self.login(email)
            else:
                self.login_admin()
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn("/shared/js/csrf.js", html, path)
        self.assertEqual(
            self.client.get("/shared/js/csrf.js").status_code,
            200,
        )


class LoginLockoutTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )

    def attempt(self, password):
        return self.client.post(
            "/api/login",
            json={"username": HOSPITAL_EMAIL, "password": password},
        )

    def test_five_failures_lock_the_username(self):
        for _ in range(5):
            self.assertEqual(self.attempt("wrong-password").status_code, 401)

        response = self.attempt("wrong-password")
        self.assertEqual(response.status_code, 429)
        self.assertIn("minutes", response.get_json()["message"])

    def test_the_right_password_is_refused_while_locked(self):
        for _ in range(5):
            self.attempt("wrong-password")
        from testkit import TEST_PASSWORD

        self.assertEqual(self.attempt(TEST_PASSWORD).status_code, 429)

    def test_the_lock_is_stored_in_the_database(self):
        for _ in range(5):
            self.attempt("wrong-password")

        connection = get_db()
        try:
            row = connection.execute(
                "SELECT failures, locked_until FROM Login_Attempts "
                "WHERE attempt_key = ?",
                (HOSPITAL_EMAIL,),
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(row)
        self.assertEqual(row["failures"], 5)
        self.assertIsNotNone(row["locked_until"])

    def test_a_good_login_clears_the_failures(self):
        self.attempt("wrong-password")
        self.attempt("wrong-password")
        from testkit import TEST_PASSWORD

        self.assertEqual(self.attempt(TEST_PASSWORD).status_code, 200)

        connection = get_db()
        try:
            row = connection.execute(
                "SELECT failures FROM Login_Attempts WHERE attempt_key = ?",
                (HOSPITAL_EMAIL,),
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNone(row)

    def test_a_different_account_is_not_locked(self):
        for _ in range(5):
            self.attempt("wrong-password")
        response = self.client.post(
            "/api/login",
            json={"username": "test-admin", "password": "test-admin-password"},
        )
        self.assertEqual(response.status_code, 200)


class LanguageSwitchTests(AppTestCase):
    def test_every_page_loads_the_switch(self):
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )
        self.register_and_approve(
            BANK_EMAIL,
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        for path, email in (
            ("/", None),
            ("/admin", None),
            ("/hospital", HOSPITAL_EMAIL),
            ("/donation-center", BANK_EMAIL),
        ):
            if email:
                self.login(email)
            else:
                self.login_admin()
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn("/shared/js/i18n.js", html, path)
        self.assertEqual(self.client.get("/shared/js/i18n.js").status_code, 200)

    def test_the_arabic_dictionary_covers_the_navigation(self):
        script = pathlib.Path(
            config.BASE_DIR / "static" / "js" / "i18n.js"
        ).read_text(encoding="utf-8")
        for label in ("Dashboard", "Requests", "Donors", "Status", "Eligibility"):
            self.assertIn('"{}"'.format(label), script)


class WorkflowTests(AppTestCase):
    def test_the_ci_workflow_runs_the_suite(self):
        workflow = pathlib.Path(
            config.BASE_DIR / ".github" / "workflows" / "tests.yml"
        )
        self.assertTrue(workflow.exists())
        text = workflow.read_text(encoding="utf-8")
        self.assertIn("pytest", text)
        self.assertIn("pull_request", text)

    def test_the_readme_carries_the_badge(self):
        readme = pathlib.Path(config.BASE_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("actions/workflows/tests.yml/badge.svg", readme)
