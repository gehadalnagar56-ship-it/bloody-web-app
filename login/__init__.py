"""The login part: accounts, sessions and the public landing page.

Owner: whoever takes this folder. It owns

    login/routes.py   the landing page and the account API
    login/auth.py     the guards the other four parts import
    login/mail.py     password reset email
    login/pages/      the landing page itself
    login/static/     its own CSS and JavaScript
"""
from login.routes import bp

__all__ = ["bp"]
