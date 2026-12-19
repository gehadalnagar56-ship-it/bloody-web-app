"""The donation centre part: the desk a donation centre (blood bank) uses.

Endpoints owned here:

    GET    /donation-center                              the page
    GET    /api/donation-center/requests                 pending requests + the ones this centre took
    POST   /api/donation-center/requests/<id>/<action>   approve or cancel a request

Every request row also says which blood types can serve it and how many of
those units this centre holds, so the desk can see at a glance whether it can
help before clicking Accept. Approving takes the units out of the bank's stock
and puts them in the hospital's stock in one transaction; cancelling an
approved request puts back exactly what approving took.
    GET    /api/donation-center/appointments             this centre's donor appointments
    POST   /api/donation-center/appointments             book an appointment for a donor
    POST   /api/donation-center/appointments/<id>/<action>   confirm or cancel one
    GET    /api/donation-center/forecast                 days of stock left per type
    GET    /api/donation-center/stock                    this centre's stock
    POST   /api/donation-center/stock                    set one blood type's quantity
    GET    /api/donation-center/requests/<id>/donors     donors who could donate for a request
    GET    /api/donation-center/donors                   donor list
    POST   /api/donation-center/donors                   add a donor
    DELETE /api/donation-center/donors/<donor_id>        remove a donor
    GET    /api/donation-center/profile                  this centre's details
    PUT    /api/donation-center/profile                  edit this centre's details
"""
from pathlib import Path

import config
from flask import Blueprint, jsonify, request, send_from_directory, session

from data import audit, compatibility
from datetime import timedelta

from data.dates import parse_date, parse_timestamp, today
from data.db import DATABASE_ERRORS, _insert_id, get_db
from data.donors import eligibility
from data.queries import list_donors_with_eligibility
from login.auth import (
    ADMIN_ROLE,
    BANK_ROLE,
    api_role,
    is_valid_phone,
    page_role,
)

PAGES_DIR = Path(__file__).resolve().parent / "pages"

bp = Blueprint(
    "donation_center",
    __name__,
    static_folder="static",
    static_url_path="/static/donation-center",
)

BANK_ONLY = api_role(BANK_ROLE, message="Bank staff access required.")
STAFF = api_role(BANK_ROLE, ADMIN_ROLE, message="Staff access required.")


@bp.get("/donation-center")
@page_role(BANK_ROLE)
def donation_center_page():
    return send_from_directory(PAGES_DIR, "donation-center.html")


def _bank_id_for(connection, user_id):
    row = connection.execute(
        "SELECT bank_id FROM Users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    return None if row is None else row["bank_id"]


@bp.get("/api/donation-center/requests")
@BANK_ONLY
def list_requests():
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        rows = connection.execute(
            """
            SELECT r.request_id, h.hospital_name, bt.type_name, r.quantity,
                   r.urgency, r.contact_phone, r.notes,
                   r.request_date, r.status, r.accepted_by
            FROM Requests r
            JOIN Hospitals h ON h.hospital_id = r.hospital_id
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            WHERE r.status = 'Pending' OR r.accepted_by = ?
            ORDER BY r.request_date DESC
            """,
            (bank_id,),
        ).fetchall()
        stock = _bank_stock_by_type(connection, bank_id)
    finally:
        connection.close()

    requests = []
    for row in rows:
        entry = dict(row)
        compatible_types = list(compatibility.donor_types_for(entry["type_name"]))
        units = 0
        for type_name in compatible_types:
            units = units + stock.get(type_name, 0)
        entry["compatible_types"] = compatible_types
        entry["compatible_units"] = units
        entry["can_serve"] = units >= entry["quantity"]
        requests.append(entry)
    return jsonify({"requests": requests})


@bp.post("/api/donation-center/requests/<int:request_id>/<action>")
@BANK_ONLY
def review_request(request_id, action):
    if action not in ("approve", "cancel"):
        return jsonify({"ok": False, "message": "Invalid action."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        if action == "cancel":
            return _cancel_request(connection, request_id, bank_id)
        return _approve_request(connection, request_id, bank_id)
    finally:
        connection.close()


def _bank_stock_by_type(connection, bank_id):
    """This centre's stock as {blood type name: units}."""
    rows = connection.execute(
        """
        SELECT bt.type_name, bs.quantity
        FROM Bank_Stock bs
        JOIN Blood_Types bt ON bt.type_id = bs.type_id
        WHERE bs.bank_id = ?
        """,
        (bank_id,),
    ).fetchall()
    return {row["type_name"]: row["quantity"] for row in rows}


def _compatible_stock(stock, requested_type):
    """The part of this centre's stock a recipient of ``requested_type`` can receive."""
    available = {}
    for type_name in compatibility.donor_types_for(requested_type):
        quantity = stock.get(type_name, 0)
        if quantity:
            available[type_name] = quantity
    return available


def _pick_source_type(available, requested_type, quantity):
    """Which stock to take the units from: the exact type if it can cover the
    request, otherwise a compatible type that can. None when nothing can."""
    if available.get(requested_type, 0) >= quantity:
        return requested_type
    candidates = [
        (units, type_name)
        for type_name, units in available.items()
        if units >= quantity
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda candidate: (-candidate[0], candidate[1]))
    return candidates[0][1]


def _blood_type_id(connection, type_name):
    row = connection.execute(
        "SELECT type_id FROM Blood_Types WHERE type_name = ?",
        (type_name,),
    ).fetchone()
    return None if row is None else row["type_id"]


def _lock_clause():
    """PostgreSQL needs the row locked; SQLite serialises the whole write."""
    return " FOR UPDATE" if config.IS_POSTGRES else ""


def _approve_request(connection, request_id, bank_id):
    """Take the units out of stock, credit the hospital and record the transfer.

    One transaction: claim the request, move the stock, write the transfer row
    and the audit line, then commit. Any failure rolls the whole thing back, so
    a request can never be approved twice or leave stock half-moved.
    """
    pending_request = connection.execute(
        """
        SELECT request_id, hospital_id, type_id, quantity, status
        FROM Requests
        WHERE request_id = ? AND status = 'Pending'
        """
        + _lock_clause(),
        (request_id,),
    ).fetchone()
    if pending_request is None:
        return jsonify({"ok": False, "message": "Request is not pending."}), 409

    requested_type = connection.execute(
        "SELECT type_name FROM Blood_Types WHERE type_id = ?",
        (pending_request["type_id"],),
    ).fetchone()["type_name"]
    available = _compatible_stock(
        _bank_stock_by_type(connection, bank_id),
        requested_type,
    )
    source_type = _pick_source_type(
        available,
        requested_type,
        pending_request["quantity"],
    )
    if source_type is None:
        return jsonify({
            "ok": False,
            "message": "Not enough blood in this bank's stock.",
            "available": sum(available.values()),
            "requested": pending_request["quantity"],
        }), 409

    quantity = pending_request["quantity"]
    try:
        cursor = connection.execute(
            """
            UPDATE Requests
            SET status = 'Approved', accepted_by = ?
            WHERE request_id = ? AND status = 'Pending'
            """,
            (bank_id, request_id),
        )
        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify({"ok": False, "message": "Request is not pending."}), 409

        stock_update = connection.execute(
            """
            UPDATE Bank_Stock
            SET quantity = quantity - ?
            WHERE bank_id = ? AND type_id = ? AND quantity >= ?
            """,
            (quantity, bank_id, _blood_type_id(connection, source_type), quantity),
        )
        if stock_update.rowcount == 0:
            connection.rollback()
            return jsonify({"ok": False, "message": "Could not complete the transfer."}), 409

        connection.execute(
            """
            INSERT INTO Hospital_Stock (hospital_id, type_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(hospital_id, type_id)
            DO UPDATE SET quantity = Hospital_Stock.quantity + excluded.quantity
            """,
            (
                pending_request["hospital_id"],
                _blood_type_id(connection, source_type),
                quantity,
            ),
        )
        connection.execute(
            """
            INSERT INTO Transfers
                (request_id, from_bank, to_bank, to_hospital, type_id,
                 created_by, quantity, status)
            VALUES (?, ?, NULL, ?, ?, ?, ?, 'Completed')
            """,
            (
                request_id,
                bank_id,
                pending_request["hospital_id"],
                _blood_type_id(connection, source_type),
                session["user_id"],
                quantity,
            ),
        )
        audit.record(
            connection,
            "request.approve",
            "Requests",
            request_id,
            {
                "quantity": quantity,
                "requested_type": requested_type,
                "supplied_from": source_type,
                "hospital_id": pending_request["hospital_id"],
            },
        )
        connection.commit()
    except DATABASE_ERRORS:
        connection.rollback()
        return jsonify({"ok": False, "message": "Could not complete the transfer."}), 409

    return jsonify({
        "ok": True,
        "status": "Approved",
        "transfer": "Completed",
        "supplied_from": source_type,
    })


def _cancel_request(connection, request_id, bank_id):
    """Cancel a pending request, or undo an approval and put the units back."""
    request_row = connection.execute(
        """
        SELECT request_id, hospital_id, status, accepted_by
        FROM Requests
        WHERE request_id = ?
        """
        + _lock_clause(),
        (request_id,),
    ).fetchone()
    if request_row is None or request_row["status"] not in ("Pending", "Approved"):
        return jsonify({"ok": False, "message": "Request is not pending."}), 409
    if (
        request_row["status"] == "Approved"
        and request_row["accepted_by"] != bank_id
    ):
        return jsonify({
            "ok": False,
            "message": "Only the centre that approved this request can cancel it.",
        }), 409

    if request_row["status"] == "Pending":
        cursor = connection.execute(
            "UPDATE Requests SET status = 'Cancelled', accepted_by = NULL "
            "WHERE request_id = ? AND status = 'Pending'",
            (request_id,),
        )
        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify({"ok": False, "message": "Request is not pending."}), 409
        audit.record(connection, "request.cancel", "Requests", request_id, None)
        connection.commit()
        return jsonify({"ok": True, "status": "Cancelled"})

    transfer = connection.execute(
        """
        SELECT transfer_id, type_id, quantity
        FROM Transfers
        WHERE request_id = ? AND status = 'Completed'
        """,
        (request_id,),
    ).fetchone()
    if transfer is None:
        return jsonify({
            "ok": False,
            "message": "This request has no completed transfer to undo.",
        }), 409

    try:
        hospital_update = connection.execute(
            """
            UPDATE Hospital_Stock
            SET quantity = quantity - ?
            WHERE hospital_id = ? AND type_id = ? AND quantity >= ?
            """,
            (
                transfer["quantity"],
                request_row["hospital_id"],
                transfer["type_id"],
                transfer["quantity"],
            ),
        )
        if hospital_update.rowcount == 0:
            connection.rollback()
            return jsonify({
                "ok": False,
                "message": "The hospital has already used these units, so the transfer cannot be undone.",
            }), 409

        connection.execute(
            """
            INSERT INTO Bank_Stock (bank_id, type_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(bank_id, type_id)
            DO UPDATE SET quantity = Bank_Stock.quantity + excluded.quantity
            """,
            (bank_id, transfer["type_id"], transfer["quantity"]),
        )
        connection.execute(
            "UPDATE Transfers SET status = 'Cancelled' WHERE transfer_id = ?",
            (transfer["transfer_id"],),
        )
        cursor = connection.execute(
            "UPDATE Requests SET status = 'Cancelled' "
            "WHERE request_id = ? AND status = 'Approved'",
            (request_id,),
        )
        if cursor.rowcount == 0:
            connection.rollback()
            return jsonify({"ok": False, "message": "Request is not approved."}), 409
        audit.record(
            connection,
            "request.cancel",
            "Requests",
            request_id,
            {"restored": transfer["quantity"], "transfer_id": transfer["transfer_id"]},
        )
        connection.commit()
    except DATABASE_ERRORS:
        connection.rollback()
        return jsonify({"ok": False, "message": "Could not cancel the transfer."}), 409

    return jsonify({
        "ok": True,
        "status": "Cancelled",
        "restored": transfer["quantity"],
    })


APPOINTMENT_STATUSES = ("Booked", "Confirmed", "Cancelled", "Completed")
FORECAST_WINDOW_DAYS = 30
LOW_STOCK_DAYS = 7


@bp.get("/api/donation-center/appointments")
@BANK_ONLY
def list_appointments():
    """The appointments this centre booked, soonest first."""
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        rows = connection.execute(
            """
            SELECT a.appointment_id, a.scheduled_at, a.status, a.notes,
                   d.donor_id, d.donor_name, d.phone, d.last_donation_date,
                   bt.type_name AS blood_type
            FROM Donor_Appointments a
            JOIN Donors d ON d.donor_id = a.donor_id
            LEFT JOIN Blood_Types bt ON bt.type_id = d.type_id
            WHERE a.bank_id = ?
            ORDER BY a.scheduled_at
            """,
            (bank_id,),
        ).fetchall()
    finally:
        connection.close()

    appointments = []
    for row in rows:
        appointment = dict(row)
        appointment.update(eligibility(row["last_donation_date"]))
        appointment.pop("eligible_after_days", None)
        appointments.append(appointment)
    return jsonify({"appointments": appointments})


@bp.post("/api/donation-center/appointments")
@BANK_ONLY
def book_appointment():
    """Book a slot for one of this centre's donors.

    Donors have no account of their own, so the desk books on their behalf:
    that is who has the donor list and the phone number.
    """
    data = request.get_json(silent=True) or request.form
    try:
        donor_id = int(data.get("donorId"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Choose a donor."}), 400
    scheduled = parse_timestamp(data.get("scheduledAt"))
    if scheduled is None:
        return jsonify({
            "ok": False,
            "message": "Enter the appointment date and time.",
        }), 400
    if scheduled.date() < today():
        return jsonify({
            "ok": False,
            "message": "The appointment cannot be in the past.",
        }), 400
    notes = str(data.get("notes") or "").strip()
    if len(notes) > 200:
        return jsonify({"ok": False, "message": "Notes cannot exceed 200 characters."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        donor = connection.execute(
            "SELECT donor_id FROM Donors WHERE donor_id = ?",
            (donor_id,),
        ).fetchone()
        if donor is None:
            return jsonify({"ok": False, "message": "Donor not found."}), 404

        appointment_id = _insert_id(
            connection,
            """
            INSERT INTO Donor_Appointments
                (donor_id, bank_id, scheduled_at, status, notes, created_by)
            VALUES (?, ?, ?, 'Booked', ?, ?)
            """,
            (
                donor_id,
                bank_id,
                scheduled.isoformat(sep=" "),
                notes or None,
                session["user_id"],
            ),
            "appointment_id",
        )
        audit.record(
            connection,
            "appointment.book",
            "Donor_Appointments",
            appointment_id,
            {"donor_id": donor_id, "scheduled_at": scheduled.isoformat(sep=" ")},
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True, "appointment_id": appointment_id}), 201


@bp.post("/api/donation-center/appointments/<int:appointment_id>/<action>")
@BANK_ONLY
def review_appointment(appointment_id, action):
    new_status = {"confirm": "Confirmed", "cancel": "Cancelled"}.get(action)
    if new_status is None:
        return jsonify({"ok": False, "message": "Invalid action."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        cursor = connection.execute(
            """
            UPDATE Donor_Appointments SET status = ?
            WHERE appointment_id = ? AND bank_id = ?
              AND status IN ('Booked', 'Confirmed')
            """,
            (new_status, appointment_id, bank_id),
        )
        if cursor.rowcount:
            audit.record(
                connection,
                "appointment." + action,
                "Donor_Appointments",
                appointment_id,
                {"status": new_status},
            )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({
            "ok": False,
            "message": "Appointment not found or already closed.",
        }), 409
    return jsonify({"ok": True, "status": new_status})


@bp.get("/api/donation-center/forecast")
@BANK_ONLY
def stock_forecast():
    """How long this centre's stock lasts, from the last 30 days of transfers.

    Read only. Average daily use per blood type is the units this centre sent
    out in the window divided by the window, and the days left is what is on the
    shelf divided by that. A type nobody has asked for has no forecast: it lasts
    until somebody does.
    """
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        stock = _bank_stock_by_type(connection, bank_id)
        transfers = connection.execute(
            """
            SELECT bt.type_name, t.quantity, t.created_at
            FROM Transfers t
            JOIN Blood_Types bt ON bt.type_id = t.type_id
            WHERE t.from_bank = ? AND t.status IN ('Approved', 'Completed')
            """,
            (bank_id,),
        ).fetchall()
    finally:
        connection.close()

    window_start = today() - timedelta(days=FORECAST_WINDOW_DAYS)
    used = {}
    for transfer in transfers:
        moved_at = parse_timestamp(transfer["created_at"])
        if moved_at is None or moved_at.date() < window_start:
            continue
        used[transfer["type_name"]] = used.get(transfer["type_name"], 0) + transfer["quantity"]

    forecast = []
    for type_name in sorted(stock):
        units_used = used.get(type_name, 0)
        daily_use = round(units_used / float(FORECAST_WINDOW_DAYS), 2)
        days_remaining = None
        if daily_use > 0:
            days_remaining = round(stock[type_name] / daily_use, 1)
        forecast.append({
            "type_name": type_name,
            "quantity": stock[type_name],
            "used_last_30_days": units_used,
            "average_daily_use": daily_use,
            "days_remaining": days_remaining,
            "low": days_remaining is not None and days_remaining < LOW_STOCK_DAYS,
        })
    return jsonify({
        "window_days": FORECAST_WINDOW_DAYS,
        "low_stock_days": LOW_STOCK_DAYS,
        "forecast": forecast,
    })


@bp.get("/api/donation-center/requests/<int:request_id>/donors")
@BANK_ONLY
def match_donors(request_id):
    """The donors who could actually donate for this request.

    Two filters, both from the shared rules: the donor's blood type has to be
    one the patient can receive, and the donor has to be past the 90-day wait.
    """
    connection = get_db()
    try:
        request_row = connection.execute(
            """
            SELECT r.request_id, bt.type_name
            FROM Requests r
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            WHERE r.request_id = ?
            """,
            (request_id,),
        ).fetchone()
        if request_row is None:
            return jsonify({"ok": False, "message": "Request not found."}), 404

        donors = list_donors_with_eligibility(connection)
    finally:
        connection.close()

    requested_type = request_row["type_name"]
    compatible_types = compatibility.donor_types_for(requested_type)
    matches = [
        donor
        for donor in donors
        if donor["eligible"]
        and donor["blood_type"] in compatible_types
    ]
    return jsonify({
        "ok": True,
        "request_id": request_id,
        "blood_type": requested_type,
        "compatible_types": list(compatible_types),
        "donors": matches,
    })


@bp.get("/api/donation-center/stock")
@BANK_ONLY
def bank_stock():
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Bank profile not found."}), 400
        rows = connection.execute(
            """
            SELECT bt.type_name, COALESCE(bs.quantity, 0) AS quantity
            FROM Blood_Types bt
            LEFT JOIN Bank_Stock bs
              ON bs.type_id = bt.type_id AND bs.bank_id = ?
            ORDER BY bt.type_id
            """,
            (bank_id,),
        ).fetchall()
    finally:
        connection.close()
    return jsonify({"stock": [dict(row) for row in rows]})


@bp.post("/api/donation-center/stock")
@BANK_ONLY
def update_bank_stock():
    data = request.get_json(silent=True) or request.form
    blood_type = str(data.get("bloodType") or "").strip()
    quantity_value = data.get("quantity")
    try:
        if isinstance(quantity_value, bool):
            raise ValueError
        quantity = int(quantity_value)
        if str(quantity_value).strip() != str(quantity):
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"ok": False, "message": "Quantity must be a whole number."}), 400
    if quantity < 0:
        return jsonify({"ok": False, "message": "Quantity cannot be negative."}), 400
    if quantity > 1000000:
        return jsonify({"ok": False, "message": "Quantity cannot exceed 1,000,000 units."}), 400

    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        blood = connection.execute(
            "SELECT type_id FROM Blood_Types WHERE type_name = ?",
            (blood_type,),
        ).fetchone()
        if bank_id is None or blood is None:
            return jsonify({"ok": False, "message": "Invalid bank or blood type."}), 400
        previous = connection.execute(
            "SELECT quantity FROM Bank_Stock WHERE bank_id = ? AND type_id = ?",
            (bank_id, blood["type_id"]),
        ).fetchone()
        connection.execute(
            """
            INSERT INTO Bank_Stock (bank_id, type_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(bank_id, type_id) DO UPDATE SET quantity = excluded.quantity
            """,
            (bank_id, blood["type_id"], quantity),
        )
        audit.record(
            connection,
            "stock.set",
            "Bank_Stock",
            bank_id,
            {
                "blood_type": blood_type,
                "quantity": quantity,
                "previous": 0 if previous is None else previous["quantity"],
            },
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True})


@bp.get("/api/donation-center/donors")
@STAFF
def list_donors():
    connection = get_db()
    try:
        donors = list_donors_with_eligibility(connection)
    finally:
        connection.close()
    return jsonify({"donors": donors})


@bp.post("/api/donation-center/donors")
@BANK_ONLY
def add_donor():
    data = request.get_json(silent=True) or request.form
    name = str(data.get("name") or "").strip()
    phone = str(data.get("phone") or "").strip()
    raw_blood_type = str(data.get("bloodType") or "").strip()
    blood_type = compatibility.normalize(raw_blood_type)
    raw_last_donation = str(data.get("lastDonationDate") or "").strip()
    if not name:
        return jsonify({"ok": False, "message": "Donor name is required."}), 400
    if raw_blood_type and not blood_type:
        return jsonify({"ok": False, "message": "Invalid blood type."}), 400

    last_donation_date = None
    if raw_last_donation:
        parsed_last_donation = parse_date(raw_last_donation)
        if parsed_last_donation is None:
            return jsonify({
                "ok": False,
                "message": "Enter the last donation date as YYYY-MM-DD.",
            }), 400
        if parsed_last_donation > today():
            return jsonify({
                "ok": False,
                "message": "The last donation date cannot be in the future.",
            }), 400
        last_donation_date = parsed_last_donation.isoformat()

    connection = get_db()
    try:
        type_id = None
        if blood_type:
            blood = connection.execute(
                "SELECT type_id FROM Blood_Types WHERE type_name = ?",
                (blood_type,),
            ).fetchone()
            if blood is None:
                return jsonify({"ok": False, "message": "Invalid blood type."}), 400
            type_id = blood["type_id"]

        donor_id = _insert_id(
            connection,
            "INSERT INTO Donors (donor_name, phone, type_id, last_donation_date) "
            "VALUES (?, ?, ?, ?)",
            (name, phone or None, type_id, last_donation_date),
            "donor_id",
        )
        audit.record(
            connection,
            "donor.add",
            "Donors",
            donor_id,
            {
                "donor_name": name,
                "blood_type": blood_type or None,
                "last_donation_date": last_donation_date,
            },
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({
        "ok": True,
        "donor_id": donor_id,
        "eligible": eligibility(last_donation_date)["eligible"],
    }), 201


@bp.delete("/api/donation-center/donors/<int:donor_id>")
@BANK_ONLY
def delete_donor(donor_id):
    connection = get_db()
    try:
        donor = connection.execute(
            "SELECT donor_name FROM Donors WHERE donor_id = ?",
            (donor_id,),
        ).fetchone()
        cursor = connection.execute(
            "DELETE FROM Donors WHERE donor_id = ?",
            (donor_id,),
        )
        if cursor.rowcount:
            audit.record(
                connection,
                "donor.remove",
                "Donors",
                donor_id,
                {"donor_name": donor["donor_name"] if donor else None},
            )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({"ok": False, "message": "Donor not found."}), 404
    return jsonify({"ok": True})


@bp.get("/api/donation-center/profile")
@BANK_ONLY
def get_profile():
    connection = get_db()
    try:
        bank_id = _bank_id_for(connection, session["user_id"])
        profile = None
        if bank_id is not None:
            profile = connection.execute(
                """
                SELECT bank_id AS id, bank_name AS name, city, address, phone
                FROM Banks WHERE bank_id = ?
                """,
                (bank_id,),
            ).fetchone()
    finally:
        connection.close()
    if profile is None:
        return jsonify({"ok": False, "message": "Organization profile not found."}), 404
    return jsonify({"ok": True, "profile": dict(profile), "role": BANK_ROLE})


@bp.put("/api/donation-center/profile")
@BANK_ONLY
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
        bank_id = _bank_id_for(connection, session["user_id"])
        if bank_id is None:
            return jsonify({"ok": False, "message": "Organization profile not found."}), 404
        connection.execute(
            """
            UPDATE Banks SET bank_name = ?, city = ?, address = ?, phone = ?
            WHERE bank_id = ?
            """,
            (name, city, address or None, phone or None, bank_id),
        )
        audit.record(
            connection,
            "profile.update",
            "Banks",
            bank_id,
            {"name": name, "city": city, "address": address, "phone": phone},
        )
        connection.commit()
    finally:
        connection.close()
    return jsonify({"ok": True})
