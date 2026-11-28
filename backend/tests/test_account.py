"""Profile, password change, password reset and other-device logout."""

from __future__ import annotations

import re
from datetime import timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.email import MemoryMailer
from app.core.time import utcnow
from app.models.auth import PasswordResetToken
from tests.conftest import ClientFactory
from tests.helpers import PASSWORD, french_errors, login, logout, register

pytestmark = pytest.mark.anyio

NEW_PASSWORD = "Nouveau2027mot"


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


async def test_profile_partial_update_and_interest_normalisation(client: AsyncClient) -> None:
    await register(client)
    response = await client.patch(
        "/api/me",
        json={"level": "beginner", "interests": [" Python ", "python", "Données  ouvertes"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["interests"] == ["Python", "Données ouvertes"]
    assert body["level"] == "beginner"
    assert body["display_name"] == "Alice Martin"  # untouched

    cleared = await client.patch("/api/me", json={"level": None})
    assert cleared.json()["level"] is None
    assert cleared.json()["interests"] == ["Python", "Données ouvertes"]


async def test_profile_validation_messages(client: AsyncClient) -> None:
    await register(client)
    response = await client.patch(
        "/api/me",
        json={"display_name": None, "interests": ["x"] * 16, "level": "expert", "role": "admin"},
    )
    assert response.status_code == 422
    errors = french_errors(response)
    assert errors["display_name"] == messages.FIELD_NOT_NULLABLE
    assert errors["interests"] == "Au plus 15 éléments autorisés."
    assert errors["level"].startswith("Valeur non autorisée.")
    assert errors["role"] == "Ce champ n’est pas autorisé."  # no privilege escalation


# ---------------------------------------------------------------------------
# Password change
# ---------------------------------------------------------------------------


async def test_change_password_rules(client: AsyncClient) -> None:
    await register(client)
    wrong = await client.put(
        "/api/me/password", json={"current_password": "Mauvais2026", "new_password": NEW_PASSWORD}
    )
    assert wrong.status_code == 422
    assert wrong.json()["code"] == "wrong_password"

    same = await client.put(
        "/api/me/password", json={"current_password": PASSWORD, "new_password": PASSWORD}
    )
    assert same.json() == {"detail": messages.PASSWORD_SAME_AS_OLD, "code": "password_unchanged"}


async def test_change_password_keeps_this_browser_and_logs_out_others(
    client_factory: ClientFactory,
) -> None:
    async with client_factory() as laptop, client_factory() as phone:
        await register(laptop)
        await login(phone)
        assert (await phone.get("/api/me")).status_code == 200

        response = await laptop.put(
            "/api/me/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
        )
        assert response.status_code == 204
        assert (await laptop.get("/api/me")).status_code == 200
        assert (await phone.get("/api/me")).status_code == 401

        await logout(laptop)
        assert (await login(laptop, password=PASSWORD)).status_code == 401
        assert (await login(laptop, password=NEW_PASSWORD)).status_code == 200


async def test_logout_other_devices(client_factory: ClientFactory) -> None:
    async with client_factory() as laptop, client_factory() as phone:
        await register(laptop)
        await login(phone)
        assert (await laptop.delete("/api/me/sessions")).status_code == 204
        assert (await laptop.get("/api/me")).status_code == 200
        assert (await phone.get("/api/me")).status_code == 401


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------


def _token_from(email_text: str) -> str:
    match = re.search(r"/reinitialiser-mot-de-passe\?token=([\w-]+)", email_text)
    assert match, email_text
    return match.group(1)


async def test_reset_answers_identically_for_unknown_addresses(
    client: AsyncClient, mailer: MemoryMailer
) -> None:
    await register(client, "known@example.com")
    mailer.outbox.clear()

    known = await client.post("/api/auth/password-reset", json={"email": "known@example.com"})
    unknown = await client.post("/api/auth/password-reset", json={"email": "ghost@example.com"})

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json() == {"detail": messages.PASSWORD_RESET_REQUESTED}
    assert [email.to for email in mailer.outbox] == ["known@example.com"]


async def test_full_password_reset_flow(
    client_factory: ClientFactory, mailer: MemoryMailer, db_session: AsyncSession
) -> None:
    async with client_factory() as browser:
        await register(browser)
        mailer.outbox.clear()

        await browser.post("/api/auth/password-reset", json={"email": "alice@example.com"})
        (email,) = mailer.outbox
        assert email.subject == messages.EMAIL_SUBJECT_PASSWORD_RESET
        assert "valable 60 minutes" in email.text
        token = _token_from(email.text)
        assert token in email.html

        # The database only stores a digest of the token.
        stored = (await db_session.scalars(select(PasswordResetToken))).one()
        assert stored.token_hash != token and len(stored.token_hash) == 64

        confirm = await browser.post(
            "/api/auth/password-reset/confirm",
            json={"token": token, "new_password": NEW_PASSWORD},
        )
        assert confirm.status_code == 204
        # Every session was revoked, including this browser's.
        assert (await browser.get("/api/me")).status_code == 401
        assert (await login(browser, password=PASSWORD)).status_code == 401
        assert (await login(browser, password=NEW_PASSWORD)).status_code == 200

        reused = await browser.post(
            "/api/auth/password-reset/confirm",
            json={"token": token, "new_password": "Encore2028autre"},
        )
        assert reused.status_code == 400
        assert reused.json() == {
            "detail": messages.PASSWORD_RESET_INVALID,
            "code": "invalid_reset_token",
        }


async def test_reset_token_expires(
    client: AsyncClient, mailer: MemoryMailer, db_session: AsyncSession
) -> None:
    await register(client)
    await client.post("/api/auth/password-reset", json={"email": "alice@example.com"})
    token = _token_from(mailer.outbox[-1].text)

    stored = (await db_session.scalars(select(PasswordResetToken))).one()
    stored.expires_at = utcnow() - timedelta(minutes=1)
    await db_session.commit()

    response = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert response.json()["code"] == "invalid_reset_token"


async def test_new_reset_request_invalidates_the_previous_link(
    client: AsyncClient, mailer: MemoryMailer
) -> None:
    await register(client)
    await client.post("/api/auth/password-reset", json={"email": "alice@example.com"})
    first = _token_from(mailer.outbox[-1].text)
    await client.post("/api/auth/password-reset", json={"email": "alice@example.com"})
    second = _token_from(mailer.outbox[-1].text)

    old = await client.post(
        "/api/auth/password-reset/confirm", json={"token": first, "new_password": NEW_PASSWORD}
    )
    assert old.status_code == 400
    new = await client.post(
        "/api/auth/password-reset/confirm", json={"token": second, "new_password": NEW_PASSWORD}
    )
    assert new.status_code == 204


async def test_reset_requests_are_rate_limited(client: AsyncClient) -> None:
    for _ in range(3):
        response = await client.post("/api/auth/password-reset", json={"email": "x@example.com"})
        assert response.status_code == 202
    response = await client.post("/api/auth/password-reset", json={"email": "x@example.com"})
    assert response.status_code == 429
    assert response.json()["detail"] == messages.TOO_MANY_REQUESTS
