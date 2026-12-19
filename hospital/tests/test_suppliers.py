"""Tests for the hospital's view of who can supply, and the urgent-request email."""
from unittest import mock

from data.db import get_db
from login import mail as login_mail
from testkit import AppTestCase

HOSPITAL_EMAIL = "hospital-one@example.com"
BANK_EMAIL = "bank-one@example.com"
SECOND_BANK_EMAIL = "bank-two@example.com"


class SupplierTests(AppTestCase):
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
        self.register_and_approve(
            SECOND_BANK_EMAIL,
            "Blood Center Two",
            "Bank_Staff",
            "+1 202 555 0104",
        )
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

    def suppliers(self, blood_type):
        self.login(HOSPITAL_EMAIL)
        return self.client.get(
            "/api/hospital/suppliers",
            query_string={"bloodType": blood_type},
        )

    def test_a_centre_with_a_compatible_type_is_listed(self):
        self.set_stock(BANK_EMAIL, "O-", 4)

        response = self.suppliers("A+")
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["blood_type"], "A+")
        self.assertEqual(body["compatible_types"], ["O-", "O+", "A-", "A+"])
        self.assertEqual(len(body["banks"]), 1)
        self.assertEqual(body["banks"][0]["bank_name"], "Blood Center One")
        self.assertEqual(body["banks"][0]["units"], 4)
        self.assertEqual(
            body["banks"][0]["matching_types"],
            [{"type_name": "O-", "quantity": 4}],
        )

    def test_a_centre_with_the_wrong_type_is_not_listed(self):
        self.set_stock(BANK_EMAIL, "AB+", 4)

        body = self.suppliers("O-").get_json()
        self.assertEqual(body["banks"], [])

    def test_centres_are_listed_best_stocked_first(self):
        self.set_stock(BANK_EMAIL, "A+", 2)
        self.set_stock(SECOND_BANK_EMAIL, "O-", 9)

        banks = self.suppliers("A+").get_json()["banks"]
        self.assertEqual([bank["bank_name"] for bank in banks],
                         ["Blood Center Two", "Blood Center One"])
        self.assertEqual(banks[0]["units"], 9)

    def test_a_blood_type_is_required_and_must_be_real(self):
        self.login(HOSPITAL_EMAIL)
        self.assertEqual(
            self.client.get("/api/hospital/suppliers").status_code,
            400,
        )
        self.assertEqual(
            self.client.get(
                "/api/hospital/suppliers",
                query_string={"bloodType": "Z-"},
            ).status_code,
            400,
        )

    def test_suppliers_are_hospital_only(self):
        self.login(BANK_EMAIL)
        self.assertEqual(
            self.client.get(
                "/api/hospital/suppliers",
                query_string={"bloodType": "A+"},
            ).status_code,
            403,
        )

    def test_the_page_offers_the_supplier_panel(self):
        self.login(HOSPITAL_EMAIL)
        page = self.client.get("/hospital").get_data(as_text=True)
        self.assertIn("Who can supply this blood type", page)
        self.assertIn('id="supplierRows"', page)


class UrgentRequestEmailTests(AppTestCase):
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
            connection.commit()
        finally:
            connection.close()
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": "O-", "quantity": 6},
        )

    def create_request(self, urgency, blood_type="A+"):
        self.login(HOSPITAL_EMAIL)
        return self.client.post(
            "/api/hospital/requests",
            json={"bloodType": blood_type, "quantity": 2, "urgency": urgency},
        )

    def test_an_urgent_request_emails_the_centres_that_can_serve_it(self):
        with mock.patch.object(
            login_mail, "is_configured", return_value=True
        ), mock.patch.object(
            login_mail, "send_urgent_request_alert"
        ) as send_alert:
            response = self.create_request("urgent")

        self.assertEqual(response.status_code, 201, response.get_json())
        send_alert.assert_called_once()
        arguments = send_alert.call_args[0]
        self.assertEqual(arguments[0], [BANK_EMAIL])
        self.assertEqual(arguments[1], "A+")
        self.assertEqual(arguments[2], 2)
        self.assertEqual(arguments[3], "Hospital One")
        self.assertEqual(arguments[4], "Not set")

    def test_a_critical_request_also_emails(self):
        with mock.patch.object(
            login_mail, "is_configured", return_value=True
        ), mock.patch.object(
            login_mail, "send_urgent_request_alert"
        ) as send_alert:
            self.create_request("critical")
        send_alert.assert_called_once()

    def test_a_routine_request_sends_no_email(self):
        with mock.patch.object(
            login_mail, "is_configured", return_value=True
        ), mock.patch.object(
            login_mail, "send_urgent_request_alert"
        ) as send_alert:
            self.create_request("routine")
        send_alert.assert_not_called()

    def test_a_universal_donor_centre_is_emailed_for_any_type(self):
        with mock.patch.object(
            login_mail, "is_configured", return_value=True
        ), mock.patch.object(
            login_mail, "send_urgent_request_alert"
        ) as send_alert:
            self.create_request("urgent", blood_type="AB+")
        # O- can give to AB+, so this centre is a valid supplier.
        self.assertEqual(send_alert.call_args[0][0], [BANK_EMAIL])

    def test_a_centre_that_cannot_serve_the_type_is_not_emailed(self):
        connection = get_db()
        try:
            connection.execute("DELETE FROM Bank_Stock")
            connection.commit()
        finally:
            connection.close()
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": "AB+", "quantity": 5},
        )

        with mock.patch.object(
            login_mail, "is_configured", return_value=True
        ), mock.patch.object(
            login_mail, "send_urgent_request_alert"
        ) as send_alert:
            self.create_request("urgent", blood_type="B+")
        # AB+ cannot give to B+, and this centre holds AB+ only, so no mail.
        self.assertEqual(send_alert.call_args[0][0], [])

    def test_a_mail_failure_never_breaks_the_request(self):
        with mock.patch.object(
            login_mail, "is_configured", return_value=True
        ), mock.patch.object(
            login_mail,
            "send_urgent_request_alert",
            side_effect=RuntimeError("mail server is down"),
        ):
            response = self.create_request("urgent")

        self.assertEqual(response.status_code, 201, response.get_json())
        self.login(HOSPITAL_EMAIL)
        requests = self.client.get("/api/hospital/requests").get_json()["requests"]
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["status"], "Pending")

    def test_nothing_is_sent_when_mail_is_not_configured(self):
        with mock.patch.object(
            login_mail, "is_configured", return_value=False
        ), mock.patch.object(
            login_mail, "send_urgent_request_alert"
        ) as send_alert:
            response = self.create_request("urgent")

        self.assertEqual(response.status_code, 201, response.get_json())
        send_alert.assert_not_called()
