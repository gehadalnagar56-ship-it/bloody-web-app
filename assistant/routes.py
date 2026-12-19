"""The assistant part: the Arabic helper panel on the desks.

Endpoints owned here:

    POST /api/assistant/ask    one question in, one Arabic answer out

The panel is a small script the pages include; it posts here and prints the
answer. Everything the assistant may say is gathered by
``assistant.brain.build_context`` from the caller's own rows, so a bank never
sees another bank's stock and a hospital never sees another hospital's
requests.
"""
from flask import Blueprint, jsonify, request, session

from assistant.brain import answer_question
from data.db import get_db
from login.auth import api_login_required

bp = Blueprint(
    "assistant",
    __name__,
    static_folder="static",
    static_url_path="/static/assistant",
)

MAX_QUESTION_LENGTH = 300


@bp.post("/api/assistant/ask")
@api_login_required
def ask():
    data = request.get_json(silent=True) or request.form
    question = str(data.get("question") or "").strip()
    if len(question) > MAX_QUESTION_LENGTH:
        return jsonify({
            "ok": False,
            "message": "Question is too long.",
        }), 400

    role = session.get("role")
    connection = get_db()
    try:
        user = connection.execute(
            "SELECT bank_id, hospital_id FROM Users WHERE user_id = ?",
            (session["user_id"],),
        ).fetchone()
        if user is None:
            return jsonify({"ok": False, "message": "Login required."}), 401
        result = answer_question(
            connection,
            question,
            role,
            bank_id=user["bank_id"],
            hospital_id=user["hospital_id"],
        )
    finally:
        connection.close()

    return jsonify({
        "ok": True,
        "reply": result["reply"],
        "intent": result["intent"],
        "blood_type": result.get("blood_type"),
    })
