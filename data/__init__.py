"""The data part: the database.

Owner: whoever takes this folder. It owns

    data/database/*.sql   the schema, the seed rows and the bundled network dataset
    data/db.py            the one way to open a connection (SQLite locally, PostgreSQL deployed)
    data/init_db.py       startup: create tables, seed, migrate, import the dataset
    data/queries.py       reference reads that more than one part needs
    data/routes.py        the read-only reference endpoints (/api/organizations)

The other four parts write their own SQL against this schema. Change a table
here and tell the team, because their queries read these columns.
"""
from data.routes import bp

__all__ = ["bp"]
