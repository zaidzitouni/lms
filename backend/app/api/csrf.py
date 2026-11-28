"""Cross-Site Request Forgery (CSRF) protection.

The threat
    Because the browser attaches the session cookie automatically, a
    malicious page could make a logged-in user's browser send, for example,
    ``POST /api/me/password`` without their knowledge.

The defence (three layers, applied to every POST/PUT/PATCH/DELETE)
    1. ``SameSite=Lax`` cookies (see cookies.py): modern browsers do not send
       them on cross-site POSTs.
    2. **Origin check**: browsers send an ``Origin`` header with every
       mutating request; it must be the front end or the API itself.
    3. **Double-submit token**: the request must carry an ``X-CSRF-Token``
       header equal to the ``lms_csrf`` cookie. Another site can make the
       browser *send* the cookie but cannot *read* it, so it cannot copy
       the value into the header.

The check is a router dependency rather than a middleware, so its failures
go through the normal exception handlers (French message, ``csrf_failed``).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Request, Security
from fastapi.security import APIKeyHeader

from app.api.cookies import CSRF_COOKIE, CSRF_HEADER
from app.api.deps import SettingsDep
from app.core import messages
from app.core.errors import PermissionDeniedError
from app.core.security import tokens_match

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

#: Declared as a security scheme so that /api/docs shows an "Authorize"
#: field where a developer can paste the token from GET /api/auth/csrf.
csrf_header = APIKeyHeader(
    name=CSRF_HEADER,
    scheme_name="CSRF",
    description="Valeur du cookie lms_csrf (voir GET /api/auth/csrf). "
    "Obligatoire pour POST, PUT, PATCH et DELETE.",
    auto_error=False,
)


def _csrf_error() -> PermissionDeniedError:
    return PermissionDeniedError(messages.CSRF_FAILED, code="csrf_failed")


async def verify_csrf(
    request: Request,
    settings: SettingsDep,
    header_token: Annotated[str | None, Security(csrf_header)],
) -> None:
    if request.method in SAFE_METHODS:
        return

    origin = request.headers.get("origin")
    if origin is not None:
        own_origin = f"{request.url.scheme}://{request.url.netloc}"
        if origin not in {settings.frontend_origin, own_origin}:
            raise _csrf_error()

    cookie_token = request.cookies.get(CSRF_COOKIE)
    if not cookie_token or not header_token or not tokens_match(cookie_token, header_token):
        raise _csrf_error()
