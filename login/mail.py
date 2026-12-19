"""Email delivery. Owner: the login part.

Tests patch ``login.mail.is_configured``, ``login.mail.send_reset_code`` and
``login.mail.send_urgent_request_alert``, so routes call these functions
through the module (``mail.send_reset_code``) rather than importing them by
name.

Two kinds of mail leave the project:

    a password reset code, to one person
    an urgent blood request, to the banks that can serve it
"""
import smtplib
import ssl
from email.message import EmailMessage

import config


def is_configured():
    return all(
        (config.SMTP_HOST, config.SMTP_USERNAME, config.SMTP_PASSWORD, config.SMTP_FROM)
    )


def send_reset_code(recipient, code):
    if not is_configured():
        raise RuntimeError("Password reset email delivery is not configured.")

    message = EmailMessage()
    message["Subject"] = "Your Bloody Web password reset code"
    message["From"] = config.SMTP_FROM
    message["To"] = recipient
    message.set_content(
        "Your Bloody Web password reset code is {}.\n"
        "It expires in 10 minutes. If you did not request this, ignore this email."
        .format(code)
    )
    _deliver(message)


def send_urgent_request_alert(recipients, blood_type, quantity, hospital_name, city):
    """Tell the banks that can serve an urgent request, in one message.

    The banks go in Bcc so no donation centre learns which other centres were
    asked. Returns the number of recipients the message was addressed to.
    """
    if not is_configured():
        raise RuntimeError("Urgent request email delivery is not configured.")

    addresses = [address for address in recipients if address]
    if not addresses:
        return 0

    message = EmailMessage()
    message["Subject"] = "Urgent: {} units of {} needed by {}".format(
        quantity,
        blood_type,
        hospital_name,
    )
    message["From"] = config.SMTP_FROM
    message["To"] = config.SMTP_FROM
    message["Bcc"] = ", ".join(addresses)
    message.set_content(
        "{} in {} needs {} units of {} blood as soon as possible.\n\n"
        "Sign in to Bloody Web and check the request list if you can supply "
        "this blood type or a compatible one.\n".format(
            hospital_name,
            city,
            quantity,
            blood_type,
        )
    )
    _deliver(message)
    return len(addresses)


def _deliver(message):
    if config.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(
            config.SMTP_HOST,
            config.SMTP_PORT,
            timeout=10,
            context=ssl.create_default_context(),
        ) as server:
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.send_message(message)
    else:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(config.SMTP_USERNAME, config.SMTP_PASSWORD)
            server.send_message(message)
