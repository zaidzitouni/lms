"""Helpers to document error responses in the OpenAPI schema.

FastAPI documents successful responses automatically, but not the errors a
route can raise. ``error_responses(404, 409)`` adds them with the project's
real error body, so the generated documentation matches what clients get.
"""

from __future__ import annotations

from typing import Any

from app.core import messages
from app.core.errors import ErrorResponse, ValidationErrorResponse


def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """Build the ``responses=`` argument of a route or router."""
    documented: dict[int | str, dict[str, Any]] = {}
    for status_code in status_codes:
        model = ValidationErrorResponse if status_code == 422 else ErrorResponse
        documented[status_code] = {
            "model": model,
            "description": messages.DEFAULT_BY_STATUS.get(status_code, ""),
        }
    return documented
