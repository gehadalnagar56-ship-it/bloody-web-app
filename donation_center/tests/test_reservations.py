"""Tests for stock reservation, blood-type compatibility and donor eligibility."""
from datetime import timedelta

from data.dates import today
from data.db import get_db
from testkit import AppTestCase

BANK_EMAIL = "bank-one@example.com"
SECOND_BANK_EMAIL = "bank-two@example.com"
HOSPITAL_EMAIL = "hospital-one@example.com"


class ReservationTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            BANK_EMAIL,
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        self.register_and_approve(
            SECOND_BANK_EMAIL,
            "Blood Center Two",
            "Bank_Staff",
            "+1 202 555 0104",
        )
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )
        # The bundled development dataset seeds stock for 36 real centres.
        # These tests are about the two centres they create, so start clean.
        connection = get_db()
        try:
            connection.execute("DELETE FROM Bank_Stock")
            connection.commit()
        finally:
            connection.close()

    def set_stock(self, email, blood_type, quantity):
        self.login(email)
        response = self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": blood_type, "quantity": quantity},
        )
        self.assertEqual(response.status_code, 200, response.get_json())

    def request_blood(self, blood_type="A+", quantity=3, urgency="routine"):
        self.login(HOSPITAL_EMAIL)
        created = self.client.post(
            "/api/hospital/requests",
            json={
                "bloodType": blood_type,
                "quantity": quantity,
                "urgency": urgency,
            },
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        return created.get_json()["request_id"]

    def approve(self, request_id, email=BANK_EMAIL):
        self.login(email)
        return self.client.post(
            "/api/donation-center/requests/{}/approve".format(request_id)
        )

    def cancel(self, request_id, email=BANK_EMAIL):
        self.login(email)
        return self.client.post(
            "/api/donation-center/requests/{}/cancel".format(request_id)
        )

    def bank_stock(self, email=BANK_EMAIL):
        self.login(email)
        return {
            row["type_name"]: row["quantity"]
            for row in self.client.get("/api/donation-center/stock").get_json()["stock"]
        }

    def hospital_stock(self, email=HOSPITAL_EMAIL):
        self.login(email)
        return {
            row["type_name"]: row["quantity"]
            for row in self.client.get("/api/hospital/stock").get_json()["stock"]
        }

    def listed_request(self, request_id):
        self.login(BANK_EMAIL)
        rows = self.client.get("/api/donation-center/requests").get_json()["requests"]
        return next(row for row in rows if row["request_id"] == request_id)

    def test_the_request_list_says_which_types_can_serve_it(self):
        self.set_stock(BANK_EMAIL, "O-", 5)
        request_id = self.request_blood("A+", 3)

        row = self.listed_request(request_id)
        self.assertEqual(row["compatible_types"], ["O-", "O+", "A-", "A+"])
        self.assertEqual(row["compatible_units"], 5)
        self.assertTrue(row["can_serve"])

    def test_the_request_list_says_when_this_centre_cannot_cover_it(self):
        self.set_stock(BANK_EMAIL, "O-", 1)
        request_id = self.request_blood("A+", 3)

        row = self.listed_request(request_id)
        self.assertEqual(row["compatible_units"], 1)
        self.assertFalse(row["can_serve"])

    def test_approval_takes_units_from_a_compatible_type(self):
        self.set_stock(BANK_EMAIL, "O-", 5)
        request_id = self.request_blood("A+", 3)

        response = self.approve(request_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["supplied_from"], "O-")

        self.assertEqual(self.bank_stock()[ "O-"], 2)
        self.assertEqual(self.bank_stock()["A+"], 0)
        # The hospital receives the units that actually moved, which were O-.
        self.assertEqual(self.hospital_stock()["O-"], 3)
        self.assertEqual(self.hospital_stock()["A+"], 0)

    def test_approval_prefers_the_exact_blood_type(self):
        self.set_stock(BANK_EMAIL, "A+", 5)
        self.set_stock(BANK_EMAIL, "O-", 5)
        request_id = self.request_blood("A+", 3)

        response = self.approve(request_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["supplied_from"], "A+")
        self.assertEqual(self.bank_stock()["A+"], 2)
        self.assertEqual(self.bank_stock()["O-"], 5)
        self.assertEqual(self.hospital_stock()["A+"], 3)

    def test_cancelling_an_approved_request_puts_back_what_it_took(self):
        self.set_stock(BANK_EMAIL, "O-", 5)
        request_id = self.request_blood("A+", 3)
        self.assertEqual(self.approve(request_id).status_code, 200)

        response = self.cancel(request_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["restored"], 3)

        self.assertEqual(self.bank_stock()["O-"], 5)
        self.assertEqual(self.hospital_stock()["O-"], 0)

        self.login(HOSPITAL_EMAIL)
        row = next(
            row
            for row in self.client.get("/api/hospital/requests").get_json()["requests"]
            if row["request_id"] == request_id
        )
        self.assertEqual(row["status"], "Cancelled")

        connection = get_db()
        try:
            transfer = connection.execute(
                "SELECT status FROM Transfers WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        finally:
            connection.close()
        self.assertEqual(transfer["status"], "Cancelled")

        self.assertEqual(self.cancel(request_id).status_code, 409)

    def test_cancelling_is_refused_once_the_hospital_used_the_units(self):
        self.set_stock(BANK_EMAIL, "A+", 5)
        request_id = self.request_blood("A+", 3)
        self.assertEqual(self.approve(request_id).status_code, 200)

        connection = get_db()
        try:
            connection.execute(
                "UPDATE Hospital_Stock SET quantity = 0 WHERE type_id = "
                "(SELECT type_id FROM Blood_Types WHERE type_name = 'A+')"
            )
            connection.commit()
        finally:
            connection.close()

        response = self.cancel(request_id)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.bank_stock()["A+"], 2)

    def test_only_the_centre_that_approved_can_cancel_it(self):
        self.set_stock(BANK_EMAIL, "A+", 5)
        request_id = self.request_blood("A+", 3)
        self.assertEqual(self.approve(request_id).status_code, 200)

        response = self.cancel(request_id, email=SECOND_BANK_EMAIL)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.bank_stock()["A+"], 2)

    def test_two_centres_cannot_approve_the_same_request(self):
        self.set_stock(BANK_EMAIL, "A+", 5)
        self.set_stock(SECOND_BANK_EMAIL, "A+", 5)
        request_id = self.request_blood("A+", 3)

        self.assertEqual(self.approve(request_id, email=BANK_EMAIL).status_code, 200)
        response = self.approve(request_id, email=SECOND_BANK_EMAIL)
        self.assertEqual(response.status_code, 409)

        self.assertEqual(self.bank_stock(BANK_EMAIL)["A+"], 2)
        self.assertEqual(self.bank_stock(SECOND_BANK_EMAIL)["A+"], 5)
        self.assertEqual(self.hospital_stock()["A+"], 3)

        connection = get_db()
        try:
            transfers = connection.execute(
                "SELECT COUNT(*) AS count FROM Transfers WHERE request_id = ?",
                (request_id,),
            ).fetchone()["count"]
        finally:
            connection.close()
        self.assertEqual(transfers, 1)

    def test_stock_can_never_go_negative(self):
        self.set_stock(BANK_EMAIL, "A+", 2)
        request_id = self.request_blood("A+", 3)
        response = self.approve(request_id)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.bank_stock()["A+"], 2)

    def test_the_changes_are_written_to_the_audit_log(self):
        self.set_stock(BANK_EMAIL, "A+", 5)
        request_id = self.request_blood("A+", 2)
        self.assertEqual(self.approve(request_id).status_code, 200)

        self.login_admin()
        entries = self.client.get("/api/admin/audit-log").get_json()["entries"]

        stock_rows = [row for row in entries if row["action"] == "stock.set"]
        self.assertEqual(len(stock_rows), 1)
        self.assertEqual(stock_rows[0]["username"], BANK_EMAIL)
        self.assertEqual(stock_rows[0]["entity"], "Bank_Stock")
        self.assertEqual(stock_rows[0]["details"]["blood_type"], "A+")
        self.assertEqual(stock_rows[0]["details"]["quantity"], 5)

        approve_rows = [row for row in entries if row["action"] == "request.approve"]
        self.assertEqual(len(approve_rows), 1)
        self.assertEqual(approve_rows[0]["username"], BANK_EMAIL)
        self.assertEqual(approve_rows[0]["entity"], "Requests")
        self.assertEqual(approve_rows[0]["entity_id"], str(request_id))
        self.assertEqual(approve_rows[0]["details"]["supplied_from"], "A+")


class DonorEligibilityEndpointTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            BANK_EMAIL,
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        self.login(BANK_EMAIL)

    def add_donor(self, **fields):
        payload = {"name": "Test Donor", "phone": "+1 202 555 0103"}
        payload.update(fields)
        return self.client.post("/api/donation-center/donors", json=payload)

    def donor(self, donor_id):
        donors = self.client.get("/api/donation-center/donors").get_json()["donors"]
        return next(row for row in donors if row["donor_id"] == donor_id)

    def test_a_recent_donation_makes_the_donor_wait(self):
        last_donation = today() - timedelta(days=30)
        created = self.add_donor(
            bloodType="O-",
            lastDonationDate=last_donation.isoformat(),
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        self.assertFalse(created.get_json()["eligible"])

        donor = self.donor(created.get_json()["donor_id"])
        self.assertEqual(donor["blood_type"], "O-")
        self.assertFalse(donor["eligible"])
        self.assertEqual(donor["days_remaining"], 60)
        self.assertEqual(
            donor["next_eligible_date"],
            (last_donation + timedelta(days=90)).isoformat(),
        )

    def test_a_donation_older_than_ninety_days_is_eligible(self):
        last_donation = today() - timedelta(days=91)
        created = self.add_donor(
            bloodType="A+",
            lastDonationDate=last_donation.isoformat(),
        )
        self.assertEqual(created.status_code, 201, created.get_json())
        self.assertTrue(created.get_json()["eligible"])
        self.assertTrue(self.donor(created.get_json()["donor_id"])["eligible"])

    def test_a_donor_without_a_donation_date_is_eligible(self):
        created = self.add_donor(bloodType="AB+")
        self.assertEqual(created.status_code, 201, created.get_json())
        donor = self.donor(created.get_json()["donor_id"])
        self.assertTrue(donor["eligible"])
        self.assertIsNone(donor["last_donation_date"])

    def test_blood_type_and_date_are_validated(self):
        for payload in (
            {"bloodType": "Z-"},
            {"lastDonationDate": "18/12/2026"},
            {"lastDonationDate": (today() + timedelta(days=1)).isoformat()},
        ):
            response = self.add_donor(**payload)
            self.assertEqual(response.status_code, 400, payload)

    def test_removing_a_donor_is_audited(self):
        created = self.add_donor()
        donor_id = created.get_json()["donor_id"]
        self.assertEqual(
            self.client.delete(
                "/api/donation-center/donors/{}".format(donor_id)
            ).status_code,
            200,
        )

        self.login_admin()
        entries = self.client.get("/api/admin/audit-log").get_json()["entries"]
        removed = [row for row in entries if row["action"] == "donor.remove"]
        self.assertEqual(len(removed), 1)
        self.assertEqual(removed[0]["entity_id"], str(donor_id))
        self.assertEqual(removed[0]["username"], BANK_EMAIL)
