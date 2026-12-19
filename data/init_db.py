"""Database creation, migrations and seed data.

Owner: the data part. Runs once at startup (see app.py) and turns an empty
database into a usable one: tables, blood types, the bundled network
dataset, the bootstrap admin accounts and the small additive migrations.
"""
import csv
import re
import sqlite3
from pathlib import Path

from werkzeug.security import generate_password_hash

import config
from data.db import _execute_script, _insert_id, get_db
from data.locations import coordinates_for_city

DATABASE_DIR = Path(__file__).resolve().parent / "database"


def _sync_production_admin_accounts(connection, accounts):
    for username, password in accounts.items():
        if username == config.ADMIN_USERNAME:
            raise RuntimeError(
                "An additional admin username cannot match ADMIN_USERNAME."
            )

        password_hash = generate_password_hash(password)
        existing = connection.execute(
            "SELECT user_id FROM Users WHERE username = ?",
            (username,),
        ).fetchone()
        if existing is None:
            _insert_id(
                connection,
                """
                INSERT INTO Users
                    (bank_id, hospital_id, username, password_hash,
                     role, account_status)
                VALUES (NULL, NULL, ?, ?, 'System_Admin', 'Approved')
                """,
                (username, password_hash),
                "user_id",
            )
        else:
            connection.execute(
                """
                UPDATE Users
                SET bank_id = NULL, hospital_id = NULL, password_hash = ?,
                    role = 'System_Admin', account_status = 'Approved'
                WHERE user_id = ?
                """,
                (password_hash, existing["user_id"]),
            )


def _ensure_app_migrations_table(connection):
    timestamp_default = (
        "CURRENT_TIMESTAMP::text" if config.IS_POSTGRES else "CURRENT_TIMESTAMP"
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS App_Migrations (
            migration_key TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT {}
        )
        """.format(timestamp_default)
    )


def _table_columns(connection, table):
    """The column names a table already has, on either database."""
    if config.IS_POSTGRES:
        return {
            row["column_name"]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = current_schema() AND table_name = ?",
                (table.lower(),),
            )
        }
    return {
        row["name"]
        for row in connection.execute("PRAGMA table_info({})".format(table))
    }


def _ensure_donor_columns(connection):
    """Migration v1_donors_eligibility: a donor's blood type and last donation.

    Both columns are nullable, so the donors already in the table stay valid
    and simply have no blood type until somebody edits them.
    """
    columns = _table_columns(connection, "Donors")
    donor_columns = {
        "type_id": "INTEGER REFERENCES Blood_Types(type_id)",
        "last_donation_date": "TEXT",
    }
    for name, definition in donor_columns.items():
        if name not in columns:
            connection.execute(
                "ALTER TABLE Donors ADD COLUMN {} {}".format(name, definition)
            )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_donors_type ON Donors (type_id)"
    )


def _backfill_coordinates(connection):
    """Give every organization without a pin the approximate point of its city."""
    for table, id_column in (("Banks", "bank_id"), ("Hospitals", "hospital_id")):
        rows = connection.execute(
            "SELECT {} AS id, city FROM {} "
            "WHERE latitude IS NULL OR longitude IS NULL".format(id_column, table)
        ).fetchall()
        for row in rows:
            point = coordinates_for_city(row["city"], row["id"])
            if point is None:
                continue
            connection.execute(
                "UPDATE {} SET latitude = ?, longitude = ? WHERE {} = ?".format(
                    table, id_column
                ),
                (point[0], point[1], row["id"]),
            )


def _ensure_organization_coordinates(connection):
    """Migration v1_organization_coordinates: a pin on the map per organization.

    Adds the two columns, then fills them for every row that has none, using the
    approximate city table in ``data/locations.py``. The backfill runs on every
    startup and only touches rows without coordinates, so organizations imported
    later still get a pin and a coordinate an admin corrected is never
    overwritten.
    """
    column_type = "DOUBLE PRECISION" if config.IS_POSTGRES else "REAL"
    for table in ("Banks", "Hospitals"):
        columns = _table_columns(connection, table)
        for name in ("latitude", "longitude"):
            if name not in columns:
                connection.execute(
                    "ALTER TABLE {} ADD COLUMN {} {}".format(table, name, column_type)
                )
    _backfill_coordinates(connection)


def _ensure_audit_log_table(connection):
    """Migration v1_audit_log: who changed which row, and when.

    ``user_id`` has no foreign key on purpose: deleting an account must not
    delete the record of what that account did.
    """
    if config.IS_POSTGRES:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Audit_Log (
                log_id SERIAL PRIMARY KEY,
                user_id INTEGER,
                username TEXT,
                role TEXT,
                action TEXT NOT NULL,
                entity TEXT NOT NULL,
                entity_id TEXT,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP::text
            )
            """
        )
    else:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Audit_Log (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                role TEXT,
                action TEXT NOT NULL,
                entity TEXT NOT NULL,
                entity_id TEXT,
                details TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_log_entity "
        "ON Audit_Log (entity, log_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_audit_log_user "
        "ON Audit_Log (user_id, log_id)"
    )


def _ensure_login_attempts_table(connection):
    """Migration v1_login_rate_limit: failed sign-ins survive a restart."""
    if config.IS_POSTGRES:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Login_Attempts (
                attempt_key TEXT PRIMARY KEY,
                failures INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )
    else:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Login_Attempts (
                attempt_key TEXT PRIMARY KEY,
                failures INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT,
                updated_at TEXT NOT NULL
            )
            """
        )


def _ensure_donor_appointments_table(connection):
    """Migration v1_donor_appointments: a donor's slot at a donation centre."""
    serial = "SERIAL" if config.IS_POSTGRES else "INTEGER"
    primary = "" if config.IS_POSTGRES else " PRIMARY KEY AUTOINCREMENT"
    if config.IS_POSTGRES:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Donor_Appointments (
                appointment_id SERIAL PRIMARY KEY,
                donor_id INTEGER NOT NULL REFERENCES Donors(donor_id),
                bank_id INTEGER NOT NULL REFERENCES Banks(bank_id),
                scheduled_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Booked',
                notes TEXT,
                created_by INTEGER REFERENCES Users(user_id),
                created_at TEXT DEFAULT CURRENT_TIMESTAMP::text,
                CHECK (status IN ('Booked', 'Confirmed', 'Cancelled', 'Completed'))
            )
            """
        )
    else:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Donor_Appointments (
                appointment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                donor_id INTEGER NOT NULL REFERENCES Donors(donor_id),
                bank_id INTEGER NOT NULL REFERENCES Banks(bank_id),
                scheduled_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Booked',
                notes TEXT,
                created_by INTEGER REFERENCES Users(user_id),
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                CHECK (status IN ('Booked', 'Confirmed', 'Cancelled', 'Completed'))
            )
            """
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_appointments_bank_time "
        "ON Donor_Appointments (bank_id, scheduled_at)"
    )


def _record_migration(connection, migration_key):
    applied = connection.execute(
        "SELECT migration_key FROM App_Migrations WHERE migration_key = ?",
        (migration_key,),
    ).fetchone()
    if applied is None:
        connection.execute(
            "INSERT INTO App_Migrations (migration_key) VALUES (?)",
            (migration_key,),
        )


def _import_stock_csv(connection):
    if not config.IS_PRODUCTION:
        return

    migration_key = "v1_stock_csv_egypt"
    if connection.execute(
        "SELECT migration_key FROM App_Migrations WHERE migration_key = ?",
        (migration_key,),
    ).fetchone():
        return

    stock_path = DATABASE_DIR / "stock.csv"
    with stock_path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        expected_columns = {"organization", "city", "blood_type", "quantity"}
        if not reader.fieldnames or not expected_columns.issubset(reader.fieldnames):
            raise RuntimeError("The stock CSV is missing required columns.")

        organizations = {"bank": set(), "hospital": set()}
        stock_rows = []
        seen_rows = set()
        bank_pattern = re.compile(r"\b(?:blood bank|blood transfusion center)\b", re.I)
        for line_number, row in enumerate(reader, start=2):
            name = row["organization"].strip()
            city = row["city"].strip()
            blood_type = row["blood_type"].strip()
            try:
                quantity = int(row["quantity"])
            except (TypeError, ValueError) as error:
                raise RuntimeError(
                    "Invalid quantity in stock CSV at line {}.".format(line_number)
                ) from error
            if not name or not city or quantity < 0:
                raise RuntimeError(
                    "Invalid organization, city, or quantity in stock CSV at line {}."
                    .format(line_number)
                )
            category = "bank" if bank_pattern.search(name) else "hospital"
            row_key = (category, name, city, blood_type)
            if row_key in seen_rows:
                raise RuntimeError(
                    "Duplicate stock row in stock CSV at line {}.".format(line_number)
                )
            seen_rows.add(row_key)
            organizations[category].add((name, city))
            stock_rows.append((category, name, city, blood_type, quantity))

    blood_type_ids = {
        row["type_name"]: row["type_id"]
        for row in connection.execute(
            "SELECT type_id, type_name FROM Blood_Types"
        ).fetchall()
    }
    if any(row[3] not in blood_type_ids for row in stock_rows):
        raise RuntimeError("The stock CSV contains an unknown blood type.")

    organization_tables = {
        "bank": ("Banks", "bank_id", "bank_name"),
        "hospital": ("Hospitals", "hospital_id", "hospital_name"),
    }
    organization_ids = {}
    coordinate_updates = {"bank": [], "hospital": []}
    for category, (table, id_column, name_column) in organization_tables.items():
        existing_ids = {
            (row[name_column], row["city"]): row[id_column]
            for row in connection.execute(
                "SELECT {}, {}, city FROM {}".format(
                    id_column, name_column, table
                )
            ).fetchall()
        }
        missing = organizations[category] - set(existing_ids)
        if missing:
            connection.executemany(
                "INSERT INTO {} ({}, city) VALUES (?, ?)".format(table, name_column),
                sorted(missing),
            )
        organization_ids[category] = {
            (row[name_column], row["city"]): row[id_column]
            for row in connection.execute(
                "SELECT {}, {}, city FROM {}".format(
                    id_column, name_column, table
                )
            ).fetchall()
        }
        for name, city in organizations[category]:
            organization_id = organization_ids[category][(name, city)]
            coordinates = coordinates_for_city(city, organization_id)
            if coordinates is not None:
                coordinate_updates[category].append(
                    (coordinates[0], coordinates[1], organization_id)
                )
        if coordinate_updates[category]:
            connection.executemany(
                "UPDATE {} SET latitude = ?, longitude = ? WHERE {} = ?".format(
                    table, id_column
                ),
                coordinate_updates[category],
            )

    stock_batches = {"bank": [], "hospital": []}
    for category, name, city, blood_type, quantity in stock_rows:
        stock_batches[category].append(
            (
                organization_ids[category][(name, city)],
                blood_type_ids[blood_type],
                quantity,
            )
        )
    for category, stock in stock_batches.items():
        if not stock:
            continue
        foreign_key = "bank_id" if category == "bank" else "hospital_id"
        stock_table = "Bank_Stock" if category == "bank" else "Hospital_Stock"
        connection.executemany(
            """
            INSERT INTO {} ({}, type_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT ({}, type_id)
            DO UPDATE SET quantity = excluded.quantity
            """.format(stock_table, foreign_key, foreign_key),
            stock,
        )

    _record_migration(connection, migration_key)


def _migrate_database(connection):
    for table in ("Hospitals", "Banks"):
        columns = _table_columns(connection, table)
        if "phone" not in columns:
            connection.execute("ALTER TABLE {} ADD COLUMN phone TEXT".format(table))

    columns = _table_columns(connection, "Requests")
    request_columns = {
        "urgency": "TEXT NOT NULL DEFAULT 'routine'",
        "contact_phone": "TEXT",
        "notes": "TEXT",
    }
    for name, definition in request_columns.items():
        if name not in columns:
            connection.execute(
                "ALTER TABLE Requests ADD COLUMN {} {}".format(name, definition)
            )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_requests_hospital_date "
        "ON Requests (hospital_id, request_date)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_requests_status_date "
        "ON Requests (status, request_date)"
    )
    if config.IS_POSTGRES:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Password_Reset_Codes (
                reset_id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0
            )
            """
        )
    else:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS Password_Reset_Codes (
                reset_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
                code_hash TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                used INTEGER NOT NULL DEFAULT 0
            )
            """
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_password_reset_user_created "
        "ON Password_Reset_Codes (user_id, created_at)"
    )
    _ensure_app_migrations_table(connection)
    _ensure_donor_columns(connection)
    _ensure_audit_log_table(connection)
    _ensure_organization_coordinates(connection)
    _ensure_login_attempts_table(connection)
    _ensure_donor_appointments_table(connection)
    _record_migration(connection, "v1_donors_eligibility")
    _record_migration(connection, "v1_audit_log")
    _record_migration(connection, "v1_organization_coordinates")
    _record_migration(connection, "v1_login_rate_limit")
    _record_migration(connection, "v1_donor_appointments")
    if config.IS_POSTGRES:
        transfer_status_migration = connection.execute(
            "SELECT migration_key FROM App_Migrations "
            "WHERE migration_key = ?",
            ("transfers_allow_seed_statuses_v1",),
        ).fetchone()
        if transfer_status_migration is None:
            status_constraints = connection.execute(
                """
                SELECT conname
                FROM pg_constraint
                WHERE conrelid = 'transfers'::regclass
                  AND contype = 'c'
                  AND pg_get_constraintdef(oid) ILIKE '%status%'
                """
            )
            for constraint in status_constraints:
                constraint_name = constraint["conname"].replace('"', '""')
                connection.execute(
                    'ALTER TABLE Transfers DROP CONSTRAINT "{}"'.format(
                        constraint_name
                    )
                )
            connection.execute(
                """
                ALTER TABLE Transfers
                ADD CONSTRAINT transfers_status_check
                CHECK (status IN (
                    'Pending', 'Approved', 'Completed', 'Cancelled', 'Rejected'
                ))
                """
            )
            connection.execute(
                "INSERT INTO App_Migrations (migration_key) VALUES (?)",
                ("transfers_allow_seed_statuses_v1",),
            )


def _remove_registered_personal_organizations(connection):
    bank_names = (
        "حبيبة السيد محمد حسان",
        "habiba elsayed mohamed",
        "test center 2026",
        "zero center test",
    )
    personal_name_patterns = ("%hosam%", "%محمد%", "%yo%")

    for hospital in connection.execute(
        "SELECT hospital_id FROM Hospitals "
        "WHERE LOWER(hospital_name) IN (?, ?, ?, ?, ?) "
        "OR LOWER(hospital_name) LIKE ? OR LOWER(hospital_name) LIKE ? "
        "OR LOWER(hospital_name) LIKE ?",
        (
            "habiba fawzy",
            "حبيبة فوزي",
            "habeba fawzy",
            "habiba",
            "habeba",
            *personal_name_patterns,
        ),
    ).fetchall():
        hospital_id = hospital["hospital_id"]
        connection.execute(
            "DELETE FROM Transfers WHERE to_hospital = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Requests WHERE hospital_id = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Hospital_Stock WHERE hospital_id = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Users WHERE hospital_id = ?", (hospital_id,)
        )
        connection.execute(
            "DELETE FROM Hospitals WHERE hospital_id = ?", (hospital_id,)
        )

    for bank in connection.execute(
        "SELECT bank_id FROM Banks "
        "WHERE LOWER(bank_name) IN (?, ?, ?, ?) "
        "OR LOWER(bank_name) LIKE ? OR LOWER(bank_name) LIKE ? "
        "OR LOWER(bank_name) LIKE ?",
        (*bank_names, *personal_name_patterns),
    ).fetchall():
        bank_id = bank["bank_id"]
        connection.execute(
            "DELETE FROM Transfers WHERE from_bank = ? OR to_bank = ?",
            (bank_id, bank_id),
        )
        connection.execute(
            "DELETE FROM Requests WHERE accepted_by = ?", (bank_id,)
        )
        connection.execute(
            "DELETE FROM Bank_Stock WHERE bank_id = ?", (bank_id,)
        )
        connection.execute(
            "DELETE FROM Users WHERE bank_id = ?", (bank_id,)
        )
        connection.execute(
            "DELETE FROM Banks WHERE bank_id = ?", (bank_id,)
        )


def _import_full_dataset(connection):
    _ensure_app_migrations_table(connection)
    migration_key = "blood_bank_full_dataset_v2_kaggle_egypt"
    applied = connection.execute(
        "SELECT migration_key FROM App_Migrations WHERE migration_key = ?",
        (migration_key,),
    ).fetchone()
    if applied is not None:
        return

    source = sqlite3.connect(":memory:")
    source.row_factory = sqlite3.Row
    try:
        source.executescript(
            (DATABASE_DIR / "blood_bank_full.sql").read_text(
                encoding="utf-8"
            )
        )

        bank_ids = {}
        for bank in source.execute(
            "SELECT bank_id, bank_name, city, address, phone FROM Banks"
        ):
            existing = connection.execute(
                "SELECT bank_id FROM Banks WHERE bank_name = ? LIMIT 1",
                (bank["bank_name"],),
            ).fetchone()
            if existing is None:
                bank_id = _insert_id(
                    connection,
                    "INSERT INTO Banks (bank_name, city, address, phone) "
                    "VALUES (?, ?, ?, ?)",
                    (bank["bank_name"], bank["city"], bank["address"], bank["phone"]),
                    "bank_id",
                )
            else:
                bank_id = existing["bank_id"]
            bank_ids[bank["bank_id"]] = bank_id

        hospital_ids = {}
        for hospital in source.execute(
            "SELECT hospital_id, hospital_name, city, address, phone FROM Hospitals"
        ):
            existing = connection.execute(
                "SELECT hospital_id FROM Hospitals WHERE hospital_name = ? LIMIT 1",
                (hospital["hospital_name"],),
            ).fetchone()
            if existing is None:
                hospital_id = _insert_id(
                    connection,
                    "INSERT INTO Hospitals "
                    "(hospital_name, city, address, phone) VALUES (?, ?, ?, ?)",
                    (
                        hospital["hospital_name"],
                        hospital["city"],
                        hospital["address"],
                        hospital["phone"],
                    ),
                    "hospital_id",
                )
            else:
                hospital_id = existing["hospital_id"]
            hospital_ids[hospital["hospital_id"]] = hospital_id

        blood_type_ids = {}
        for blood_type in source.execute(
            "SELECT type_id, type_name FROM Blood_Types"
        ):
            existing = connection.execute(
                "SELECT type_id FROM Blood_Types WHERE type_name = ? LIMIT 1",
                (blood_type["type_name"],),
            ).fetchone()
            if existing is None:
                type_id = _insert_id(
                    connection,
                    "INSERT INTO Blood_Types (type_name) VALUES (?)",
                    (blood_type["type_name"],),
                    "type_id",
                )
            else:
                type_id = existing["type_id"]
            blood_type_ids[blood_type["type_id"]] = type_id

        system_admin = connection.execute(
            "SELECT user_id FROM Users WHERE role = 'System_Admin' "
            "ORDER BY user_id LIMIT 1"
        ).fetchone()
        if system_admin is None:
            raise RuntimeError(
                "Cannot import the production dataset without a system admin account."
            )

        user_ids = {}
        for user in source.execute(
            """
            SELECT user_id, bank_id, hospital_id, username, role,
                   account_status, created_at
            FROM Users
            """
        ):
            if user["role"] == "System_Admin":
                user_ids[user["user_id"]] = system_admin["user_id"]
                continue

            existing = connection.execute(
                "SELECT user_id FROM Users WHERE username = ? LIMIT 1",
                (user["username"],),
            ).fetchone()
            if existing is None:
                bank_id = bank_ids.get(user["bank_id"])
                hospital_id = hospital_ids.get(user["hospital_id"])
                if user["role"] == "Bank_Staff" and bank_id is None:
                    raise RuntimeError(
                        "A seeded bank account references a missing bank."
                    )
                if user["role"] == "Hospital_Staff" and hospital_id is None:
                    raise RuntimeError(
                        "A seeded hospital account references a missing hospital."
                    )
                user_id = _insert_id(
                    connection,
                    """
                    INSERT INTO Users
                        (bank_id, hospital_id, username, password_hash,
                         role, account_status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        bank_id,
                        hospital_id,
                        user["username"],
                        generate_password_hash(config.STAFF_PASSWORD),
                        user["role"],
                        user["account_status"],
                        user["created_at"],
                    ),
                    "user_id",
                )
            else:
                user_id = existing["user_id"]
            user_ids[user["user_id"]] = user_id

        for donor in source.execute(
            "SELECT donor_name, phone FROM Donors"
        ):
            if donor["phone"] is None:
                existing = connection.execute(
                    "SELECT donor_id FROM Donors "
                    "WHERE donor_name = ? AND phone IS NULL LIMIT 1",
                    (donor["donor_name"],),
                ).fetchone()
            else:
                existing = connection.execute(
                    "SELECT donor_id FROM Donors "
                    "WHERE donor_name = ? AND phone = ? LIMIT 1",
                    (donor["donor_name"], donor["phone"]),
                ).fetchone()
            if existing is None:
                connection.execute(
                    "INSERT INTO Donors (donor_name, phone) VALUES (?, ?)",
                    (donor["donor_name"], donor["phone"]),
                )

        for stock in source.execute(
            "SELECT bank_id, type_id, quantity FROM Bank_Stock"
        ):
            connection.execute(
                """
                INSERT INTO Bank_Stock (bank_id, type_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT (bank_id, type_id) DO NOTHING
                """,
                (
                    bank_ids[stock["bank_id"]],
                    blood_type_ids[stock["type_id"]],
                    stock["quantity"],
                ),
            )

        for stock in source.execute(
            "SELECT hospital_id, type_id, quantity FROM Hospital_Stock"
        ):
            connection.execute(
                """
                INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
                VALUES (?, ?, ?)
                ON CONFLICT (hospital_id, type_id) DO NOTHING
                """,
                (
                    hospital_ids[stock["hospital_id"]],
                    blood_type_ids[stock["type_id"]],
                    stock["quantity"],
                ),
            )

        for transfer in source.execute(
            """
            SELECT request_id, from_bank, to_bank, to_hospital, type_id,
                   created_by, quantity, status, created_at
            FROM Transfers
            """
        ):
            connection.execute(
                """
                INSERT INTO Transfers
                    (request_id, from_bank, to_bank, to_hospital, type_id,
                     created_by, quantity, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transfer["request_id"],
                    bank_ids[transfer["from_bank"]],
                    bank_ids.get(transfer["to_bank"]),
                    hospital_ids.get(transfer["to_hospital"]),
                    blood_type_ids[transfer["type_id"]],
                    user_ids[transfer["created_by"]],
                    transfer["quantity"],
                    transfer["status"],
                    transfer["created_at"],
                ),
            )

        connection.execute(
            "INSERT INTO App_Migrations (migration_key) VALUES (?)",
            (migration_key,),
        )
    finally:
        source.close()


def init_db():
    connection = get_db()
    try:
        schema_path = DATABASE_DIR / (
            "schema_postgres.sql" if config.IS_POSTGRES else "schema.sql"
        )
        full_sql_path = DATABASE_DIR / "blood_bank_full.sql"

        if config.IS_POSTGRES:
            connection.execute("SELECT pg_advisory_xact_lock(1539026741)")
            has_users_table = connection.execute(
                "SELECT to_regclass('users') AS table_name"
            ).fetchone()["table_name"]
        else:
            has_users_table = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Users'"
            ).fetchone()
        is_new_database = has_users_table is None

        if is_new_database:
            if not config.IS_PRODUCTION and not config.IS_POSTGRES and full_sql_path.exists():
                _execute_script(
                    connection,
                    full_sql_path.read_text(encoding="utf-8"),
                )
            else:
                _execute_script(
                    connection,
                    schema_path.read_text(encoding="utf-8"),
                )
                seed_path = DATABASE_DIR / (
                    "seed_postgres.sql" if config.IS_POSTGRES else "seed.sql"
                )
                _execute_script(
                    connection,
                    seed_path.read_text(encoding="utf-8"),
                )

        if not config.IS_PRODUCTION:
            admin = connection.execute(
                "SELECT user_id, role FROM Users WHERE username = ?",
                (config.ADMIN_USERNAME,),
            ).fetchone()
            if admin is not None and admin["role"] != "System_Admin":
                raise RuntimeError(
                    "ADMIN_USERNAME is already assigned to a non-admin account."
                )
            if admin is None:
                admin = connection.execute(
                    "SELECT user_id, role FROM Users WHERE role = 'System_Admin' "
                    "ORDER BY user_id LIMIT 1"
                ).fetchone()
                if admin is not None:
                    connection.execute(
                        "UPDATE Users SET username = ? WHERE user_id = ?",
                        (config.ADMIN_USERNAME, admin["user_id"]),
                    )
                else:
                    admin_id = _insert_id(
                        connection,
                        """
                        INSERT INTO Users
                            (bank_id, hospital_id, username, password_hash, role, account_status)
                        VALUES (NULL, NULL, ?, ?, 'System_Admin', 'Approved')
                        """,
                        (config.ADMIN_USERNAME, generate_password_hash(config.ADMIN_PASSWORD)),
                        "user_id",
                    )
                    admin = {"user_id": admin_id}

            connection.execute(
                "UPDATE Users SET password_hash = ? WHERE user_id = ?",
                (generate_password_hash(config.ADMIN_PASSWORD), admin["user_id"]),
            )
        if config.IS_POSTGRES and config.IS_PRODUCTION:
            admin = connection.execute(
                "SELECT user_id, role FROM Users WHERE username = ?",
                (config.ADMIN_USERNAME,),
            ).fetchone()
            if admin is not None and admin["role"] != "System_Admin":
                raise RuntimeError(
                    "ADMIN_USERNAME is already assigned to a non-admin account."
                )
            if admin is None:
                admin = connection.execute(
                    "SELECT user_id, role FROM Users WHERE role = 'System_Admin' "
                    "ORDER BY user_id LIMIT 1"
                ).fetchone()
                if admin is not None:
                    connection.execute(
                        "UPDATE Users SET username = ? WHERE user_id = ?",
                        (config.ADMIN_USERNAME, admin["user_id"]),
                    )
                else:
                    admin_id = _insert_id(
                        connection,
                        """
                        INSERT INTO Users
                            (bank_id, hospital_id, username, password_hash,
                             role, account_status)
                        VALUES (NULL, NULL, ?, ?, 'System_Admin', 'Approved')
                        """,
                        (
                            config.ADMIN_USERNAME,
                            generate_password_hash(config.ADMIN_PASSWORD),
                        ),
                        "user_id",
                    )
                    admin = {"user_id": admin_id}

            connection.execute(
                "UPDATE Users SET password_hash = ? WHERE user_id = ?",
                (generate_password_hash(config.ADMIN_PASSWORD), admin["user_id"]),
            )
            if any(config.PRODUCTION_ADMIN_PASSWORDS.values()):
                _sync_production_admin_accounts(
                    connection,
                    config.PRODUCTION_ADMIN_PASSWORDS,
                )
        connection.execute(
            "UPDATE Users SET password_hash = ? "
            "WHERE role IN ('Bank_Staff', 'Hospital_Staff') AND username NOT LIKE ?",
            (generate_password_hash(config.STAFF_PASSWORD), "%@%"),
        )

        if not config.IS_PRODUCTION and not config.IS_POSTGRES:
            first_bank = connection.execute(
                "SELECT bank_id FROM Banks ORDER BY bank_id LIMIT 1"
            ).fetchone()
            first_hospital = connection.execute(
                "SELECT hospital_id FROM Hospitals ORDER BY hospital_id LIMIT 1"
            ).fetchone()
            bank_id = first_bank["bank_id"] if first_bank is not None else None
            hospital_id = (
                first_hospital["hospital_id"] if first_hospital is not None else None
            )
            for username, (password, role) in config.DEMO_ACCOUNTS.items():
                user = connection.execute(
                    "SELECT user_id FROM Users WHERE username = ?",
                    (username,),
                ).fetchone()
                role_bank_id = bank_id if role == "Bank_Staff" else None
                role_hospital_id = hospital_id if role == "Hospital_Staff" else None
                if user is None:
                    connection.execute(
                        """
                        INSERT INTO Users
                            (bank_id, hospital_id, username, password_hash, role, account_status)
                        VALUES (?, ?, ?, ?, ?, 'Approved')
                        """,
                        (
                            role_bank_id,
                            role_hospital_id,
                            username,
                            generate_password_hash(password),
                            role,
                        ),
                    )
                else:
                    connection.execute(
                        """
                        UPDATE Users
                        SET password_hash = ?, role = ?, bank_id = ?, hospital_id = ?,
                            account_status = 'Approved'
                        WHERE user_id = ?
                        """,
                        (
                            generate_password_hash(password),
                            role,
                            role_bank_id,
                            role_hospital_id,
                            user["user_id"],
                        ),
                    )

        _migrate_database(connection)
        _remove_registered_personal_organizations(connection)
        if config.IS_POSTGRES and not config.IS_PRODUCTION:
            _import_full_dataset(connection)
        if config.IS_PRODUCTION:
            _import_stock_csv(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
