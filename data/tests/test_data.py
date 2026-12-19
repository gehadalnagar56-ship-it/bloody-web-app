"""Tests for the data part: connection layer, schema, seeding, migrations."""
import sqlite3
from pathlib import Path
from unittest import mock

from werkzeug.security import check_password_hash

import config
from data import db as data_db
from data import init_db as data_init
from testkit import AppTestCase, application


class DataTests(AppTestCase):
    def test_schema_files_are_in_this_folder(self):
        for name in (
            "schema.sql",
            "schema_postgres.sql",
            "seed.sql",
            "seed_postgres.sql",
            "blood_bank_full.sql",
        ):
            self.assertTrue((config.BASE_DIR / "data" / "database" / name).exists(), name)

    def test_production_stock_csv_import_is_idempotent(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            (config.BASE_DIR / "data" / "database" / "schema.sql").read_text(
                encoding="utf-8"
            )
        )
        connection.executescript(
            (config.BASE_DIR / "data" / "database" / "seed.sql").read_text(
                encoding="utf-8"
            )
        )
        with mock.patch.object(config, "IS_POSTGRES", False), mock.patch.object(
            config, "IS_PRODUCTION", True
        ):
            data_init._ensure_app_migrations_table(connection)
            data_init._import_stock_csv(connection)
            data_init._import_stock_csv(connection)

        organization_count = sum(
            connection.execute("SELECT COUNT(*) FROM {}".format(table)).fetchone()[0]
            for table in ("Banks", "Hospitals")
        )
        stock_count = sum(
            connection.execute("SELECT COUNT(*) FROM {}".format(table)).fetchone()[0]
            for table in ("Bank_Stock", "Hospital_Stock")
        )
        migration_count = connection.execute(
            "SELECT COUNT(*) FROM App_Migrations WHERE migration_key = ?",
            ("v1_stock_csv_egypt",),
        ).fetchone()[0]
        self.assertEqual(organization_count, 28)
        self.assertEqual(stock_count, 224)
        self.assertEqual(migration_count, 1)
        connection.close()

    def test_organizations_endpoint_lists_reference_data(self):
        self.client.post("/api/logout")
        body = self.client.get("/api/organizations").get_json()
        self.assertIn("hospitals", body)
        self.assertIn("banks", body)
        self.assertTrue(body["hospitals"])
        self.assertTrue(body["banks"])

    def test_postgres_adapter_translates_placeholders_and_returns_ids(self):
        raw_connection = mock.Mock()
        raw_connection.execute.return_value.fetchone.return_value = {"donor_id": 42}
        connection = data_db.PostgresConnection(raw_connection)

        with mock.patch.object(config, "IS_POSTGRES", True):
            donor_id = data_db._insert_id(
                connection,
                "INSERT INTO Donors (donor_name) VALUES (?)",
                ("Test Donor",),
                "donor_id",
            )
        self.assertEqual(donor_id, 42)
        raw_connection.execute.assert_called_once_with(
            "INSERT INTO Donors (donor_name) VALUES (%s) RETURNING donor_id",
            ("Test Donor",),
        )

        connection.executemany(
            "INSERT INTO Hospital_Stock (hospital_id, type_id) VALUES (?, ?)",
            [(1, 1)],
        )
        raw_connection.cursor.return_value.executemany.assert_called_once_with(
            "INSERT INTO Hospital_Stock (hospital_id, type_id) VALUES (%s, %s)",
            [(1, 1)],
        )
        connection.execute(
            """
            INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(hospital_id, type_id)
            DO UPDATE SET quantity = Hospital_Stock.quantity + excluded.quantity
            """,
            (1, 1, 2),
        )
        raw_connection.execute.assert_any_call(
            """
            INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
            VALUES (%s, %s, %s)
            ON CONFLICT(hospital_id, type_id)
            DO UPDATE SET quantity = Hospital_Stock.quantity + excluded.quantity
            """,
            (1, 1, 2),
        )

    def test_vercel_preview_uses_local_database_instead_of_production_postgres(self):
        should_use_postgres = config._should_use_postgres
        self.assertFalse(should_use_postgres("postgresql://example", True, "preview"))
        self.assertTrue(should_use_postgres("postgresql://example", True, "production"))
        self.assertTrue(should_use_postgres("postgresql://example", False, "preview"))
        self.assertFalse(should_use_postgres(None, False, "production"))

    def test_full_dataset_import_is_idempotent_and_preserves_admin(self):
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            (config.BASE_DIR / "data" / "database" / "schema.sql").read_text(encoding="utf-8")
        )
        admin_password_hash = data_init.generate_password_hash(
            "preserve-existing-admin"
        )
        connection.execute(
            """
            INSERT INTO Users
                (bank_id, hospital_id, username, password_hash, role, account_status)
            VALUES (NULL, NULL, 'admin', ?, 'System_Admin', 'Approved')
            """,
            (admin_password_hash,),
        )
        connection.commit()

        data_init._import_full_dataset(connection)
        data_init._import_full_dataset(connection)

        expected_counts = {
            "Banks": 36,
            "Hospitals": 38,
            "Blood_Types": 8,
            "Donors": 0,
            "Users": 29,
            "Bank_Stock": 96,
            "Hospital_Stock": 128,
            "Transfers": 12,
        }
        for table, expected_count in expected_counts.items():
            actual_count = connection.execute(
                "SELECT COUNT(*) FROM {}".format(table)
            ).fetchone()[0]
            self.assertEqual(actual_count, expected_count, table)

        admin = connection.execute(
            "SELECT password_hash FROM Users WHERE username = 'admin'"
        ).fetchone()
        self.assertEqual(admin["password_hash"], admin_password_hash)
        imported_staff = connection.execute(
            "SELECT password_hash, account_status FROM Users "
            "WHERE username = 'bank_nbtc'"
        ).fetchone()
        self.assertEqual(imported_staff["account_status"], "Pending")
        self.assertTrue(
            check_password_hash(
                imported_staff["password_hash"],
                "test-staff-password",
            )
        )
        connection.close()

    def test_cleanup_removes_personal_named_organizations(self):
        connection = data_db.get_db()
        hospital_id = data_db._insert_id(
            connection,
            "INSERT INTO Hospitals (hospital_name, city) VALUES (?, ?)",
            ("Hosam Test Hospital", "Not set"),
            "hospital_id",
        )
        bank_id = data_db._insert_id(
            connection,
            "INSERT INTO Banks (bank_name, city) VALUES (?, ?)",
            ("Yo Donation Center", "Not set"),
            "bank_id",
        )
        connection.commit()

        data_init._remove_registered_personal_organizations(connection)
        connection.commit()

        self.assertIsNone(
            connection.execute(
                "SELECT hospital_id FROM Hospitals WHERE hospital_id = ?",
                (hospital_id,),
            ).fetchone()
        )
        self.assertIsNone(
            connection.execute(
                "SELECT bank_id FROM Banks WHERE bank_id = ?",
                (bank_id,),
            ).fetchone()
        )
        connection.close()

    def test_production_admin_accounts_are_created_as_approved_admins(self):
        admin_passwords = {
            "blood_admin": "Unique-BloodAdmin-Password-2026",
            "network_admin": "Unique-NetworkAdmin-Password-2026",
            "center_admin": "Unique-CenterAdmin-Password-2026",
            "hospital_admin": "Unique-HospitalAdmin-Password-2026",
            "system_admin": "Unique-SystemAdmin-Password-2026",
        }
        with self.assertRaises(RuntimeError):
            config._validate_production_admin_passwords(
                {"blood_admin": admin_passwords["blood_admin"], "network_admin": ""}
            )
        with self.assertRaises(RuntimeError):
            config._validate_production_admin_passwords(
                {username: "same-password-for-all-2026" for username in admin_passwords}
            )
        with self.assertRaises(RuntimeError):
            config._validate_production_admin_passwords(
                {username: "short-password" for username in admin_passwords}
            )

        with application.app.app_context():
            connection = data_db.get_db()
            admin = connection.execute(
                "SELECT password_hash FROM Users WHERE username = 'test-admin'"
            ).fetchone()
            original_admin_password_hash = admin["password_hash"]
            connection.execute(
                """
                UPDATE Users
                SET role = 'Bank_Staff', account_status = 'Pending'
                WHERE username = 'blood_admin'
                """
            )

            data_init._sync_production_admin_accounts(connection, admin_passwords)
            data_init._sync_production_admin_accounts(connection, admin_passwords)
            connection.commit()

            for username, password in admin_passwords.items():
                user = connection.execute(
                    "SELECT password_hash, role, account_status FROM Users "
                    "WHERE username = ?",
                    (username,),
                ).fetchone()
                self.assertEqual(user["role"], "System_Admin")
                self.assertEqual(user["account_status"], "Approved")
                self.assertTrue(
                    check_password_hash(
                        user["password_hash"],
                        password,
                    )
                )
            remaining_admin = connection.execute(
                "SELECT password_hash FROM Users WHERE username = 'test-admin'"
            ).fetchone()
            self.assertEqual(
                remaining_admin["password_hash"],
                original_admin_password_hash,
            )
            connection.close()

        guest = self.client
        for username, password in admin_passwords.items():
            guest.post("/api/logout")
            response = guest.post(
                "/api/login",
                json={"username": username, "password": password},
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(guest.get("/api/admin/dashboard").status_code, 200)
            guest.post("/api/logout")
            rejected_legacy_password = guest.post(
                "/api/login",
                json={
                    "username": username,
                    "password": config.DEMO_ACCOUNTS[username][0],
                },
            )
            self.assertEqual(rejected_legacy_password.status_code, 401)

    def test_production_bootstrap_does_not_seed_demo_organizations(self):
        original_path = config.DATABASE_PATH
        original_production_setting = config.IS_PRODUCTION
        production_path = Path(original_path).parent / "production.db"
        try:
            config.DATABASE_PATH = production_path
            config.IS_PRODUCTION = True
            application.init_db()
            connection = sqlite3.connect(production_path)
            try:
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM Banks").fetchone()[0],
                    12,
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM Hospitals").fetchone()[0],
                    16,
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM Bank_Stock").fetchone()[0],
                    96,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM Hospital_Stock"
                    ).fetchone()[0],
                    128,
                )
                self.assertEqual(
                    connection.execute("SELECT COUNT(*) FROM Blood_Types").fetchone()[0],
                    8,
                )
                self.assertEqual(
                    connection.execute(
                        "SELECT COUNT(*) FROM Users WHERE username = 'admin'"
                    ).fetchone()[0],
                    0,
                )
            finally:
                connection.close()
        finally:
            config.DATABASE_PATH = original_path
            config.IS_PRODUCTION = original_production_setting
