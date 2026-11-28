"""Helpers shared by the test modules."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import CSRF_COOKIE, CSRF_HEADER
from app.models.user import User, UserRole

PASSWORD = "Apprendre2026"  # satisfies the policy: 13 characters, letters and digits


async def register(
    client: AsyncClient,
    email: str = "alice@example.com",
    *,
    password: str = PASSWORD,
    display_name: str = "Alice Martin",
) -> dict[str, Any]:
    response = await client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert response.status_code == 201, response.text
    sync_csrf(client)
    return response.json()  # type: ignore[no-any-return]


async def login(
    client: AsyncClient, email: str = "alice@example.com", password: str = PASSWORD
) -> Response:
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    sync_csrf(client)
    return response


def sync_csrf(client: AsyncClient) -> None:
    """Login and logout rotate the CSRF cookie: copy the new value to the header,
    exactly as the front end will after these calls."""
    if token := client.cookies.get(CSRF_COOKIE):
        client.headers[CSRF_HEADER] = token


async def set_role(db: AsyncSession, email: str, role: UserRole) -> User:
    user = (await db.scalars(select(User).where(User.email == email))).one()
    user.role = role
    await db.commit()
    return user


def french_errors(response: Response) -> dict[str, str]:
    """Map field path -> French message of a 422 response."""
    return {error["field"]: error["message"] for error in response.json()["errors"]}


async def logout(client: AsyncClient) -> Response:
    response = await client.post("/api/auth/logout")
    sync_csrf(client)
    return response
