# data/

**You own:** the database. The schema, the seed rows, the bundled network
dataset, the connection layer, the startup migrations, and the public
organizations endpoint.

Every other part reads and writes the tables you define here, so a change to a
table is a change for the whole team.

## Your files

| File | What it is |
| --- | --- |
| `database/schema.sql` | the SQLite schema (local development) |
| `database/schema_postgres.sql` | the PostgreSQL schema (deployment) |
| `database/seed.sql`, `database/seed_postgres.sql` | blood types and the first admin |
| `database/blood_bank_full.sql` | the bundled network dataset (hospitals, donation centres, stock, a few transfers) |
| `db.py` | `get_db()`, `PostgresConnection`, `_insert_id`, `_execute_script`, `DATABASE_ERRORS` |
| `init_db.py` | startup: create tables, seed, migrate, import the dataset, bootstrap the admin accounts |
| `queries.py` | reference reads that more than one part needs |
| `compatibility.py` | the blood-type compatibility table, in one place |
| `donors.py` | the 90-day donor eligibility rule |
| `dates.py` | reading the timestamps SQLite and PostgreSQL store as text |
| `audit.py` | `record()` writes one audit row, `recent_entries()` reads them |
| `routes.py` | `GET /api/organizations` (public directory of hospitals and centres) |
| `tests/test_data.py` | your tests |
| `tests/test_rules.py` | compatibility, eligibility and date parsing |
| `tests/test_migrations.py` | an older database is upgraded in place |

## The tables

| Table | Holds |
| --- | --- |
| `Users` | accounts: username, password hash, role, `account_status` (`Pending` / `Approved` / `Rejected`), and which hospital or bank it belongs to |
| `Hospitals` | hospitals: name, city, address, phone |
| `Banks` | donation centres: name, city, address, phone |
| `Blood_Types` | the eight blood types |
| `Hospital_Stock`, `Bank_Stock` | units per blood type per organization |
| `Requests` | a hospital's request: type, quantity, urgency, contact phone, notes, status |
| `Transfers` | the movement created when a centre approves a request |
| `Donors` | donor name, phone, blood type and last donation date |
| `Audit_Log` | who changed which row, what they changed it to, and when |
| `Password_Reset_Codes` | hashed reset codes with expiry and attempt count |
| `App_Migrations` | which one-time migrations have already run |

## How startup works

`app.py` calls `data.init_db.init_db()` once when the application starts. It

1. creates the tables if the database is empty, and seeds blood types;
2. in development on SQLite, loads `blood_bank_full.sql` instead, so you have
   data to look at;
3. makes sure the bootstrap admin account exists (`ADMIN_USERNAME` /
   `ADMIN_PASSWORD`) and refreshes the demo accounts;
4. applies the small additive migrations (new columns, indexes, the
   `Password_Reset_Codes` and `Audit_Log` tables, the donor blood type and last
   donation date), each one recorded in `App_Migrations`;
5. on PostgreSQL, imports the bundled dataset once, guarded by
   `App_Migrations`.

## Rules for changing the schema

1. Change both `schema.sql` and `schema_postgres.sql`. Local development runs on
   SQLite, the deployment runs on PostgreSQL, and they have to match.
2. Prefer an additive migration inside `_migrate_database()` over editing a
   table someone else already has: existing databases only get the additive
   path at startup.
3. Tell the team in the group chat what changed and which part's query it
   affects. `Requests.urgency`, `Requests.contact_phone` and `Requests.notes`
   are read by both the hospital and the donation centre pages.
4. If a new table or column belongs to one part only, that part still writes
   its own SQL. You own the table, they own the query.

## The rules that live here

Two answers have to be the same everywhere, so they live in this folder:

- `compatibility.donor_types_for("A+")` gives `("O-", "O+", "A-", "A+")`.
  Every part that asks "who can serve this request?" reads it from here.
- `donors.eligibility(last_donation_date)` gives `eligible`, `days_remaining`
  and `next_eligible_date` for the 90-day rule.

Change one of those rules here and the whole project follows.

## What you may import

`config` for settings. Nothing from the other four parts, and they must never
be imported here: `data` is the bottom of the stack.

## Run your tests

```bash
python -m unittest data.tests.test_data -v
```
