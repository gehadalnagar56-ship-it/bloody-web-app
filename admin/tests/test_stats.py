"""Tests for the admin statistics endpoint and the audit log read endpoint."""
from data.db import get_db
from testkit import AppTestCase

HOSPITAL_EMAIL = "hospital-one@example.com"
BANK_EMAIL = "bank-one@example.com"


class AdminStatsTests(AppTestCase):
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
        connection = get_db()
        try:
            connection.execute("DELETE FROM Bank_Stock")
            connection.execute("DELETE FROM Hospital_Stock")
            connection.execute("DELETE FROM Transfers")
            connection.execute("DELETE FROM Requests")
            connection.commit()
        finally:
            connection.close()

    def request_blood(self, blood_type, quantity):
        self.login(HOSPITAL_EMAIL)
        created = self.client.post(
            "/api/hospital/requests",
            json={"bloodType": blood_type, "quantity": quantity},
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        return created.get_json()["request_id"]

    def set_bank_stock(self, blood_type, quantity):
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": blood_type, "quantity": quantity},
        )

    def test_the_stats_endpoint_is_admin_only(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 403)

        self.login(HOSPITAL_EMAIL)
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 403)

        self.login_admin()
        self.assertEqual(self.client.get("/api/admin/stats").status_code, 200)

    def test_requests_are_counted_per_type_with_a_fulfilment_rate(self):
        self.set_bank_stock("A+", 10)
        approved_request = self.request_blood("A+", 2)
        self.request_blood("B+", 5)

        self.login(BANK_EMAIL)
        self.assertEqual(
            self.client.post(
                "/api/donation-center/requests/{}/approve".format(approved_request)
            ).status_code,
            200,
        )

        self.login_admin()
        body = self.client.get("/api/admin/stats").get_json()

        self.assertEqual(body["requests"]["total"], 2)
        self.assertEqual(body["requests"]["approved"], 1)
        self.assertEqual(body["requests"]["pending"], 1)
        self.assertEqual(body["requests"]["cancelled"], 0)
        self.assertEqual(body["requests"]["fulfilment_rate"], 50.0)

        by_type = {row["type_name"]: row for row in body["requestsByType"]}
        self.assertEqual(by_type["A+"]["approved"], 1)
        self.assertEqual(by_type["A+"]["fulfilment_rate"], 100.0)
        self.assertEqual(by_type["B+"]["pending"], 1)
        self.assertEqual(by_type["B+"]["fulfilment_rate"], 0.0)

    def test_the_average_time_to_approval_is_measured_from_the_transfer(self):
        self.set_bank_stock("A+", 10)
        request_id = self.request_blood("A+", 2)

        connection = get_db()
        try:
            connection.execute(
                "UPDATE Requests SET request_date = "
                "datetime('now', '-4 hours') WHERE request_id = ?",
                (request_id,),
            )
            connection.commit()
        finally:
            connection.close()

        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )

        self.login_admin()
        body = self.client.get("/api/admin/stats").get_json()
        self.assertEqual(body["approvalTime"]["approved_requests"], 1)
        self.assertAlmostEqual(body["approvalTime"]["average_hours"], 4.0, delta=0.5)

    def test_stock_totals_cover_both_sides(self):
        self.set_bank_stock("A+", 10)
        request_id = self.request_blood("A+", 2)
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )

        self.login_admin()
        body = self.client.get("/api/admin/stats").get_json()
        by_type = {row["type_name"]: row for row in body["stock"]["byType"]}
        self.assertEqual(by_type["A+"]["bank_units"], 8)
        self.assertEqual(by_type["A+"]["hospital_units"], 2)
        self.assertEqual(by_type["A+"]["total_units"], 10)
        self.assertEqual(body["stock"]["bank_units"], 8)
        self.assertEqual(body["stock"]["hospital_units"], 2)

    def test_an_empty_database_reports_zero_and_no_average(self):
        self.login_admin()
        body = self.client.get("/api/admin/stats").get_json()
        self.assertEqual(body["requests"]["total"], 0)
        self.assertEqual(body["requests"]["fulfilment_rate"], 0.0)
        self.assertIsNone(body["approvalTime"]["average_hours"])
        self.assertEqual(body["stock"]["byType"][0]["total_units"], 0)


class AuditLogTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )

    def test_the_audit_log_is_admin_only(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/admin/audit-log").status_code, 403)

        self.login(HOSPITAL_EMAIL)
        self.assertEqual(self.client.get("/api/admin/audit-log").status_code, 403)

    def test_an_admin_approving_an_account_is_recorded(self):
        approved_user = self.register_and_approve(
            "bank-audit@example.com",
            "Audit Bank",
            "Bank_Staff",
            "+1 202 555 0105",
        )
        self.login_admin()
        entries = self.client.get("/api/admin/audit-log").get_json()["entries"]
        approvals = [
            row
            for row in entries
            if row["action"] == "user.approve"
            and row["entity_id"] == str(approved_user["user_id"])
        ]
        self.assertEqual(len(approvals), 1)
        self.assertEqual(approvals[0]["username"], "test-admin")
        self.assertEqual(approvals[0]["entity"], "Users")
        self.assertEqual(approvals[0]["details"]["account_status"], "Approved")

    def test_a_profile_edit_is_recorded(self):
        self.login(HOSPITAL_EMAIL)
        response = self.client.put(
            "/api/hospital/profile",
            json={
                "name": "Hospital One",
                "city": "Cairo",
                "address": "1 Nile St",
                "phone": "+20 100 000 0000",
            },
        )
        self.assertEqual(response.status_code, 200)

        self.login_admin()
        entries = self.client.get("/api/admin/audit-log").get_json()["entries"]
        edits = [row for row in entries if row["action"] == "profile.update"]
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0]["entity"], "Hospitals")
        self.assertEqual(edits[0]["username"], HOSPITAL_EMAIL)
        self.assertEqual(edits[0]["details"]["city"], "Cairo")

    def test_entries_can_be_filtered_and_limited(self):
        self.login(HOSPITAL_EMAIL)
        for city in ("Cairo", "Giza"):
            self.client.put(
                "/api/hospital/profile",
                json={"name": "Hospital One", "city": city},
            )

        self.login_admin()
        newest = self.client.get(
            "/api/admin/audit-log", query_string={"limit": 1}
        ).get_json()["entries"]
        self.assertEqual(len(newest), 1)
        self.assertEqual(newest[0]["details"]["city"], "Giza")

        filtered = self.client.get(
            "/api/admin/audit-log", query_string={"entity": "Users"}
        ).get_json()["entries"]
        self.assertTrue(all(row["entity"] == "Users" for row in filtered))

    def test_an_unknown_entity_returns_nothing(self):
        self.login_admin()
        entries = self.client.get(
            "/api/admin/audit-log", query_string={"entity": "Nothing"}
        ).get_json()["entries"]
        self.assertEqual(entries, [])
