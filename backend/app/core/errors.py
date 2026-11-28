"""Application errors and the exception handlers that render them.

Every error response has the same JSON shape, whatever produced it:

.. code-block:: json

    {"detail": "Message en français.", "code": "not_found"}

Validation errors additionally carry an ``errors`` list (see
:mod:`app.core.validation_fr`). Clients can display ``detail`` directly and
branch on ``code``, which is stable and in English.

Services raise the :class:`AppError` subclasses below instead of FastAPI's
``HTTPException``. That keeps HTTP concerns out of business logic: a service
says "not found" and the handler decides what that means in HTTP.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core import messages
from app.core.storage import StorageError
from app.core.validation_fr import FieldError, translate_errors

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Response schemas (also documented in OpenAPI)
# ---------------------------------------------------------------------------


class ErrorResponse(BaseModel):
    """Body of every error response."""

    detail: str
    code: str


class ValidationErrorResponse(ErrorResponse):
    """Body of a 422 response: one entry per invalid field."""

    errors: list[FieldError]


# ---------------------------------------------------------------------------
# Exception hierarchy
# ---------------------------------------------------------------------------


class AppError(Exception):
    """Base class of expected, user-facing errors.

    Subclasses set a default status, code and French message; callers may
    override the message (always with a constant from ``messages``).
    """

    status_code: int = 400
    code: str = "bad_request"
    default_message: str = messages.BAD_REQUEST

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.message = message or self.default_message
        if code is not None:
            self.code = code
        self.headers = dict(headers) if headers else None
        super().__init__(self.message)


class AuthenticationError(AppError):
    status_code = 401
    code = "unauthenticated"
    default_message = messages.UNAUTHENTICATED


class PermissionDeniedError(AppError):
    status_code = 403
    code = "forbidden"
    default_message = messages.FORBIDDEN


class InvalidInputError(AppError):
    """Well-formed input rejected by a business rule that needs context
    (e.g. a password containing the account's e-mail address)."""

    status_code = 422
    code = "invalid_input"
    default_message = messages.VALIDATION_FAILED


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    default_message = messages.NOT_FOUND


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    default_message = messages.CONFLICT


class TooManyRequestsError(AppError):
    status_code = 429
    code = "too_many_requests"
    default_message = messages.TOO_MANY_REQUESTS


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "service_unavailable"
    default_message = messages.SERVICE_UNAVAILABLE


# ---------------------------------------------------------------------------
# Handlers
#
# Starlette types every handler as (Request, Exception). Each handler below
# is registered for one exception class only, hence the ``cast`` calls.
# ---------------------------------------------------------------------------

#: Stable codes for errors raised by the framework itself.
_CODE_BY_STATUS: dict[int, str] = {
    400: "bad_request",
    401: "unauthenticated",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    413: "payload_too_large",
    415: "unsupported_media_type",
    429: "too_many_requests",
    503: "service_unavailable",
}


def _error_json(
    status_code: int,
    detail: str,
    code: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(detail=detail, code=code)
    return JSONResponse(body.model_dump(), status_code=status_code, headers=headers)


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    error = cast(AppError, exc)  # registered for AppError only
    return _error_json(error.status_code, error.message, error.code, error.headers)


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Errors raised by Starlette/FastAPI (unknown route, wrong method, ...).

    When the framework raises them, ``detail`` is the English reason phrase
    ("Not Found"), which is replaced by the French message for the status
    code. A custom detail (e.g. from ``HTTPException(404, messages.X)``) is
    kept as is.
    """
    error = cast(StarletteHTTPException, exc)
    detail = error.detail
    if not isinstance(detail, str) or detail == HTTPStatus(error.status_code).phrase:
        detail = messages.DEFAULT_BY_STATUS.get(error.status_code, messages.BAD_REQUEST)
    code = _CODE_BY_STATUS.get(error.status_code, "http_error")
    return _error_json(error.status_code, detail, code, error.headers)


async def validation_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    error = cast(RequestValidationError, exc)
    body = ValidationErrorResponse(
        detail=messages.VALIDATION_FAILED,
        code="validation_error",
        errors=translate_errors(error.errors()),
    )
    return JSONResponse(body.model_dump(), status_code=422)


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Last resort: log the full error, show the user a neutral message."""
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return _error_json(500, messages.INTERNAL_ERROR, "internal_error")


async def storage_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """The object store is down or misconfigured: a 503, never a 500.

    The cause is already logged by the storage module; clients only learn
    that they should retry later.
    """
    return await app_error_handler(
        request, ServiceUnavailableError(messages.STORAGE_UNAVAILABLE, code="storage_unavailable")
    )


def install_exception_handlers(app: FastAPI) -> None:
    """Register every handler on ``app``. Called once by the app factory."""
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(StorageError, storage_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
