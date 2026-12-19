"""The admin part: the console a System_Admin uses.

Endpoints owned here:

    GET  /admin                                 the page
    GET  /api/admin/dashboard                   organizations, pending accounts, requests, donors
    GET  /api/admin/stats                       counts, fulfilment rate, approval time, stock totals
    GET  /api/admin/audit-log                   who changed what, newest first
    GET  /api/admin/export/<kind>.csv           requests, stock or donors as a CSV file
    PUT  /api/admin/organizations/<kind>/<id>/coordinates   put an organization on the map
    POST /api/admin/users/<user_id>/<action>    approve or reject a pending account
"""
import csv
import io
from pathlib import Path

from flask import Blueprint, Response, jsonify, request, send_from_directory

from data import audit
from data.dates import parse_timestamp
from data.donors import eligibility
from data.db import get_db
from login.auth import ADMIN_ROLE, api_role, page_role

PAGES_DIR = Path(__file__).resolve().parent / "pages"

bp = Blueprint("admin", __name__, static_folder="static", static_url_path="/static/admin")


@bp.get("/admin")
@page_role(ADMIN_ROLE)
def admin_page():
    return send_from_directory(PAGES_DIR, "admin.html")


@bp.get("/api/admin/dashboard")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def admin_dashboard():
    connection = get_db()
    try:
        organizations = connection.execute(
            """
            SELECT 'Hospital' AS type, hospital_id AS id, hospital_name AS name,
                   city, address, latitude, longitude
            FROM Hospitals
            UNION ALL
            SELECT 'Donation Center' AS type, bank_id AS id, bank_name AS name,
                   city, address, latitude, longitude
            FROM Banks
            """
        ).fetchall()
        pending_users = connection.execute(
            """
            SELECT u.user_id, u.username, u.role, u.account_status, u.created_at,
                   COALESCE(h.hospital_name, b.bank_name) AS organization_name,
                   COALESCE(h.phone, b.phone) AS phone
            FROM Users u
            LEFT JOIN Hospitals h ON h.hospital_id = u.hospital_id
            LEFT JOIN Banks b ON b.bank_id = u.bank_id
            WHERE u.account_status = 'Pending'
            ORDER BY u.created_at DESC
            """
        ).fetchall()
        requests = connection.execute(
            """
            SELECT r.request_id, h.hospital_name, bt.type_name, r.quantity,
                   r.urgency, r.request_date, r.status
            FROM Requests r
            JOIN Hospitals h ON h.hospital_id = r.hospital_id
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            ORDER BY r.request_date DESC
            """
        ).fetchall()
        donors = connection.execute(
            "SELECT donor_id, donor_name, phone FROM Donors ORDER BY donor_id DESC"
        ).fetchall()
    finally:
        connection.close()

    return jsonify({
        "organizations": [dict(row) for row in organizations],
        "pendingUsers": [dict(row) for row in pending_users],
        "requests": [dict(row) for row in requests],
        "donors": [dict(row) for row in donors],
    })


@bp.get("/api/admin/stats")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def admin_stats():
    """The numbers a discussion needs, in one JSON answer.

    Requests per blood type, the share that reached approval, how long approval
    took, and how many units each organization holds right now. The approval
    moment is the transfer row's ``created_at``, because that is written in the
    same transaction that approves the request.
    """
    connection = get_db()
    try:
        request_rows = connection.execute(
            """
            SELECT bt.type_name, r.status, r.request_date,
                   t.created_at AS approved_at
            FROM Requests r
            JOIN Blood_Types bt ON bt.type_id = r.type_id
            LEFT JOIN Transfers t ON t.request_id = r.request_id
            """
        ).fetchall()
        bank_stock = connection.execute(
            """
            SELECT bt.type_name, COALESCE(SUM(bs.quantity), 0) AS units
            FROM Blood_Types bt
            LEFT JOIN Bank_Stock bs ON bs.type_id = bt.type_id
            GROUP BY bt.type_id, bt.type_name
            ORDER BY bt.type_id
            """
        ).fetchall()
        hospital_stock = connection.execute(
            """
            SELECT bt.type_name, COALESCE(SUM(hs.quantity), 0) AS units
            FROM Blood_Types bt
            LEFT JOIN Hospital_Stock hs ON hs.type_id = bt.type_id
            GROUP BY bt.type_id, bt.type_name
            ORDER BY bt.type_id
            """
        ).fetchall()
    finally:
        connection.close()

    per_type = {}
    totals = {"total": 0, "pending": 0, "approved": 0, "cancelled": 0}
    approval_hours = []
    for row in request_rows:
        bucket = per_type.setdefault(
            row["type_name"],
            {"type_name": row["type_name"], "total": 0, "pending": 0,
             "approved": 0, "cancelled": 0},
        )
        bucket["total"] += 1
        totals["total"] += 1
        status = row["status"]
        if status == "Pending":
            bucket["pending"] += 1
            totals["pending"] += 1
        elif status in ("Approved", "Fulfilled"):
            bucket["approved"] += 1
            totals["approved"] += 1
        elif status == "Cancelled":
            bucket["cancelled"] += 1
            totals["cancelled"] += 1
        asked_at = parse_timestamp(row["request_date"])
        approved_at = parse_timestamp(row["approved_at"])
        if asked_at is not None and approved_at is not None:
            approval_hours.append((approved_at - asked_at).total_seconds() / 3600.0)

    requests_by_type = []
    for bucket in per_type.values():
        bucket["fulfilment_rate"] = _percentage(bucket["approved"], bucket["total"])
        requests_by_type.append(bucket)
    requests_by_type.sort(key=lambda bucket: bucket["type_name"])

    stock_by_type = []
    bank_units_by_type = {row["type_name"]: row["units"] for row in bank_stock}
    hospital_units_by_type = {
        row["type_name"]: row["units"] for row in hospital_stock
    }
    for type_name, units in bank_units_by_type.items():
        stock_by_type.append({
            "type_name": type_name,
            "bank_units": units,
            "hospital_units": hospital_units_by_type.get(type_name, 0),
            "total_units": units + hospital_units_by_type.get(type_name, 0),
        })

    return jsonify({
        "requests": {
            "total": totals["total"],
            "pending": totals["pending"],
            "approved": totals["approved"],
            "cancelled": totals["cancelled"],
            "fulfilment_rate": _percentage(totals["approved"], totals["total"]),
        },
        "requestsByType": requests_by_type,
        "approvalTime": {
            "average_hours": _round(approval_hours),
            "approved_requests": len(approval_hours),
        },
        "stock": {
            "bank_units": sum(row["units"] for row in bank_stock),
            "hospital_units": sum(row["units"] for row in hospital_stock),
            "byType": stock_by_type,
        },
    })


def _percentage(part, whole):
    if not whole:
        return 0.0
    return round(part * 100.0 / whole, 1)


def _round(values):
    if not values:
        return None
    return round(sum(values) / len(values), 2)


@bp.get("/api/admin/audit-log")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def audit_log():
    connection = get_db()
    try:
        entries = audit.recent_entries(
            connection,
            limit=request.args.get("limit", audit.DEFAULT_LIMIT),
            entity=request.args.get("entity"),
        )
    finally:
        connection.close()
    return jsonify({"entries": entries})


CSV_EXPORTS = {
    "requests": (
        "requests.csv",
        ["request_id", "hospital_name", "blood_type", "quantity", "urgency",
         "status", "request_date", "accepted_by"],
        """
        SELECT r.request_id, h.hospital_name, bt.type_name, r.quantity,
               r.urgency, r.status, r.request_date, b.bank_name
        FROM Requests r
        JOIN Hospitals h ON h.hospital_id = r.hospital_id
        JOIN Blood_Types bt ON bt.type_id = r.type_id
        LEFT JOIN Banks b ON b.bank_id = r.accepted_by
        ORDER BY r.request_id
        """,
    ),
    "stock": (
        "stock.csv",
        ["organization", "city", "blood_type", "quantity"],
        """
        SELECT b.bank_name, b.city, bt.type_name, bs.quantity
        FROM Bank_Stock bs
        JOIN Banks b ON b.bank_id = bs.bank_id
        JOIN Blood_Types bt ON bt.type_id = bs.type_id
        UNION ALL
        SELECT h.hospital_name, h.city, bt.type_name, hs.quantity
        FROM Hospital_Stock hs
        JOIN Hospitals h ON h.hospital_id = hs.hospital_id
        JOIN Blood_Types bt ON bt.type_id = hs.type_id
        ORDER BY 1, 3
        """,
    ),
    "donors": (
        "donors.csv",
        ["donor_id", "donor_name", "phone", "blood_type", "last_donation_date", "eligible"],
        """
        SELECT d.donor_id, d.donor_name, d.phone, bt.type_name,
               d.last_donation_date
        FROM Donors d
        LEFT JOIN Blood_Types bt ON bt.type_id = d.type_id
        ORDER BY d.donor_id
        """,
    ),
}


@bp.get("/api/admin/export/<kind>.csv")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def export_csv(kind):
    """One CSV file per table the console shows, with the admin role check."""
    export = CSV_EXPORTS.get(kind)
    if export is None:
        return jsonify({"ok": False, "message": "Unknown export."}), 404
    filename, headers, query = export

    connection = get_db()
    try:
        rows = connection.execute(query).fetchall()
    finally:
        connection.close()

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        values = [row[column] for column in row.keys()]
        if kind == "donors":
            values.append("yes" if _donor_is_eligible(row) else "no")
        writer.writerow(["" if value is None else value for value in values])

    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="{}"'.format(filename)},
    )


def _donor_is_eligible(row):
    return eligibility(row["last_donation_date"])["eligible"]


@bp.put("/api/admin/organizations/<kind>/<int:organization_id>/coordinates")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def set_organization_coordinates(kind, organization_id):
    """Move an organization's pin on the map."""
    tables = {"bank": ("Banks", "bank_id"), "hospital": ("Hospitals", "hospital_id")}
    table = tables.get(str(kind).strip().lower())
    if table is None:
        return jsonify({"ok": False, "message": "Unknown organization type."}), 400

    data = request.get_json(silent=True) or request.form
    try:
        latitude = float(data.get("latitude"))
        longitude = float(data.get("longitude"))
    except (TypeError, ValueError):
        return jsonify({
            "ok": False,
            "message": "Latitude and longitude must be numbers.",
        }), 400
    if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
        return jsonify({
            "ok": False,
            "message": "Latitude must be between -90 and 90 and longitude between -180 and 180.",
        }), 400

    table_name, id_column = table
    connection = get_db()
    try:
        cursor = connection.execute(
            "UPDATE {} SET latitude = ?, longitude = ? WHERE {} = ?".format(
                table_name, id_column
            ),
            (round(latitude, 5), round(longitude, 5), organization_id),
        )
        if cursor.rowcount:
            audit.record(
                connection,
                "organization.location",
                table_name,
                organization_id,
                {"latitude": round(latitude, 5), "longitude": round(longitude, 5)},
            )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({"ok": False, "message": "Organization not found."}), 404
    return jsonify({
        "ok": True,
        "latitude": round(latitude, 5),
        "longitude": round(longitude, 5),
    })


@bp.post("/api/admin/users/<int:user_id>/<action>")
@api_role(ADMIN_ROLE, message="Administrator access required.")
def review_user(user_id, action):
    if action not in ("approve", "reject"):
        return jsonify({"ok": False, "message": "Invalid action."}), 400

    status = "Approved" if action == "approve" else "Rejected"
    connection = get_db()
    try:
        cursor = connection.execute(
            """
            UPDATE Users SET account_status = ?
            WHERE user_id = ? AND role IN ('Bank_Staff', 'Hospital_Staff')
              AND account_status = 'Pending'
            """,
            (status, user_id),
        )
        if cursor.rowcount:
            audit.record(
                connection,
                "user.approve" if action == "approve" else "user.reject",
                "Users",
                user_id,
                {"account_status": status},
            )
        connection.commit()
    finally:
        connection.close()
    if cursor.rowcount == 0:
        return jsonify({"ok": False, "message": "User not found."}), 404
    return jsonify({"ok": True, "account_status": status})
