"""The hospital part: the desk a hospital uses.

Endpoints owned here:

    GET  /hospital                                    the page
    GET  /api/hospital/requests                       this hospital's requests
    POST /api/hospital/requests                       create a request
    POST /api/hospital/requests/<request_id>/cancel    cancel an own pending request
    GET  /api/hospital/suppliers                      which centres can serve a blood type
    GET  /api/hospital/stock                          this hospital's stock
    GET  /api/hospital/profile                        this hospital's details
    PUT  /api/hospital/profile                        edit this hospital's details

A request with urgency ``urgent`` or ``critical`` also emails the centres that
hold a compatible blood type, once the request is safely saved. A mail failure
never reaches the person creating the request.
"""
from pathlib import Path

import config
from flask import Blueprint, current_app, jsonify, request, send_from_directory, session

from data import audit, compatibility
from data.db import _insert_id, get_db
from data.queries import banks_that_can_serve
from login import mail
from login.auth import HOSPITAL_ROLE, api_role, is_valid_phone, page_role

PAGES_DIR = Path(__file__).resolve().parent / "pages"

bp = Blueprint("hospital", __name__, static_folder="static", static_url_path="/static/hospital")

STAFF_ONLY = api_role(HOSPITAL_ROLE, message="Hospital staff access required.")


@bp.get("/hospital")
@page_role(HOSPITAL_ROLE)
def hospital_page():
    return send_from_directory(PAGES_DIR, "hospital.html")


def _hospital_id_for(connection, user_id):
    row = connection.execute(
        "SELECT hospital_id FROM Users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return None if row is None else row["hospital_id"]


@bp.get("/api/hospital/requests")
@STAFF_ONLY
def list_requests():
    connection = get_db()
    try:
        hospital_id = _hospital_id_for(connection, session["user_id"])
        rows = connection.execute(
            """
            SELECT r.request_id, h.hospital_name, bt.type_name, r.quantity,
                   r.urgency, r.contact_phone, r.notes,
                   r.request_date, r.status, r.accepted_by
            FROM Requests r
            JOIN Hospitals h ON h.hospital_id = r.hospital_id
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            WHERE r.hospital_id = ?
            ORDER BY r.request_date DESC
            """,
            (hospital_id,),
        ).fetchall()
    finally:
        connection.close()
    return jsonify({"requests": [dict(row) for row in rows]})


@bp.post("/api/hospital/requests")
@STAFF_ONLY
def create_request():
    data = request.get_json(silent=True) or request.form
    blood_type = str(data.get("bloodType") or data.get("type_name") or "").strip()
    quantity_value = data.get("quantity") or data.get("units")
    try:
        if isinstance(quantity_value, bool):
            raise ValueError
        quantity = int(quantity_value)
        if str(quantity_value).strip() != str(quantity):
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Quantity must be a whole number."}), 400
    if quantity < 1 or quantity > 999:
        return jsonify({"ok": False, "message": "Quantity must be between 1 and 999."}), 400
    urgency = str(data.get("urgency") or "routine").strip().lower()
    contact_phone = str(data.get("contactPhone") or "").strip()
    notes = str(data.get("notes") or "").strip()
    if urgency not in ("routine", "urgent", "critical"):
        return jsonify({"ok": False, "message": "Select a valid request priority."}), 400
    if contact_phone and (
        not is_valid_phone(contact_phone) or len(contact_phone) > 40
    ):
        return jsonify({"ok": False, "message": "Enter a valid contact phone number."}), 400
    if len(notes) > 1000:
        return jsonify({"ok": False, "message": "Notes cannot exceed 1000 characters."}), 400

    connection = get_db()
    try:
        hospital_id = _hospital_id_for(connection, session["user_id"])
        blood = connection.execute(
            "SELECT type_id FROM Blood_Types WHERE type_name = ?",
            (blood_type,),
        ).fetchone()
        if hospital_id is None or blood is None:
            return jsonify({"ok": False, "message": "Invalid hospital or blood type."}), 400

        hospital = connection.execute(
            "SELECT hospital_name, city FROM Hospitals WHERE hospital_id = ?",
            (hospital_id,),
        ).fetchone()
        hospital_name = hospital["hospital_name"]
        hospital_city = hospital["city"]

        request_id = _insert_id(
            connection,
            """
            INSERT INTO Requests
                (hospital_id, type_id, created_by, accepted_by, quantity,
                 urgency, contact_phone, notes, status)
            VALUES (?, ?, ?, NULL, ?, ?, ?, ?, 'Pending')
            """,
            (
                hospital_id,
                blood["type_id"],
                session["user_id"],
                quantity,
                urgency,
                contact_phone or None,
                notes or None,
            ),
            "request_id",
        )
        connection.commit()
    finally:
        connection.close()

    if urgency in ("urgent", "critical"):
        _notify_banks_of_urgent_request(
            blood_type,
            quantity,
            hospital_name,
            hospital_city,
        )
    return jsonify({"ok": True, "request_id": request_id}), 201


def _notify_banks_of_urgent_request(blood_type, quantity, hospital_name, city):
    """Email the centres that hold a compatible blood type.

    Called after the request is committed, so nothing here can undo it. It
    never raises: an urgent request that is already saved must not fail because
    the mail server is down, slow or not configured at all. With no SMTP_*
    settings the feature is simply off, which is the default.
    """
    try:
        if not mail.is_configured():
            return 0
        connection = get_db()
        try:
            banks = banks_that_can_serve(connection, blood_type)
            bank_ids = [bank["bank_id"] for bank in banks]
            recipients = []
            if bank_ids:
                placeholders = ", ".join("?" for _ in bank_ids)
                rows = connection.execute(
                    """
                    SELECT username FROM Users
                    WHERE role = 'Bank_Staff' AND account_status = 'Approved'
                      AND bank_id IN ({})
                    ORDER BY username
                    """.format(placeholders),
                    tuple(bank_ids),
                ).fetchall()
                recipients = [
                    row["username"]
                    for row in rows
                    if config.EMAIL_PATTERN.fullmatch(row["username"] or "")
                ]
        finally:
            connection.close()
        return mail.send_urgent_request_alert(
            recipients,
            blood_type,
            quantity,
            hospital_name,
            city,
        )
    except Exception:
        current_app.logger.exception(
            "Could not email the banks about an urgent %s request.", blood_type
        )
        return 0


@bp.get("/api/hospital/suppliers")
@STAFF_ONLY
def list_suppliers():
    """The centres holding blood a recipient of this type can receive."""
    blood_type = compatibility.normalize(request.args.get("bloodType"))
    if not blood_type:
        return jsonify({"ok": False, "message": "Select a blood type."}), 400

    connection = get_db()
    try:
        banks = banks_that_can_serve(connection, blood_type)
    finally:
        connection.close()
    return jsonify({
        "ok": True,
        "blood_type": blood_type,
        "compatible_types": list(compatibility.donor_types_for(blood_type)),
        "banks": banks,
    })


@bp.post("/api/hospital/requests/<int:request_id>/cancel")
@STAFF_ONLY
def cancel_hospital_request(request_id):
    connection = get_db()
    try:
        cursor = connection.execute(
            """
            UPDATE Requests
            SET status = 'Cancelled', accepted_by = NULL
            WHERE request_id = ? AND created_by = ? AND status = 'Pending'
            """,
            (request_id, session["user_id"]),
        )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({
            "ok": False,
            "message": "Request is not pending or does not belong to this hospital.",
        }), 409
    return jsonify({"ok": True, "status": "Cancelled"})


@bp.get("/api/hospital/stock")
@STAFF_ONLY
def hospital_stock():
    connection = get_db()
    try:
        hospital_id = _hospital_id_for(connection, session["user_id"])
        if hospital_id is None:
            return jsonify({"ok": False, "message": "Hospital profile not found."}), 400
        rows = connection.execute(
            """
            SELECT bt.type_name, COALESCE(hs.quantity, 0) AS quantity
            FROM Blood_Types bt
            LEFT JOIN Hospital_Stock hs
              ON hs.type_id = bt.type_id AND hs.hospital_id = ?
            ORDER BY bt.type_id
            """,
            (hospital_id,),
        ).fetchall()
    finally:
        connection.close()
    return jsonify({"stock": [dict(row) for row in rows]})


@bp.get("/api/hospital/profile")
@STAFF_ONLY
def get_profile():
    connection = get_db()
    try:
        hospital_id = _hospital_id_for(connection, session["user_id"])
        profile = None
        if hospital_id is not None:
            profile = connection.execute(
                """
                SELECT hospital_id AS id, hospital_name AS name, city, address, phone
                FROM Hospitals WHERE hospital_id = ?
                """,
                (hospital_id,),
            ).fetchone()
    finally:
        connection.close()
    if profile is None:
        return jsonify({"ok": False, "message": "Organization profile not found."}), 404
    return jsonify({"ok": True, "profile": dict(profile), "role": HOSPITAL_ROLE})


@bp.put("/api/hospital/profile")
@STAFF_ONLY
def update_profile():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name") or "").strip()
    city = str(data.get("city") or "").strip()
    address = str(data.get("address") or "").strip()
    phone = str(data.get("phone") or "").strip()
    if not name or not city:
        return jsonify({"ok": False, "message": "Name and city are required."}), 400
    if phone and (not is_valid_phone(phone) or len(phone) > 40):
        return jsonify({"ok": False, "message": "Enter a valid phone number."}), 400

    connection = get_db()
    try:
        hospital_id = _hospital_id_for(connection, session["user_id"])
        if hospital_id is None:
            return jsonify({"ok": False, "message": "Organization profile not found."}), 404
        connection.execute(
            """
            UPDATE Hospitals SET hospital_name = ?, city = ?, address = ?, phone = ?
            WHERE hospital_id = ?
            """,
            (name, city, address or None, phone or None, hospital_id),
        )
        audit.record(
            connection,
            "profile.update",
            "Hospitals",
            hospital_id,
            {"name": name, "city": city, "address": address, "phone": phone},
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True})
