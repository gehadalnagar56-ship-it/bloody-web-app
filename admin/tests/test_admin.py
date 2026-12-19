"""Tests for the admin part."""
from testkit import AppTestCase, TEST_PASSWORD


class AdminTests(AppTestCase):
    def test_dashboard_and_page_are_admin_only(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/admin").status_code, 302)

        self.register_and_approve(
            "hospital-for-admin@example.com",
            "Hospital For Admin",
            "Hospital_Staff",
            "+1 202 555 0301",
        )
        self.login("hospital-for-admin@example.com")
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
        self.assertEqual(self.client.get("/admin").status_code, 302)

        self.login_admin()
        page = self.client.get("/admin")
        self.assertEqual(page.status_code, 200)
        self.assertIn("/static/admin/css/admin.css", page.get_data(as_text=True))

    def test_pending_accounts_are_listed_and_can_be_approved(self):
        self.client.post(
            "/api/register",
            json={
                "email": "waiting@example.com",
                "name": "Waiting Hospital",
                "password": TEST_PASSWORD,
                "phone": "+1 202 555 0302",
                "role": "Hospital_Staff",
            },
        )
        pending = self.client.get("/api/admin/dashboard").get_json()["pendingUsers"]
        account = next(user for user in pending if user["username"] == "waiting@example.com")
        self.assertEqual(account["account_status"], "Pending")

        response = self.client.post(
            "/api/admin/users/{}/approve".format(account["user_id"])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["account_status"], "Approved")

        self.login("waiting@example.com")
        self.assertEqual(self.client.get("/api/hospital/stock").status_code, 200)

    def test_rejected_account_cannot_login(self):
        self.client.post(
            "/api/register",
            json={
                "email": "rejected@example.com",
                "name": "Rejected Bank",
                "password": TEST_PASSWORD,
                "phone": "+1 202 555 0303",
                "role": "Bank_Staff",
            },
        )
        pending = self.client.get("/api/admin/dashboard").get_json()["pendingUsers"]
        account = next(user for user in pending if user["username"] == "rejected@example.com")
        response = self.client.post(
            "/api/admin/users/{}/reject".format(account["user_id"])
        )
        self.assertEqual(response.status_code, 200)

        self.client.post("/api/logout")
        blocked = self.client.post(
            "/api/login",
            json={"username": "rejected@example.com", "password": TEST_PASSWORD},
        )
        self.assertEqual(blocked.status_code, 403)

    def test_review_rejects_unknown_user_and_bad_action(self):
        response = self.client.post("/api/admin/users/9999/approve")
        self.assertEqual(response.status_code, 404)
        response = self.client.post("/api/admin/users/1/delete")
        self.assertEqual(response.status_code, 400)

    def test_dashboard_reports_reference_data(self):
        body = self.client.get("/api/admin/dashboard").get_json()
        for key in ("organizations", "pendingUsers", "requests", "donors"):
            self.assertIn(key, body)
        self.assertTrue(body["organizations"])
