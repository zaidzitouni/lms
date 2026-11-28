"""Registration, login, sessions, CSRF and logout."""

from __future__ import annotations

from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import CSRF_HEADER, SESSION_COOKIE
from app.core import messages
from app.core.email import MemoryMailer
from app.core.time import utcnow
from app.models.auth import AuthSession
from app.models.user import User
from tests.conftest import ClientFactory
from tests.helpers import PASSWORD, french_errors, login, logout, register

pytestmark = pytest.mark.anyio


# ---------------------------------------------------------------------------
# CSRF token
# ---------------------------------------------------------------------------


async def test_csrf_endpoint_is_stable_within_a_browser(client: AsyncClient) -> None:
    first = (await client.get("/api/auth/csrf")).json()["csrf_token"]
    second = (await client.get("/api/auth/csrf")).json()["csrf_token"]
    assert first == second == client.headers[CSRF_HEADER]
    assert len(first) >= 40


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


async def test_register_logs_in_and_sends_welcome_email(
    client: AsyncClient, mailer: MemoryMailer
) -> None:
    response = await client.post(
        "/api/auth/register",
        json={"email": "Alice@Example.com", "password": PASSWORD, "display_name": "  Alice  "},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "alice@example.com"  # normalised
    assert body["display_name"] == "Alice"  # trimmed
    assert body["role"] == "learner"
    assert "password" not in response.text and "hash" not in response.text

    cookie_header = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookie_header if c.startswith(SESSION_COOKIE))
    assert "HttpOnly" in session_cookie
    assert "samesite=lax" in session_cookie.lower()

    me = await client.get("/api/me")
    assert me.status_code == 200 and me.json()["id"] == body["id"]

    (email,) = mailer.outbox
    assert email.to == "alice@example.com"
    assert email.subject == messages.EMAIL_SUBJECT_WELCOME
    assert "Bonjour Alice" in email.text and "Bonjour Alice" in email.html


async def test_register_rejects_duplicate_email_ignoring_case(client: AsyncClient) -> None:
    await register(client, "bob@example.com")
    response = await client.post(
        "/api/auth/register",
        json={"email": "BOB@example.com", "password": PASSWORD, "display_name": "Bob"},
    )
    assert response.status_code == 409
    assert response.json() == {
        "detail": messages.EMAIL_ALREADY_REGISTERED,
        "code": "email_taken",
    }


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("court1", "Ce champ doit contenir au moins 10 caractères."),
        ("sansaucunchiffre", messages.PASSWORD_TOO_SIMPLE),
        ("1234567890", messages.PASSWORD_TOO_SIMPLE),
        ("claire.dupont2026", messages.PASSWORD_CONTAINS_EMAIL),
    ],
)
async def test_register_password_policy(client: AsyncClient, password: str, message: str) -> None:
    response = await client.post(
        "/api/auth/register",
        json={"email": "claire.dupont@example.com", "password": password, "display_name": "C"},
    )
    assert response.status_code == 422
    assert french_errors(response) == {"password": message}


# ---------------------------------------------------------------------------
# Login and current user
# ---------------------------------------------------------------------------


async def test_login_and_generic_failure_message(client_factory: ClientFactory) -> None:
    async with client_factory() as alice:
        await register(alice)

    async with client_factory() as browser:
        wrong_password = await login(browser, password="Mauvais2026")
        unknown_email = await login(browser, email="nobody@example.com")
        for response in (wrong_password, unknown_email):
            assert response.status_code == 401
            assert response.json() == {
                "detail": messages.INVALID_CREDENTIALS,
                "code": "invalid_credentials",
            }
        assert (await browser.get("/api/me")).status_code == 401

        ok = await login(browser, email="ALICE@example.com")
        assert ok.status_code == 200
        assert ok.json()["last_login_at"] is not None
        assert (await browser.get("/api/me")).status_code == 200


async def test_me_requires_a_valid_session(client: AsyncClient) -> None:
    response = await client.get("/api/me")
    assert response.status_code == 401
    assert response.json()["code"] == "unauthenticated"

    client.cookies.set(SESSION_COOKIE, "forged-token-value")
    response = await client.get("/api/me")
    assert response.status_code == 401
    assert response.json() == {"detail": messages.SESSION_EXPIRED, "code": "session_expired"}


async def test_logout_revokes_the_server_side_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    assert await db_session.scalar(select(func.count()).select_from(AuthSession)) == 1

    assert (await logout(client)).status_code == 204
    assert await db_session.scalar(select(func.count()).select_from(AuthSession)) == 0
    assert (await client.get("/api/me")).status_code == 401
    # Logging out twice is harmless.
    assert (await logout(client)).status_code == 204


# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------

CSRF_REJECTED = {"detail": messages.CSRF_FAILED, "code": "csrf_failed"}


async def test_mutations_without_csrf_header_are_rejected(client: AsyncClient) -> None:
    del client.headers[CSRF_HEADER]
    response = await client.post("/api/auth/login", json={"email": "a@b.fr", "password": "x"})
    assert response.status_code == 403
    assert response.json() == CSRF_REJECTED


async def test_mutations_with_wrong_csrf_token_are_rejected(client: AsyncClient) -> None:
    client.headers[CSRF_HEADER] = "not-the-cookie-value"
    response = await client.post("/api/auth/logout")
    assert response.json() == CSRF_REJECTED


async def test_foreign_origin_is_rejected_even_with_token(client: AsyncClient) -> None:
    response = await client.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json() == CSRF_REJECTED

    allowed = await client.post("/api/auth/logout", headers={"Origin": "http://localhost:5173"})
    assert allowed.status_code == 204


async def test_safe_methods_need_no_csrf_token(client: AsyncClient) -> None:
    del client.headers[CSRF_HEADER]
    assert (await client.get("/api/health")).status_code == 200


# ---------------------------------------------------------------------------
# Session lifetime
# ---------------------------------------------------------------------------


async def _only_session(db: AsyncSession) -> AuthSession:
    return (await db.scalars(select(AuthSession))).one()


async def test_expired_session_is_rejected_and_deleted(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    session = await _only_session(db_session)
    session.expires_at = utcnow() - timedelta(seconds=1)
    await db_session.commit()

    assert (await client.get("/api/me")).status_code == 401
    assert await db_session.scalar(select(func.count()).select_from(AuthSession)) == 0


async def test_active_session_is_renewed_when_half_expired(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await register(client)
    session = await _only_session(db_session)
    session.expires_at = utcnow() + timedelta(hours=1)  # far less than half of 7 days
    await db_session.commit()

    response = await client.get("/api/me")
    assert response.status_code == 200
    assert any(c.startswith(SESSION_COOKIE) for c in response.headers.get_list("set-cookie"))
    await db_session.refresh(session)
    assert session.expires_at > utcnow() + timedelta(days=6)


async def test_fresh_session_is_not_rewritten_on_every_request(client: AsyncClient) -> None:
    await register(client)
    response = await client.get("/api/me")
    assert not response.headers.get_list("set-cookie")


async def test_deactivated_user_loses_access(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as alice:
        await register(alice)
        user = (await db_session.scalars(select(User))).one()
        user.is_active = False
        await db_session.commit()

        assert (await alice.get("/api/me")).status_code == 401
        response = await login(alice)
        assert response.status_code == 401
        assert response.json()["code"] == "account_disabled"


# ---------------------------------------------------------------------------
# Brute-force protection
# ---------------------------------------------------------------------------


async def test_login_is_rate_limited_after_repeated_failures(client: AsyncClient) -> None:
    await register(client)
    await logout(client)
    for _ in range(5):
        assert (await login(client, password="Mauvais2026")).status_code == 401

    blocked = await login(client)  # even the right password is refused for now
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == messages.TOO_MANY_LOGIN_ATTEMPTS
    assert int(blocked.headers["Retry-After"]) > 0
