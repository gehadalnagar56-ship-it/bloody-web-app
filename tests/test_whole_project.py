"""The merge check: do the five parts still make one working project?

Run this before and after you merge your part with the team's:

    python -m unittest discover -s . -v

It boots the assembled application and walks the paths a real person walks:
every page with its assets, and one blood request from a hospital all the way
to a donation centre approving it.
"""
import re

import config
from testkit import AppTestCase

ASSET_PATTERN = re.compile(r'(?:href|src)="(/[^"#]+)"')


class WholeProjectTests(AppTestCase):
    def test_health_check(self):
        self.client.post("/api/logout")
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"ok": True})

    def assert_page_and_assets_load(self, path, expected_asset):
        page = self.client.get(path)
        try:
            self.assertEqual(page.status_code, 200, path)
            html = page.get_data(as_text=True)
        finally:
            page.close()
        self.assertIn(expected_asset, html, path)
        for asset in ASSET_PATTERN.findall(html):
            response = self.client.get(asset)
            try:
                self.assertEqual(response.status_code, 200, asset)
            finally:
                response.close()

    def test_every_page_loads_with_all_its_assets(self):
        self.client.post("/api/logout")
        self.assert_page_and_assets_load("/", "/static/login/")

        self.client.post(
            "/api/login",
            json={
                "username": "system_admin",
                "password": config.DEMO_ACCOUNTS["system_admin"][0],
            },
        )
        self.assert_page_and_assets_load("/admin", "/static/admin/")

        self.register_and_approve(
            "assets-hospital@example.com",
            "Assets Hospital",
            "Hospital_Staff",
            "+1 202 555 0401",
        )
        self.register_and_approve(
            "assets-bank@example.com",
            "Assets Bank",
            "Bank_Staff",
            "+1 202 555 0402",
        )
        for path, email, expected_asset in (
            ("/hospital", "assets-hospital@example.com", "/static/hospital/"),
            ("/donation-center", "assets-bank@example.com", "/static/donation-center/"),
        ):
            self.login(email)
            self.assert_page_and_assets_load(path, expected_asset)

    def test_old_html_links_redirect_to_the_clean_urls(self):
        self.client.post("/api/logout")
        response = self.client.get("/html/index.html")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(self.client.get("/html/nothing.html").status_code, 404)

    def test_one_request_from_hospital_to_donation_centre(self):
        self.register_and_approve(
            "lifecycle-hospital@example.com",
            "Lifecycle Hospital",
            "Hospital_Staff",
            "+1 202 555 0501",
        )
        self.register_and_approve(
            "lifecycle-bank@example.com",
            "Lifecycle Bank",
            "Bank_Staff",
            "+1 202 555 0502",
        )

        self.login("lifecycle-bank@example.com")
        self.assertEqual(
            self.client.post(
                "/api/donation-center/stock",
                json={"bloodType": "O-", "quantity": 4},
            ).status_code,
            200,
        )

        self.login("lifecycle-hospital@example.com")
        created = self.client.post(
            "/api/hospital/requests",
            json={"bloodType": "O-", "quantity": 3, "urgency": "urgent"},
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        request_id = created.get_json()["request_id"]

        self.login("lifecycle-bank@example.com")
        pending = [
            row
            for row in self.client.get("/api/donation-center/requests").get_json()["requests"]
            if row["request_id"] == request_id
        ]
        self.assertEqual(len(pending), 1)
        approved = self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )
        self.assertEqual(approved.status_code, 200, approved.get_json())

        self.login_admin()
        dashboard = self.client.get("/api/admin/dashboard").get_json()
        request_row = next(
            row for row in dashboard["requests"] if row["request_id"] == request_id
        )
        self.assertEqual(request_row["status"], "Approved")

        self.login("lifecycle-hospital@example.com")
        stock = {
            row["type_name"]: row["quantity"]
            for row in self.client.get("/api/hospital/stock").get_json()["stock"]
        }
        self.assertEqual(stock["O-"], 3)
