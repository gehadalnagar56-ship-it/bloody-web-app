"""Read-only reference endpoints. Owner: the data part.

    GET /api/organizations        every hospital and donation centre (public)
    GET /api/map/organizations    the organizations that have a pin (signed in)

The map endpoint asks for a signed-in session but not for a particular role,
because both the hospital desk and the donation-centre desk show the same map.
The check is written here rather than imported from ``login.auth``: this folder
is the bottom of the stack and imports no other part.
"""
from flask import Blueprint, jsonify, session

from data.db import get_db
from data.queries import list_organizations, map_organizations

bp = Blueprint(
    "data",
    __name__,
    static_folder="static",
    static_url_path="/static/data",
)


@bp.get("/api/organizations")
def organizations():
    connection = get_db()
    try:
        return jsonify(list_organizations(connection))
    finally:
        connection.close()


@bp.get("/api/map/organizations")
def organizations_on_map():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required."}), 401
    connection = get_db()
    try:
        return jsonify(map_organizations(connection))
    finally:
        connection.close()
