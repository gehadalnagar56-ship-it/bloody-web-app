"""Tests for the assistant: intent matching, role scoping, and no leaks."""
from data.db import get_db
from testkit import AppTestCase

HOSPITAL_EMAIL = "hospital-one@example.com"
BANK_EMAIL = "bank-one@example.com"
OTHER_BANK_EMAIL = "bank-two@example.com"


class AssistantTests(AppTestCase):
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

    def ask(self, question):
        response = self.client.post(
            "/api/assistant/ask",
            json={"question": question},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def clear_bank_stock(self):
        connection = get_db()
        try:
            connection.execute("DELETE FROM Bank_Stock")
            connection.commit()
        finally:
            connection.close()

    def set_stock(self, email, blood_type, quantity):
        self.login(email)
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": blood_type, "quantity": quantity},
        )

    def test_the_assistant_needs_a_session(self):
        self.client.post("/api/logout")
        self.assertEqual(
            self.client.post(
                "/api/assistant/ask",
                json={"question": "مخزوني كام؟"},
            ).status_code,
            401,
        )

    def test_a_bank_gets_its_own_stock(self):
        self.set_stock(BANK_EMAIL, "A+", 6)
        self.set_stock(OTHER_BANK_EMAIL, "A+", 99)

        self.login(BANK_EMAIL)
        body = self.ask("مخزوني كام من A+؟")
        self.assertEqual(body["intent"], "stock_of_type")
        self.assertIn("6", body["reply"])
        self.assertNotIn("99", body["reply"])

    def test_a_bank_asking_for_its_stock_never_sees_another_centre(self):
        self.set_stock(OTHER_BANK_EMAIL, "B-", 42)
        self.login(BANK_EMAIL)
        body = self.ask("إيه المخزون بتاعي؟")
        self.assertEqual(body["intent"], "stock")
        self.assertIn("A+", body["reply"])
        self.assertNotIn("42", body["reply"])

    def test_a_hospital_gets_its_own_stock_not_a_banks(self):
        self.set_stock(BANK_EMAIL, "O-", 12)
        self.login(HOSPITAL_EMAIL)
        body = self.ask("عندي كام وحدة O-؟")
        self.assertEqual(body["intent"], "stock_of_type")
        self.assertIn("0", body["reply"])
        self.assertNotIn("12", body["reply"])

    def test_who_has_a_type_lists_compatible_centres(self):
        self.clear_bank_stock()
        self.set_stock(BANK_EMAIL, "O-", 5)
        self.login(HOSPITAL_EMAIL)
        body = self.ask("مين عنده A+؟")
        self.assertEqual(body["intent"], "who_has")
        self.assertIn("Blood Center One", body["reply"])
        self.assertIn("O-", body["reply"])

    def test_who_has_without_a_type_asks_for_one(self):
        self.login(HOSPITAL_EMAIL)
        body = self.ask("مين عنده دم؟")
        self.assertEqual(body["intent"], "who_has_help")

    def test_pending_requests_are_scoped_to_the_caller(self):
        self.login(HOSPITAL_EMAIL)
        self.client.post(
            "/api/hospital/requests",
            json={"bloodType": "A+", "quantity": 3, "urgency": "critical"},
        )

        body = self.ask("إيه الطلبات المعلقة عندي؟")
        self.assertEqual(body["intent"], "pending")
        self.assertIn("Hospital One", body["reply"])

        self.login(OTHER_BANK_EMAIL)
        body = self.ask("الطلبات المعلقة")
        self.assertEqual(body["intent"], "pending")
        self.assertNotIn("Hospital One", body["reply"])

    def test_the_fixed_how_to_answers(self):
        self.login(BANK_EMAIL)
        self.assertEqual(self.ask("إزاي أوافق على طلب؟")["intent"], "approve_help")
        self.assertEqual(self.ask("إزاي ألغي طلب؟")["intent"], "cancel_help")
        self.assertIn("Requests", self.ask("إزاي أوافق على طلب؟")["reply"])

        self.login(HOSPITAL_EMAIL)
        body = self.ask("إزاي أعمل طلب دم؟")
        self.assertEqual(body["intent"], "request_help")
        self.assertIn("Blood Request", body["reply"])

    def test_the_wrong_role_gets_an_honest_answer(self):
        self.login(HOSPITAL_EMAIL)
        body = self.ask("إزاي أوافق على طلب؟")
        self.assertIn("بنك الدم", body["reply"])

    def test_donor_questions_are_for_a_bank(self):
        self.login(BANK_EMAIL)
        self.client.post(
            "/api/donation-center/donors",
            json={"name": "Test Donor", "bloodType": "O-"},
        )
        body = self.ask("المتبرعين عندي؟")
        self.assertEqual(body["intent"], "donors")
        self.assertIn("Test Donor", body["reply"])
        self.assertIn("90", body["reply"])

    def test_the_admin_gets_a_network_summary(self):
        self.login_admin()
        body = self.ask("نظرة عامة على الشبكة")
        self.assertEqual(body["intent"], "network")
        self.assertIn("بنك دم", body["reply"])

    def test_an_unknown_question_gets_the_help_list(self):
        self.login(BANK_EMAIL)
        body = self.ask("امتى هينزل المطر بكرة؟")
        self.assertEqual(body["intent"], "help")
        self.assertIn("إزاي أعمل طلب دم", body["reply"])

    def test_a_very_long_question_is_refused(self):
        self.login(BANK_EMAIL)
        self.assertEqual(
            self.client.post(
                "/api/assistant/ask",
                json={"question": "x" * 400},
            ).status_code,
            400,
        )

    def test_the_pages_include_the_panel_and_it_is_served(self):
        self.login_admin()
        pages = (("/admin", None),)
        for path, email in (
            ("/hospital", HOSPITAL_EMAIL),
            ("/donation-center", BANK_EMAIL),
            ("/admin", None),
        ):
            if email:
                self.login(email)
            else:
                self.login_admin()
            html = self.client.get(path).get_data(as_text=True)
            self.assertIn("/static/assistant/js/assistant.js", html, path)
        self.assertEqual(
            self.client.get("/static/assistant/js/assistant.js").status_code,
            200,
        )
