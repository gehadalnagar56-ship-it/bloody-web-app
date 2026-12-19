"""Settings shared by all five parts.

Every part imports this module and reads its values at call time, so a test or
a deployment can change one value in one place.

Nothing here knows about Flask or about any single part.
"""
import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

IS_VERCEL = bool(os.environ.get("VERCEL"))
DATABASE_URL = os.environ.get("DATABASE_URL")
VERCEL_ENV = os.environ.get("VERCEL_ENV")


def _should_use_postgres(database_url, is_vercel, vercel_env):
    return bool(database_url) and not (is_vercel and vercel_env == "preview")


IS_POSTGRES = _should_use_postgres(DATABASE_URL, IS_VERCEL, VERCEL_ENV)
DATABASE_PATH = Path(
    os.environ.get(
        "DATABASE_PATH",
        str(Path("/tmp/bloodnet.db") if IS_VERCEL else BASE_DIR / "instance" / "bloodnet.db"),
    )
)
APP_ENV = os.environ.get(
    "APP_ENV",
    "production" if IS_VERCEL and VERCEL_ENV == "production" else "development",
).strip().lower()
IS_PRODUCTION = APP_ENV == "production"
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")
STAFF_PASSWORD = os.environ.get("STAFF_PASSWORD", "Blood@123")
SECRET_KEY = os.environ.get("BLOODNET_SECRET_KEY")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ADMIN_RECOVERY_EMAIL = os.environ.get("ADMIN_RECOVERY_EMAIL", "").strip().lower()
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USERNAME = os.environ.get("SMTP_USERNAME", "").strip()
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", SMTP_USERNAME).strip()
SESSION_LIFETIME_HOURS = 8
DEMO_ACCOUNTS = {
    "blood_admin": ("Blood@2026", "Bank_Staff"),
    "network_admin": ("Network@2026", "Bank_Staff"),
    "center_admin": ("Center@2026", "Bank_Staff"),
    "hospital_admin": ("Hospital@2026", "Hospital_Staff"),
    "system_admin": ("System@2026", "System_Admin"),
}
PRODUCTION_ADMIN_PASSWORD_ENV_VARS = {
    "blood_admin": "BLOOD_ADMIN_PASSWORD",
    "network_admin": "NETWORK_ADMIN_PASSWORD",
    "center_admin": "CENTER_ADMIN_PASSWORD",
    "hospital_admin": "HOSPITAL_ADMIN_PASSWORD",
    "system_admin": "SYSTEM_ADMIN_PASSWORD",
}
PRODUCTION_ADMIN_PASSWORDS = {
    username: os.environ.get(environment_variable, "")
    for username, environment_variable in PRODUCTION_ADMIN_PASSWORD_ENV_VARS.items()
}


def _validate_production_admin_passwords(passwords):
    configured_passwords = [password for password in passwords.values() if password]
    if not configured_passwords:
        return
    if len(configured_passwords) != len(passwords):
        raise RuntimeError(
            "Set passwords for all five additional admins before enabling them."
        )
    if any(len(password) < 16 for password in configured_passwords):
        raise RuntimeError(
            "Each additional admin password must be at least 16 characters."
        )
    if len(set(configured_passwords)) != len(configured_passwords):
        raise RuntimeError("Each additional admin must have a unique password.")


if not ADMIN_USERNAME:
    raise RuntimeError("ADMIN_USERNAME cannot be empty.")
if APP_ENV not in ("development", "production"):
    raise RuntimeError("APP_ENV must be either 'development' or 'production'.")
if ADMIN_RECOVERY_EMAIL and not EMAIL_PATTERN.fullmatch(ADMIN_RECOVERY_EMAIL):
    raise RuntimeError("ADMIN_RECOVERY_EMAIL must be a valid email address.")
if not 1 <= SMTP_PORT <= 65535:
    raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
if IS_PRODUCTION:
    if not SECRET_KEY or len(SECRET_KEY) < 32:
        raise RuntimeError("Set BLOODNET_SECRET_KEY to a random value of at least 32 characters.")
    if IS_VERCEL and not DATABASE_URL:
        raise RuntimeError("Set DATABASE_URL to a persistent PostgreSQL database on Vercel.")
    if IS_POSTGRES:
        _validate_production_admin_passwords(PRODUCTION_ADMIN_PASSWORDS)
