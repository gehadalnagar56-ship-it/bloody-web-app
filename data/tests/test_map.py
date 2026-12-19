"""Tests for the map: coordinates, the endpoint, and the admin setting them."""
from data.db import get_db
from data.locations import coordinates_for_city, normalize_city
from testkit import AppTestCase


class CoordinateSeedTests(AppTestCase):
    def test_the_seeded_organizations_have_a_pin(self):
        connection = get_db()
        try:
            banks = connection.execute(
                "SELECT COUNT(*) AS c FROM Banks "
                "WHERE latitude IS NULL OR longitude IS NULL"
            ).fetchone()["c"]
            hospitals = connection.execute(
                "SELECT COUNT(*) AS c FROM Hospitals "
                "WHERE latitude IS NULL OR longitude IS NULL"
            ).fetchone()["c"]
            placed = connection.execute(
                "SELECT city, latitude, longitude FROM Banks "
                "WHERE city = 'Cairo' LIMIT 1"
            ).fetchone()
        finally:
            connection.close()

        self.assertEqual(banks, 0)
        self.assertEqual(hospitals, 0)
        self.assertIsNotNone(placed)
        # Cairo, not the middle of the sea.
        self.assertAlmostEqual(placed["latitude"], 30.04, delta=0.2)
        self.assertAlmostEqual(placed["longitude"], 31.24, delta=0.2)

    def test_an_unknown_city_gets_no_pin_and_does_not_break_startup(self):
        self.assertIsNone(coordinates_for_city("Atlantis"))
        self.assertIsNone(coordinates_for_city(None))
        self.assertIsNone(coordinates_for_city("Not set"))

    def test_city_names_are_normalised(self):
        self.assertEqual(normalize_city("  Shebin El-Kom "), "shebin el-kom")
        self.assertEqual(
            coordinates_for_city("Shebin El-Kom"),
            coordinates_for_city("shebin el kom"),
        )

    def test_two_organizations_in_one_city_do_not_sit_on_one_point(self):
        self.assertNotEqual(
            coordinates_for_city("Cairo", 1),
            coordinates_for_city("Cairo", 2),
        )


class MapEndpointTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            "map-bank@example.com",
            "Map Bank",
            "Bank_Staff",
            "+1 202 555 0701",
        )
        self.login("map-bank@example.com")
        self.client.post(
            "/api/donation-center/stock",
            json={"bloodType": "O-", "quantity": 7},
        )
        # A newly registered organization has no pin until somebody sets one,
        # so place this one the way an admin would.
        self.login_admin()
        organizations = self.client.get("/api/admin/dashboard").get_json()[
            "organizations"
        ]
        self.bank = next(row for row in organizations if row["name"] == "Map Bank")
        response = self.client.put(
            "/api/admin/organizations/bank/{}/coordinates".format(self.bank["id"]),
            json={"latitude": 30.05, "longitude": 31.25},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.login("map-bank@example.com")

    def test_the_map_needs_a_session(self):
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/map/organizations").status_code, 401)

    def test_the_map_lists_banks_with_their_stock_and_hospitals(self):
        body = self.client.get("/api/map/organizations").get_json()
        self.assertIn("banks", body)
        self.assertIn("hospitals", body)
        self.assertTrue(body["banks"])
        self.assertTrue(body["hospitals"])

        bank = next(
            row for row in body["banks"] if row["name"] == "Map Bank"
        )
        self.assertIsNotNone(bank["latitude"])
        self.assertIsNotNone(bank["longitude"])
        self.assertEqual(bank["stock"], [{"type_name": "O-", "quantity": 7}])

        hospital = body["hospitals"][0]
        self.assertNotIn("stock", hospital)

    def test_the_pages_include_the_map(self):
        self.login_admin()
        self.register_and_approve(
            "map-hospital@example.com",
            "Map Hospital",
            "Hospital_Staff",
            "+1 202 555 0703",
        )
        for path, email in (
            ("/hospital", "map-hospital@example.com"),
            ("/donation-center", "map-bank@example.com"),
        ):
            self.login(email)
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200, path)
            html = page.get_data(as_text=True)
            self.assertIn('id="organizationMap"', html, path)
            self.assertIn("/static/data/js/map.js", html, path)
            self.assertIn("leaflet", html.lower(), path)

    def test_the_map_script_is_served(self):
        self.assertEqual(
            self.client.get("/static/data/js/map.js").status_code,
            200,
        )


class AdminCoordinatesTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.register_and_approve(
            "pin-bank@example.com",
            "Pin Bank",
            "Bank_Staff",
            "+1 202 555 0702",
        )
        organizations = self.client.get("/api/admin/dashboard").get_json()[
            "organizations"
        ]
        self.organization = next(
            row for row in organizations if row["name"] == "Pin Bank"
        )

    def test_the_admin_dashboard_carries_the_coordinates(self):
        self.assertIn("latitude", self.organization)
        self.assertIn("longitude", self.organization)

    def test_an_admin_can_move_a_pin(self):
        response = self.client.put(
            "/api/admin/organizations/bank/{}/coordinates".format(
                self.organization["id"]
            ),
            json={"latitude": 30.1234, "longitude": 31.5678},
        )
        self.assertEqual(response.status_code, 200, response.get_json())

        body = self.client.get("/api/map/organizations").get_json()
        bank = next(row for row in body["banks"] if row["name"] == "Pin Bank")
        self.assertEqual(bank["latitude"], 30.1234)
        self.assertEqual(bank["longitude"], 31.5678)

        entries = self.client.get("/api/admin/audit-log").get_json()["entries"]
        self.assertTrue(
            any(row["action"] == "organization.location" for row in entries)
        )

    def test_bad_coordinates_are_refused(self):
        for payload in (
            {"latitude": "abc", "longitude": 31.0},
            {"latitude": 91, "longitude": 31.0},
            {"latitude": 30.0, "longitude": -181},
            {"latitude": None, "longitude": None},
        ):
            response = self.client.put(
                "/api/admin/organizations/bank/{}/coordinates".format(
                    self.organization["id"]
                ),
                json=payload,
            )
            self.assertEqual(response.status_code, 400, payload)

    def test_an_unknown_organization_or_kind_is_refused(self):
        self.assertEqual(
            self.client.put(
                "/api/admin/organizations/bank/999999/coordinates",
                json={"latitude": 30.0, "longitude": 31.0},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.put(
                "/api/admin/organizations/clinic/{}/coordinates".format(
                    self.organization["id"]
                ),
                json={"latitude": 30.0, "longitude": 31.0},
            ).status_code,
            400,
        )

    def test_only_an_admin_may_move_a_pin(self):
        self.login("pin-bank@example.com")
        self.assertEqual(
            self.client.put(
                "/api/admin/organizations/bank/{}/coordinates".format(
                    self.organization["id"]
                ),
                json={"latitude": 30.0, "longitude": 31.0},
            ).status_code,
            403,
        )
