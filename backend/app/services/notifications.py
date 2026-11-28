"""Composition of the e-mails the platform sends (all in French)."""

from __future__ import annotations

from urllib.parse import urlencode

from app.core import messages
from app.core.config import Settings
from app.core.email import OutgoingEmail, render_email
from app.models.user import User

#: Front-end routes are user-facing, hence in French (API paths stay English).
RESET_PASSWORD_PATH = "/reinitialiser-mot-de-passe"


def welcome_email(user: User, settings: Settings) -> OutgoingEmail:
    return render_email(
        "welcome",
        to=user.email,
        subject=messages.EMAIL_SUBJECT_WELCOME,
        display_name=user.display_name,
        app_url=settings.frontend_url,
    )


def password_reset_email(user: User, token: str, settings: Settings) -> OutgoingEmail:
    # The link is built from configuration, never from the request's Host
    # header, which a client controls (host-header poisoning).
    reset_url = (
        f"{settings.frontend_url.rstrip('/')}{RESET_PASSWORD_PATH}?{urlencode({'token': token})}"
    )
    return render_email(
        "password_reset",
        to=user.email,
        subject=messages.EMAIL_SUBJECT_PASSWORD_RESET,
        display_name=user.display_name,
        reset_url=reset_url,
        lifetime_minutes=settings.password_reset_lifetime_minutes,
    )
