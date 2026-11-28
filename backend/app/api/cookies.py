"""The two cookies of the authentication scheme.

``lms_session``  HttpOnly: JavaScript cannot read it, so an injected script
                 cannot steal the session. Sent automatically by the browser.
``lms_csrf``     Readable by JavaScript on purpose: the front end copies its
                 value into the ``X-CSRF-Token`` header of every mutating
                 request (the "double-submit cookie" pattern, see csrf.py).

Both use ``SameSite=Lax``: the browser does not attach them to POST requests
initiated by other sites, which is a first line of defence against CSRF.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import Response

from app.core.config import Settings

SESSION_COOKIE = "lms_session"
CSRF_COOKIE = "lms_csrf"
CSRF_HEADER = "X-CSRF-Token"


def set_session_cookie(
    response: Response, token: str, expires_at: datetime, settings: Settings
) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        expires=expires_at,
        path="/",
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, secure=settings.secure_cookies, samesite="lax"
    )


def set_csrf_cookie(response: Response, token: str, settings: Settings) -> None:
    # A browser-session cookie (no expiry): renewed by GET /api/auth/csrf.
    response.set_cookie(
        CSRF_COOKIE,
        token,
        path="/",
        httponly=False,
        secure=settings.secure_cookies,
        samesite="lax",
    )
