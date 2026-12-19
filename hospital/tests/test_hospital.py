"""Tests for the hospital part."""
from testkit import AppTestCase


class HospitalTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            "hospital-one@example.com",
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )
        self.register_and_approve(
            "hospital-two@example.com",
            "Hospital Two",
            "Hospital_Staff",
            "+1 202 555 0101",
        )

    def test_page_is_hospital_only(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/hospital").status_code, 302)

        self.login("hospital-one@example.com")
        page = self.client.get("/hospital")
        self.assertEqual(page.status_code, 200)
        self.assertIn("/static/hospital/css/hospital.css", page.get_data(as_text=True))

        self.register_and_approve(
            "bank-for-hospital-test@example.com",
            "Bank For Hospital Test",
            "Bank_Staff",
            "+1 202 555 0109",
        )
        self.login("bank-for-hospital-test@example.com")
        self.assertEqual(self.client.get("/hospital").status_code, 302)

    def test_new_hospital_starts_with_zero_stock(self):
        self.login("hospital-one@example.com")
        stock = self.client.get("/api/hospital/stock").get_json()["stock"]
        self.assertEqual(len(stock), 8)
        self.assertTrue(all(row["quantity"] == 0 for row in stock))

    def test_profile_round_trip_and_validation(self):
        self.login("hospital-one@example.com")
        profile = self.client.get("/api/hospital/profile").get_json()["profile"]
        self.assertEqual(profile["phone"], "+1 202 555 0100")
        self.assertGreater(profile["id"], 0)

        response = self.client.put(
            "/api/hospital/profile",
            json={"name": "Hospital One", "city": "Cairo", "address": "1 Nile St", "phone": "+20 100 000 0000"},
        )
        self.assertEqual(response.status_code, 200)
        updated = self.client.get("/api/hospital/profile").get_json()["profile"]
        self.assertEqual(updated["city"], "Cairo")
        self.assertEqual(updated["address"], "1 Nile St")

        self.assertEqual(
            self.client.put("/api/hospital/profile", json={"name": "", "city": "Cairo"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.put(
                "/api/hospital/profile",
                json={"name": "Hospital One", "city": "Cairo", "phone": "12"},
            ).status_code,
            400,
        )

    def test_create_request_validates_its_input(self):
        self.login("hospital-one@example.com")
        bad_payloads = (
            {"bloodType": "A+", "quantity": 0},
            {"bloodType": "A+", "quantity": 1000},
            {"bloodType": "A+", "quantity": "two"},
            {"bloodType": "A+", "quantity": 1, "urgency": "whenever"},
            {"bloodType": "A+", "quantity": 1, "notes": "x" * 1001},
            {"bloodType": "A+", "quantity": 1, "contactPhone": "12"},
            {"bloodType": "Z-", "quantity": 1},
        )
        for payload in bad_payloads:
            response = self.client.post("/api/hospital/requests", json=payload)
            self.assertEqual(response.status_code, 400, payload)

    def test_request_is_listed_and_cancelled_by_its_owner(self):
        self.login("hospital-one@example.com")
        created = self.client.post(
            "/api/hospital/requests",
            json={
                "bloodType": "A+",
                "quantity": 2,
                "urgency": "critical",
                "contactPhone": "+1 202 555 0199",
                "notes": "Need urgent delivery",
            },
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        request_id = created.get_json()["request_id"]

        row = next(
            row
            for row in self.client.get("/api/hospital/requests").get_json()["requests"]
            if row["request_id"] == request_id
        )
        self.assertEqual(row["urgency"], "critical")
        self.assertEqual(row["contact_phone"], "+1 202 555 0199")
        self.assertEqual(row["notes"], "Need urgent delivery")

        self.login("hospital-two@example.com")
        self.assertNotIn(
            request_id,
            [row["request_id"] for row in self.client.get("/api/hospital/requests").get_json()["requests"]],
        )
        response = self.client.post("/api/hospital/requests/{}/cancel".format(request_id))
        self.assertEqual(response.status_code, 409)

        self.login("hospital-one@example.com")
        response = self.client.post("/api/hospital/requests/{}/cancel".format(request_id))
        self.assertEqual(response.status_code, 200)
        response = self.client.post("/api/hospital/requests/{}/cancel".format(request_id))
        self.assertEqual(response.status_code, 409)

    def test_hospital_cannot_reach_other_parts(self):
        self.login("hospital-one@example.com")
        self.assertEqual(self.client.get("/api/donation-center/stock").status_code, 403)
        self.assertEqual(self.client.get("/api/donation-center/donors").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
