"""The audit log. Owner: the data part.

One row per change: who did it, what they did, which row they did it to, and
when. The four parts call ``record`` next to the write they just made, inside
the same transaction, so a change and its log line are saved together or not
at all:

    from data.audit import record

    connection.execute("UPDATE Bank_Stock ...")
    record(connection, "stock.set", "Bank_Stock", bank_id,
           {"blood_type": "A+", "quantity": 4, "previous": 9})
    connection.commit()

``record`` reads the signed-in person from the session, so a caller never
passes "who": the answer is always the account that made the request.

The table stores the username and role as well as the user_id, and has no
foreign key on purpose: deleting an account must not delete the history of
what that account did. The startup cleanup in ``init_db`` deletes users, and an
audit log that shrinks when somebody is removed is not an audit log.
"""
import json

from flask import has_request_context, session

ACTIONS_HELP = "Free-form, dotted: 'request.approve', 'stock.set', 'donor.add'."

DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def record(connection, action, entity, entity_id=None, details=None, actor=None):
    """Write one audit row. Call it before ``connection.commit()``.

    ``actor`` is only for tests and for code that runs outside a request. In a
    request the signed-in account is used and there is nothing to pass.
    """
    if actor is None:
        actor = _session_actor()
    connection.execute(
        """
        INSERT INTO Audit_Log
            (user_id, username, role, action, entity, entity_id, details)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            actor.get("user_id"),
            actor.get("username"),
            actor.get("role"),
            action,
            entity,
            None if entity_id is None else str(entity_id),
            _encode_details(details),
        ),
    )


def recent_entries(connection, limit=DEFAULT_LIMIT, entity=None):
    """The newest audit rows first, newest ``limit`` capped at MAX_LIMIT."""
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = DEFAULT_LIMIT
    limit = max(1, min(limit, MAX_LIMIT))

    query = """
        SELECT log_id, user_id, username, role, action, entity, entity_id,
               details, created_at
        FROM Audit_Log
    """
    parameters = ()
    if entity:
        query += " WHERE entity = ?"
        parameters = (str(entity),)
    query += " ORDER BY log_id DESC LIMIT ?"
    parameters = parameters + (limit,)

    rows = connection.execute(query, parameters).fetchall()
    entries = []
    for row in rows:
        entry = dict(row)
        entry["details"] = _decode_details(entry["details"])
        entries.append(entry)
    return entries


def _session_actor():
    if not has_request_context() or "user_id" not in session:
        return {"user_id": None, "username": None, "role": None}
    return {
        "user_id": session.get("user_id"),
        "username": session.get("username"),
        "role": session.get("role"),
    }


def _encode_details(details):
    if details is None:
        return None
    if isinstance(details, str):
        return details
    return json.dumps(details, ensure_ascii=False, sort_keys=True, default=str)


def _decode_details(details):
    if details is None:
        return None
    try:
        return json.loads(details)
    except (TypeError, ValueError):
        return details
