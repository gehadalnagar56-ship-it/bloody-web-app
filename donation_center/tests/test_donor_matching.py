"""Tests for donor matching: who could actually donate for a request."""
from datetime import timedelta

from data.dates import today
from testkit import AppTestCase

BANK_EMAIL = "bank-one@example.com"
HOSPITAL_EMAIL = "hospital-one@example.com"


class DonorMatchingTests(AppTestCase):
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

    def add_donor(self, name, blood_type, days_ago=None):
        payload = {"name": name, "bloodType": blood_type}
        if days_ago is not None:
            payload["lastDonationDate"] = (today() - timedelta(days=days_ago)).isoformat()
        self.login(BANK_EMAIL)
        response = self.client.post("/api/donation-center/donors", json=payload)
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["donor_id"]

    def request_blood(self, blood_type="A+", quantity=2):
        self.login(HOSPITAL_EMAIL)
        created = self.client.post(
            "/api/hospital/requests",
            json={"bloodType": blood_type, "quantity": quantity},
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        return created.get_json()["request_id"]

    def matches(self, request_id):
        self.login(BANK_EMAIL)
        response = self.client.get(
            "/api/donation-center/requests/{}/donors".format(request_id)
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_a_donor_with_a_compatible_type_and_no_recent_donation_matches(self):
        self.add_donor("Compatible Donor", "O-")
        request_id = self.request_blood("A+")

        body = self.matches(request_id)
        self.assertEqual(body["blood_type"], "A+")
        self.assertEqual(body["compatible_types"], ["O-", "O+", "A-", "A+"])
        names = [donor["donor_name"] for donor in body["donors"]]
        self.assertIn("Compatible Donor", names)

    def test_a_donor_with_an_incompatible_type_is_left_out(self):
        self.add_donor("Wrong Type Donor", "B+")
        request_id = self.request_blood("A+")
        names = [donor["donor_name"] for donor in self.matches(request_id)["donors"]]
        self.assertNotIn("Wrong Type Donor", names)

    def test_a_donor_inside_the_ninety_days_is_left_out(self):
        self.add_donor("Recent Donor", "A+", days_ago=10)
        request_id = self.request_blood("A+")
        names = [donor["donor_name"] for donor in self.matches(request_id)["donors"]]
        self.assertNotIn("Recent Donor", names)

    def test_a_donor_past_the_ninety_days_is_included(self):
        self.add_donor("Ready Donor", "A+", days_ago=120)
        request_id = self.request_blood("A+")
        matches = self.matches(request_id)["donors"]
        names = [donor["donor_name"] for donor in matches]
        self.assertIn("Ready Donor", names)
        ready = next(donor for donor in matches if donor["donor_name"] == "Ready Donor")
        self.assertTrue(ready["eligible"])
        self.assertEqual(ready["blood_type"], "A+")

    def test_a_donor_without_a_blood_type_never_matches(self):
        self.add_donor("Anonymous Donor", "")
        request_id = self.request_blood("A+")
        names = [donor["donor_name"] for donor in self.matches(request_id)["donors"]]
        self.assertNotIn("Anonymous Donor", names)

    def test_an_unknown_request_is_a_404(self):
        self.login(BANK_EMAIL)
        self.assertEqual(
            self.client.get("/api/donation-center/requests/9999/donors").status_code,
            404,
        )

    def test_matching_is_for_the_donation_centre_only(self):
        request_id = self.request_blood("A+")
        self.login(HOSPITAL_EMAIL)
        self.assertEqual(
            self.client.get(
                "/api/donation-center/requests/{}/donors".format(request_id)
            ).status_code,
            403,
        )
