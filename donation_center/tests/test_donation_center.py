"""Tests for the donation centre part."""
from testkit import AppTestCase


class DonationCenterTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            "bank-one@example.com",
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        self.register_and_approve(
            "hospital-one@example.com",
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )

    def test_page_is_bank_only(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/donation-center").status_code, 302)

        self.login("bank-one@example.com")
        page = self.client.get("/donation-center")
        self.assertEqual(page.status_code, 200)
        self.assertIn(
            "/static/donation-center/css/donation-center.css",
            page.get_data(as_text=True),
        )

        self.login("hospital-one@example.com")
        self.assertEqual(self.client.get("/donation-center").status_code, 302)

    def test_new_centre_starts_with_zero_stock(self):
        self.login("bank-one@example.com")
        stock = self.client.get("/api/donation-center/stock").get_json()["stock"]
        self.assertEqual(len(stock), 8)
        self.assertTrue(all(row["quantity"] == 0 for row in stock))

    def test_stock_update_validates_its_input(self):
        self.login("bank-one@example.com")
        self.assertEqual(
            self.client.post(
                "/api/donation-center/stock",
                json={"bloodType": "A+", "quantity": 5},
            ).status_code,
            200,
        )
        stock = self.client.get("/api/donation-center/stock").get_json()["stock"]
        self.assertEqual(stock[0]["quantity"], 5)

        for payload in (
            {"bloodType": "A+", "quantity": -1},
            {"bloodType": "A+", "quantity": "five"},
            {"bloodType": "A+", "quantity": 1000001},
            {"bloodType": "Z-", "quantity": 1},
        ):
            response = self.client.post("/api/donation-center/stock", json=payload)
            self.assertEqual(response.status_code, 400, payload)

    def test_profile_round_trip(self):
        self.login("bank-one@example.com")
        profile = self.client.get("/api/donation-center/profile").get_json()["profile"]
        self.assertEqual(profile["phone"], "+1 202 555 0102")
        response = self.client.put(
            "/api/donation-center/profile",
            json={"name": "Blood Center One", "city": "Giza", "address": "5 Pyramids Rd", "phone": "+20 100 111 2222"},
        )
        self.assertEqual(response.status_code, 200)
        updated = self.client.get("/api/donation-center/profile").get_json()["profile"]
        self.assertEqual(updated["city"], "Giza")
        self.assertEqual(
            self.client.put("/api/donation-center/profile", json={"name": "", "city": ""}).status_code,
            400,
        )

    def test_donors_can_be_added_listed_and_removed(self):
        self.login("bank-one@example.com")
        created = self.client.post(
            "/api/donation-center/donors",
            json={"name": "Test Donor", "phone": "+1 202 555 0103"},
        )
        self.assertEqual(created.status_code, 201)
        donor_id = created.get_json()["donor_id"]

        donors = self.client.get("/api/donation-center/donors").get_json()["donors"]
        self.assertIn(donor_id, [donor["donor_id"] for donor in donors])

        self.assertEqual(
            self.client.delete("/api/donation-center/donors/{}".format(donor_id)).status_code,
            200,
        )
        self.assertEqual(
            self.client.delete("/api/donation-center/donors/{}".format(donor_id)).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/donation-center/donors", json={"name": ""}).status_code,
            400,
        )

    def _hospital_request(self, blood_type="A+", quantity=2):
        self.login("hospital-one@example.com")
        created = self.client.post(
            "/api/hospital/requests",
            json={"bloodType": blood_type, "quantity": quantity},
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        return created.get_json()["request_id"]

    def test_approving_a_request_moves_the_stock(self):
        request_id = self._hospital_request(quantity=2)

        self.login("bank-one@example.com")
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": "A+", "quantity": 5},
        )
        pending = [
            row
            for row in self.client.get("/api/donation-center/requests").get_json()["requests"]
            if row["request_id"] == request_id
        ]
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["status"], "Pending")

        response = self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["transfer"], "Completed")

        stock = self.client.get("/api/donation-center/stock").get_json()["stock"]
        self.assertEqual(stock[0]["quantity"], 3)

        self.login("hospital-one@example.com")
        hospital_stock = self.client.get("/api/hospital/stock").get_json()["stock"]
        self.assertEqual(hospital_stock[0]["quantity"], 2)
        approved = next(
            row
            for row in self.client.get("/api/hospital/requests").get_json()["requests"]
            if row["request_id"] == request_id
        )
        self.assertEqual(approved["status"], "Approved")

    def test_approving_without_stock_is_refused(self):
        request_id = self._hospital_request(quantity=4)
        self.login("bank-one@example.com")
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": "A+", "quantity": 1},
        )
        response = self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )
        self.assertEqual(response.status_code, 409)
        body = response.get_json()
        self.assertEqual(body["available"], 1)
        self.assertEqual(body["requested"], 4)

    def test_cancelling_a_pending_request(self):
        request_id = self._hospital_request()
        self.login("bank-one@example.com")
        response = self.client.post(
            "/api/donation-center/requests/{}/cancel".format(request_id)
        )
        self.assertEqual(response.status_code, 200)
        response = self.client.post(
            "/api/donation-center/requests/{}/cancel".format(request_id)
        )
        self.assertEqual(response.status_code, 409)
        response = self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.client.post(
                "/api/donation-center/requests/{}/refund".format(request_id)
            ).status_code,
            400,
        )

    def test_donation_centre_cannot_reach_other_parts(self):
        self.login("bank-one@example.com")
        self.assertEqual(self.client.get("/api/hospital/stock").status_code, 403)
        self.assertEqual(self.client.post("/api/hospital/requests", json={}).status_code, 403)
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
