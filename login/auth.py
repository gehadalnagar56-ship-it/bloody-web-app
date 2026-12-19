"""Account helpers shared by every part.

Owner: the login part. The other four parts import their guards from here, so
the rule for "who may call this" lives in one file:

    from login.auth import api_login_required, api_role, page_role

Roles used by the project:

    System_Admin    the admin part
    Hospital_Staff  the hospital part
    Bank_Staff      the donation centre part
"""
from functools import wraps

from flask import jsonify, redirect, session
from werkzeug.security import check_password_hash, generate_password_hash

from data.db import get_db

LOGIN_PAGE = "/"
ADMIN_ROLE = "System_Admin"
HOSPITAL_ROLE = "Hospital_Staff"
BANK_ROLE = "Bank_Staff"


def api_login_required(view):
    """401 for an API call made by somebody who is not signed in."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"ok": False, "message": "Login required."}), 401
        return view(*args, **kwargs)

    return wrapper


def api_role(*roles, message="Access required."):
    """403 for an API call made by the wrong role.

    A visitor who is not signed in also gets 403 here, because the API answers
    "not for you" instead of "sign in first" for role-protected endpoints.
    """

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if session.get("role") not in roles:
                return jsonify({"ok": False, "message": message}), 403
            return view(*args, **kwargs)

        return wrapper

    return decorator


def page_role(*roles):
    """Send the visitor back to the landing page when the role is wrong."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if session.get("role") not in roles:
                return redirect(LOGIN_PAGE)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def session_user(connection=None):
    """The signed-in user row, or None. Close the connection if you pass one."""
    if "user_id" not in session:
        return None
    own_connection = connection is None
    if own_connection:
        connection = get_db()
    try:
        return connection.execute(
            "SELECT * FROM Users WHERE user_id = ?",
            (session["user_id"],),
        ).fetchone()
    finally:
        if own_connection:
            connection.close()


def hash_password(password):
    return generate_password_hash(password)


def verify_password(password_hash, password):
    return check_password_hash(password_hash, password)


def is_valid_phone(value):
    allowed_punctuation = set("+-.() ")
    digits = [character for character in value if character.isdigit()]
    return (
        7 <= len(digits) <= 15
        and all(character.isdigit() or character in allowed_punctuation for character in value)
    )
