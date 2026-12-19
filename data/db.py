"""Database connection layer.

Owner: the data part. Every other part reaches the database through this
module, so there is exactly one place that knows whether the project is
running on SQLite (local) or PostgreSQL (deployed).
"""
import sqlite3

import config

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # psycopg is only needed when DATABASE_URL is set
    psycopg = None
    dict_row = None


class PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    def execute(self, query, parameters=None):
        query = query.replace("?", "%s")
        if parameters is None:
            return self._connection.execute(query)
        return self._connection.execute(query, parameters)

    def executemany(self, query, parameters):
        cursor = self._connection.cursor()
        cursor.executemany(query.replace("?", "%s"), parameters)
        return cursor

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()


if psycopg is not None:
    DATABASE_ERRORS = (sqlite3.Error, psycopg.Error)
    DATABASE_INTEGRITY_ERRORS = (sqlite3.IntegrityError, psycopg.IntegrityError)
else:
    DATABASE_ERRORS = (sqlite3.Error,)
    DATABASE_INTEGRITY_ERRORS = (sqlite3.IntegrityError,)


def get_db():
    """Open one database connection. Callers close it when they are done."""
    if config.IS_POSTGRES:
        if psycopg is None:
            raise RuntimeError(
                "DATABASE_URL is set but psycopg is not installed. "
                "Run: pip install -r requirements.txt"
            )
        connection = psycopg.connect(
            config.DATABASE_URL,
            row_factory=dict_row,
            connect_timeout=10,
        )
        return PostgresConnection(connection)

    config.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(config.DATABASE_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _execute_script(connection, script):
    if config.IS_POSTGRES:
        for statement in script.split(";"):
            if statement.strip():
                connection.execute(statement)
    else:
        connection.executescript(script)


def _insert_id(connection, query, parameters, id_column):
    if config.IS_POSTGRES:
        row = connection.execute(
            "{} RETURNING {}".format(query.rstrip().rstrip(";"), id_column),
            parameters,
        ).fetchone()
        return row[id_column]
    return connection.execute(query, parameters).lastrowid

