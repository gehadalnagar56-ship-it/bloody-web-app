"""Tests for batch 4: appointments, the forecast, the public page and the PWA."""
import json
from datetime import timedelta

from data.dates import today
from data.db import get_db
from testkit import AppTestCase

BANK_EMAIL = "bank-one@example.com"
OTHER_BANK_EMAIL = "bank-two@example.com"
HOSPITAL_EMAIL = "hospital-one@example.com"


class AppointmentTests(AppTestCase):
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
            OTHER_BANK_EMAIL,
            "Blood Center Two",
            "Bank_Staff",
            "+1 202 555 0104",
        )
        self.login(BANK_EMAIL)
        created = self.client.post(
            "/api/donation-center/donors",
            json={"name": "Appointment Donor", "phone": "+1 202 555 0199", "bloodType": "O-"},
        )
        self.donor_id = created.get_json()["donor_id"]

    def tomorrow(self):
        return (today() + timedelta(days=1)).isoformat() + "T10:30"

    def book(self, donor_id=None, scheduled_at=None, notes=""):
        self.login(BANK_EMAIL)
        return self.client.post(
            "/api/donation-center/appointments",
            json={
                "donorId": self.donor_id if donor_id is None else donor_id,
                "scheduledAt": self.tomorrow() if scheduled_at is None else scheduled_at,
                "notes": notes,
            },
        )

    def appointments(self, email=BANK_EMAIL):
        self.login(email)
        response = self.client.get("/api/donation-center/appointments")
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["appointments"]

    def test_an_appointment_can_be_booked_and_listed(self):
        response = self.book(notes="First visit")
        self.assertEqual(response.status_code, 201, response.get_json())

        appointments = self.appointments()
        self.assertEqual(len(appointments), 1)
        self.assertEqual(appointments[0]["donor_name"], "Appointment Donor")
        self.assertEqual(appointments[0]["status"], "Booked")
        self.assertEqual(appointments[0]["notes"], "First visit")
        self.assertEqual(appointments[0]["blood_type"], "O-")
        self.assertTrue(appointments[0]["eligible"])

    def test_an_appointment_can_be_confirmed_then_cancelled(self):
        appointment_id = self.book().get_json()["appointment_id"]

        self.login(BANK_EMAIL)
        response = self.client.post(
            "/api/donation-center/appointments/{}/confirm".format(appointment_id)
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.appointments()[0]["status"], "Confirmed")

        response = self.client.post(
            "/api/donation-center/appointments/{}/cancel".format(appointment_id)
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.appointments()[0]["status"], "Cancelled")

        again = self.client.post(
            "/api/donation-center/appointments/{}/confirm".format(appointment_id)
        )
        self.assertEqual(again.status_code, 409)

    def test_booking_is_validated(self):
        for payload in (
            {"donorId": "", "scheduledAt": self.tomorrow()},
            {"donorId": 999999, "scheduledAt": self.tomorrow()},
            {"donorId": None, "scheduledAt": "not a date"},
            {"donorId": None, "scheduledAt": (today() - timedelta(days=1)).isoformat()},
        ):
            response = self.client.post(
                "/api/donation-center/appointments",
                json={
                    "donorId": payload["donorId"] if payload["donorId"] is not None else self.donor_id,
                    "scheduledAt": payload["scheduledAt"],
                },
            )
            self.assertIn(response.status_code, (400, 404), payload)

    def test_another_centre_cannot_touch_the_appointment(self):
        appointment_id = self.book().get_json()["appointment_id"]
        self.login(OTHER_BANK_EMAIL)
        self.assertEqual(self.appointments(OTHER_BANK_EMAIL), [])
        self.assertEqual(
            self.client.post(
                "/api/donation-center/appointments/{}/confirm".format(appointment_id)
            ).status_code,
            409,
        )

    def test_appointments_are_for_the_centre_and_the_admin(self):
        appointment_id = self.book().get_json()["appointment_id"]
        self.login(HOSPITAL_EMAIL)
        self.assertEqual(
            self.client.get("/api/donation-center/appointments").status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/donation-center/appointments/{}/confirm".format(appointment_id)
            ).status_code,
            403,
        )

    def test_booking_writes_an_audit_row(self):
        appointment_id = self.book().get_json()["appointment_id"]
        self.login_admin()
        entries = self.client.get("/api/admin/audit-log").get_json()["entries"]
        booked = [row for row in entries if row["action"] == "appointment.book"]
        self.assertEqual(len(booked), 1)
        self.assertEqual(booked[0]["entity_id"], str(appointment_id))
        self.assertEqual(booked[0]["username"], BANK_EMAIL)


class ForecastTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            BANK_EMAIL,
            "Blood Center One",
            "Bank_Staff",
            "+1 202 555 0102",
        )
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )
        connection = get_db()
        try:
            connection.execute("DELETE FROM Bank_Stock")
            connection.execute("DELETE FROM Transfers")
            connection.commit()
        finally:
            connection.close()

    def set_stock(self, blood_type, quantity):
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": blood_type, "quantity": quantity},
        )

    def send_units(self, blood_type, quantity, days_ago):
        """Record a completed transfer out of this bank, dated in the past."""
        connection = get_db()
        try:
            bank = connection.execute(
                "SELECT bank_id FROM Banks WHERE bank_name = 'Blood Center One'"
            ).fetchone()
            type_row = connection.execute(
                "SELECT type_id FROM Blood_Types WHERE type_name = ?",
                (blood_type,),
            ).fetchone()
            hospital = connection.execute(
                "SELECT hospital_id FROM Hospitals WHERE hospital_name = 'Hospital One'"
            ).fetchone()
            user = connection.execute(
                "SELECT user_id FROM Users WHERE username = ?", (BANK_EMAIL,)
            ).fetchone()
            connection.execute(
                """
                INSERT INTO Transfers
                    (request_id, from_bank, to_bank, to_hospital, type_id,
                     created_by, quantity, status, created_at)
                VALUES (NULL, ?, NULL, ?, ?, ?, ?, 'Completed',
                        datetime('now', ?))
                """,
                (
                    bank["bank_id"],
                    hospital["hospital_id"],
                    type_row["type_id"],
                    user["user_id"],
                    quantity,
                    "-{} days".format(days_ago),
                ),
            )
            connection.commit()
        finally:
            connection.close()

    def forecast(self):
        self.login(BANK_EMAIL)
        response = self.client.get("/api/donation-center/forecast")
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_days_left_comes_from_the_recent_transfers(self):
        self.set_stock("A+", 30)
        # 30 units over the last 30 days is one a day, so 30 units last 30 days.
        self.send_units("A+", 10, 2)
        self.send_units("A+", 20, 10)

        body = self.forecast()
        self.assertEqual(body["window_days"], 30)
        row = next(entry for entry in body["forecast"] if entry["type_name"] == "A+")
        self.assertEqual(row["used_last_30_days"], 30)
        self.assertEqual(row["average_daily_use"], 1.0)
        self.assertEqual(row["days_remaining"], 30.0)
        self.assertFalse(row["low"])

    def test_a_type_under_a_week_is_flagged(self):
        self.set_stock("O-", 2)
        self.send_units("O-", 30, 5)

        row = next(
            entry for entry in self.forecast()["forecast"] if entry["type_name"] == "O-"
        )
        self.assertTrue(row["low"])
        self.assertLess(row["days_remaining"], 7)

    def test_transfers_older_than_the_window_are_ignored(self):
        self.set_stock("B+", 20)
        self.send_units("B+", 40, 40)

        row = next(
            entry for entry in self.forecast()["forecast"] if entry["type_name"] == "B+"
        )
        self.assertEqual(row["used_last_30_days"], 0)
        self.assertIsNone(row["days_remaining"])
        self.assertFalse(row["low"])

    def test_a_type_nobody_used_has_no_forecast(self):
        self.set_stock("AB+", 5)
        row = next(
            entry for entry in self.forecast()["forecast"] if entry["type_name"] == "AB+"
        )
        self.assertIsNone(row["days_remaining"])

    def test_the_forecast_is_for_the_centre_only(self):
        self.login(HOSPITAL_EMAIL)
        self.assertEqual(
            self.client.get("/api/donation-center/forecast").status_code,
            403,
        )


class PublicCriticalNeedsTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            HOSPITAL_EMAIL,
            "Hospital One",
            "Hospital_Staff",
            "+1 202 555 0100",
        )

    def create_request(self, urgency, blood_type="O-", quantity=2):
        self.login(HOSPITAL_EMAIL)
        response = self.client.post(
            "/api/hospital/requests",
            json={
                "bloodType": blood_type,
                "quantity": quantity,
                "urgency": urgency,
                "contactPhone": "+20 100 111 2222",
            },
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()["request_id"]

    def test_the_page_needs_no_login(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/critical").status_code, 200)
        self.assertEqual(
            self.client.get("/api/public/critical-needs").status_code,
            200,
        )

    def test_only_critical_pending_requests_are_listed(self):
        critical_id = self.create_request("critical")
        self.create_request("routine")
        self.create_request("urgent")

        self.client.post("/api/logout")
        body = self.client.get("/api/public/critical-needs").get_json()
        self.assertEqual(body["count"], 1)
        need = body["needs"][0]
        self.assertEqual(need["type_name"], "O-")
        self.assertEqual(need["quantity"], 2)
        self.assertEqual(need["hospital_name"], "Hospital One")
        self.assertEqual(need["city"], "Not set")
        self.assertEqual(need["phone"], "+20 100 111 2222")

    def test_a_cancelled_or_approved_request_leaves_the_page(self):
        request_id = self.create_request("critical")
        self.login(HOSPITAL_EMAIL)
        self.client.post("/api/hospital/requests/{}/cancel".format(request_id))

        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/public/critical-needs").get_json()["count"], 0)

    def test_nothing_private_is_exposed(self):
        self.create_request("critical")
        self.client.post("/api/logout")
        body = self.client.get("/api/public/critical-needs").get_json()
        need = body["needs"][0]
        self.assertEqual(
            sorted(need.keys()),
            ["city", "hospital_name", "phone", "quantity", "request_date", "type_name"],
        )
        self.assertNotIn("request_id", need)
        self.assertNotIn("hospital_id", need)
        self.assertNotIn("created_by", need)


class PwaTests(AppTestCase):
    def test_the_manifest_is_served_and_valid(self):
        response = self.client.get("/manifest.webmanifest")
        self.assertEqual(response.status_code, 200)
        manifest = json.loads(response.get_data(as_text=True))
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["display"], "standalone")
        self.assertTrue(manifest["icons"])

    def test_the_service_worker_is_served_from_the_root(self):
        response = self.client.get("/sw.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.mimetype)
        self.assertIn("CACHE_NAME", response.get_data(as_text=True))

    def test_the_offline_page_and_icons_exist(self):
        self.assertEqual(self.client.get("/offline.html").status_code, 200)
        for icon in ("/shared/icons/icon-192.png", "/shared/icons/icon-512.png"):
            response = self.client.get(icon)
            self.assertEqual(response.status_code, 200, icon)
            self.assertEqual(response.mimetype, "image/png")

    def test_every_page_advertises_the_app(self):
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
            ("/critical", None),
            ("/admin", None),
            ("/hospital", HOSPITAL_EMAIL),
            ("/donation-center", BANK_EMAIL),
        ):
            if email:
                self.login(email)
            else:
                self.login_admin()
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn('href="/manifest.webmanifest"', html, path)
            self.assertIn("/shared/js/pwa.js", html, path)

    def test_the_worker_leaves_api_calls_alone(self):
        worker = self.client.get("/sw.js").get_data(as_text=True)
        self.assertIn('url.pathname.indexOf("/api/") === 0', worker)
