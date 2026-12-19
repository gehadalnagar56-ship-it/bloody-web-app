"""Tests for the startup migrations: an existing database is upgraded in place."""
import sqlite3
import unittest
import unittest.mock

import config
from data import init_db as data_init

OLD_SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE Banks (
    bank_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT
);

CREATE TABLE Hospitals (
    hospital_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT
);

CREATE TABLE Blood_Types (
    type_id INTEGER PRIMARY KEY AUTOINCREMENT,
    type_name TEXT NOT NULL UNIQUE
);

CREATE TABLE Donors (
    donor_id INTEGER PRIMARY KEY AUTOINCREMENT,
    donor_name TEXT NOT NULL,
    phone TEXT
);

CREATE TABLE Users (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_id INTEGER,
    hospital_id INTEGER,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    account_status TEXT NOT NULL DEFAULT 'Pending'
);

CREATE TABLE Requests (
    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_id INTEGER NOT NULL,
    type_id INTEGER NOT NULL,
    created_by INTEGER NOT NULL,
    accepted_by INTEGER,
    quantity INTEGER NOT NULL,
    request_date DATETIME DEFAULT CURRENT_TIMESTAMP,
    status TEXT NOT NULL DEFAULT 'Pending'
);
"""


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(OLD_SCHEMA)
        self.connection.execute(
            "INSERT INTO Blood_Types (type_name) VALUES ('O-'), ('A+')"
        )
        self.connection.execute(
            "INSERT INTO Donors (donor_name, phone) VALUES ('Old Donor', '0100')"
        )
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def _columns(self, table):
        return {
            row["name"]
            for row in self.connection.execute(
                "PRAGMA table_info({})".format(table)
            )
        }

    def test_a_database_from_before_this_batch_gains_the_new_columns(self):
        self.assertNotIn("type_id", self._columns("Donors"))
        self.assertNotIn("last_donation_date", self._columns("Donors"))

        with unittest.mock.patch.object(config, "IS_POSTGRES", False):
            data_init._migrate_database(self.connection)
        self.connection.commit()

        donor_columns = self._columns("Donors")
        self.assertIn("type_id", donor_columns)
        self.assertIn("last_donation_date", donor_columns)

        audit_columns = self._columns("Audit_Log")
        for column in ("log_id", "user_id", "username", "role", "action",
                       "entity", "entity_id", "details", "created_at"):
            self.assertIn(column, audit_columns)

    def test_the_existing_donor_row_survives_the_migration(self):
        with unittest.mock.patch.object(config, "IS_POSTGRES", False):
            data_init._migrate_database(self.connection)
        self.connection.commit()

        donor = self.connection.execute(
            "SELECT donor_name, phone, type_id, last_donation_date FROM Donors"
        ).fetchone()
        self.assertEqual(donor["donor_name"], "Old Donor")
        self.assertEqual(donor["phone"], "0100")
        self.assertIsNone(donor["type_id"])
        self.assertIsNone(donor["last_donation_date"])

    def test_running_the_migration_twice_changes_nothing(self):
        with unittest.mock.patch.object(config, "IS_POSTGRES", False):
            data_init._migrate_database(self.connection)
            self.connection.commit()
            data_init._migrate_database(self.connection)
            self.connection.commit()

        for migration_key in ("v1_donors_eligibility", "v1_audit_log"):
            applied = self.connection.execute(
                "SELECT COUNT(*) AS count FROM App_Migrations "
                "WHERE migration_key = ?",
                (migration_key,),
            ).fetchone()["count"]
            self.assertEqual(applied, 1, migration_key)
        self.assertEqual(
            self.connection.execute("SELECT COUNT(*) AS count FROM Donors")
            .fetchone()["count"],
            1,
        )
