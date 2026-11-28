"""User administration and role-based access control."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import create_admin
from app.core import messages
from app.models.user import UserRole
from tests.conftest import ClientFactory
from tests.helpers import PASSWORD, login, register, set_role

pytestmark = pytest.mark.anyio


async def _admin_client(client: AsyncClient, db: AsyncSession) -> dict[str, str]:
    admin = await register(client, "admin@example.com", display_name="Administratrice")
    await set_role(db, "admin@example.com", UserRole.ADMIN)
    return admin


async def test_admin_routes_require_admin_role(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as anonymous:
        assert (await anonymous.get("/api/admin/users")).status_code == 401

    async with client_factory() as learner:
        await register(learner)
        response = await learner.get("/api/admin/users")
        assert response.status_code == 403
        assert response.json() == {"detail": messages.FORBIDDEN, "code": "forbidden"}

        # Instructors are staff, but user administration is for admins only.
        await set_role(db_session, "alice@example.com", UserRole.INSTRUCTOR)
        assert (await learner.get("/api/admin/users")).status_code == 403


async def test_list_search_filter_and_paginate(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as admin:
        await _admin_client(admin, db_session)
        for i, name in enumerate(["Hélène Durand", "Marc Petit", "Inès Leroy"]):
            async with client_factory() as other:
                await register(other, f"user{i}@example.com", display_name=name)

        page = (await admin.get("/api/admin/users", params={"limit": 2})).json()
        assert page["total"] == 4 and len(page["items"]) == 2 and page["limit"] == 2

        accent_free = (await admin.get("/api/admin/users", params={"q": "helene"})).json()
        assert [u["display_name"] for u in accent_free["items"]] == ["Hélène Durand"]

        admins = (await admin.get("/api/admin/users", params={"role": "admin"})).json()
        assert [u["email"] for u in admins["items"]] == ["admin@example.com"]


async def test_promote_and_deactivate(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as admin, client_factory() as learner:
        await _admin_client(admin, db_session)
        target = await register(learner, "bob@example.com", display_name="Bob")

        promoted = await admin.patch(
            f"/api/admin/users/{target['id']}", json={"role": "instructor"}
        )
        assert promoted.status_code == 200 and promoted.json()["role"] == "instructor"

        await admin.patch(f"/api/admin/users/{target['id']}", json={"is_active": False})
        assert (await learner.get("/api/me")).status_code == 401  # revoked immediately


async def test_admins_cannot_lock_themselves_out(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    me = await _admin_client(client, db_session)
    role = await client.patch(f"/api/admin/users/{me['id']}", json={"role": "learner"})
    assert role.status_code == 409 and role.json()["detail"] == messages.CANNOT_CHANGE_OWN_ROLE

    active = await client.patch(f"/api/admin/users/{me['id']}", json={"is_active": False})
    assert active.status_code == 409 and active.json()["code"] == "own_account"


async def test_unknown_and_malformed_ids(client: AsyncClient, db_session: AsyncSession) -> None:
    await _admin_client(client, db_session)
    missing = await client.get(f"/api/admin/users/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["detail"] == messages.USER_NOT_FOUND

    malformed = await client.get("/api/admin/users/not-a-uuid")
    assert malformed.status_code == 422
    assert malformed.json()["errors"][0]["message"] == "L’identifiant (UUID) est invalide."


async def test_create_admin_command(client: AsyncClient, db_session: AsyncSession) -> None:
    def password() -> str:
        return PASSWORD

    def must_not_be_asked() -> str:
        raise AssertionError("no password needed to promote an existing account")

    report = await create_admin(
        db_session, email="root@example.com", name="Admin", get_password=password
    )
    assert "created" in report
    assert "unchanged" in await create_admin(
        db_session, email="root@example.com", name="Admin", get_password=must_not_be_asked
    )
    assert (await login(client, "root@example.com")).json()["role"] == "admin"

    await register(client, "promote@example.com")
    assert "promoted" in await create_admin(
        db_session, email="promote@example.com", name="x", get_password=must_not_be_asked
    )
