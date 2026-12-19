"""Bloody Web - the composition root.

This file is the only place where the five parts meet. It creates the Flask
application, hands each part its blueprint, serves the shared brand assets and
turns an empty database into a usable one.

The parts themselves live in:

    login/            accounts, sessions and the public landing page
    admin/            the System_Admin console
    hospital/         the hospital desk
    donation_center/  the donation centre desk
    data/             database schema, seed data, migrations, connection layer
    assistant/        the Arabic helper panel and the rules behind it
"""
import secrets
from datetime import timedelta

from flask import Flask, abort, jsonify, redirect, request, send_from_directory, session

import config
from admin import bp as admin_bp
from assistant import bp as assistant_bp
from data import bp as data_bp
from data.db import DATABASE_ERRORS, get_db
from data.init_db import init_db
from donation_center import bp as donation_center_bp
from hospital import bp as hospital_bp
from login import bp as login_bp

STATIC_DIR = config.BASE_DIR / "static"

# Methods that change something have to carry the token the pages hold.
UNSAFE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
CSRF_HEADER = "X-CSRF-Token"
CSRF_FIELD = "csrf_token"

# Old links from the single-folder version of the project keep working.
PAGE_ALIASES = {
    "index.html": "/",
    "admin.html": "/admin",
    "hospital.html": "/hospital",
    "donation-center.html": "/donation-center",
}


def create_app():
    app = Flask(__name__, static_folder=None)
    app.secret_key = config.SECRET_KEY or secrets.token_hex(32)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=config.IS_PRODUCTION,
        PERMANENT_SESSION_LIFETIME=timedelta(hours=config.SESSION_LIFETIME_HOURS),
    )

    # The five parts. Order does not matter: each part owns its own URLs.
    app.register_blueprint(login_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(hospital_bp)
    app.register_blueprint(donation_center_bp)
    app.register_blueprint(data_bp)
    app.register_blueprint(assistant_bp)

    @app.get("/healthz")
    def health_check():
        connection = get_db()
        try:
            connection.execute("SELECT 1")
        except DATABASE_ERRORS:
            connection.close()
            return jsonify({"ok": False}), 503
        connection.close()
        return jsonify({"ok": True})

    @app.get("/api/csrf-token")
    def csrf_token():
        """Hand the page its token, and keep it in the session to compare later."""
        token = session.get("csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token
        response = jsonify({"csrf_token": token})
        # Readable by the page's own script on purpose: it echoes it back in a
        # header, and a cross-site page cannot read this cookie.
        response.set_cookie(
            "csrf_token",
            token,
            samesite="Lax",
            secure=config.IS_PRODUCTION,
            httponly=False,
        )
        return response

    @app.before_request
    def check_csrf():
        if request.method not in UNSAFE_METHODS:
            return None
        expected = session.get("csrf_token")
        if not expected:
            # No token was ever issued for this session, so there is nothing to
            # compare against: ask the page to fetch one.
            return jsonify({
                "ok": False,
                "message": "Missing security token. Reload the page and try again.",
            }), 400
        supplied = request.headers.get(CSRF_HEADER) or request.form.get(CSRF_FIELD)
        if not supplied or not secrets.compare_digest(str(supplied), str(expected)):
            return jsonify({
                "ok": False,
                "message": "Security token mismatch. Reload the page and try again.",
            }), 400
        return None

    @app.get("/manifest.webmanifest")
    def web_manifest():
        response = send_from_directory(STATIC_DIR, "manifest.webmanifest")
        response.mimetype = "application/manifest+json"
        return response

    @app.get("/sw.js")
    def service_worker():
        # Served from the root on purpose: a worker controls the scope it is
        # served from, and this one has to cover the whole app.
        response = send_from_directory(STATIC_DIR, "sw.js")
        response.mimetype = "text/javascript"
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/offline.html")
    def offline_page():
        return send_from_directory(STATIC_DIR, "offline.html")

    @app.get("/shared/<path:filename>")
    def shared_files(filename):
        return send_from_directory(STATIC_DIR, filename)

    @app.get("/vendor/<path:filename>")
    def vendor_files(filename):
        return send_from_directory(STATIC_DIR / "vendor", filename)

    @app.get("/images/<path:filename>")
    def image_files(filename):
        return send_from_directory(config.BASE_DIR / "public" / "images", filename)

    @app.get("/html/<path:filename>")
    def html_pages(filename):
        target = PAGE_ALIASES.get(filename)
        if target is None:
            abort(404)
        return redirect(target)

    with app.app_context():
        init_db()

    return app


app = create_app()


if __name__ == "__main__":
    import os

    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
    )
