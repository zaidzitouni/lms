"""User administration (administrators only)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import AdminUser, DbSession, require_roles
from app.api.responses import error_responses
from app.models.user import UserRole
from app.schemas.common import Limit, Offset, Page
from app.schemas.user import AdminUserUpdate, UserAdminView
from app.services import users

router = APIRouter(
    prefix="/admin/users",
    tags=["admin"],
    # Router-level guard: every route below requires the admin role, even if
    # a future route forgets to ask for it in its own signature.
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
    responses=error_responses(401, 403),
)


@router.get("", summary="List users")
async def list_users(
    db: DbSession,
    offset: Offset = 0,
    limit: Limit = 20,
    q: Annotated[
        str | None, Query(max_length=100, description="Recherche dans l’e-mail et le nom.")
    ] = None,
    role: UserRole | None = None,
) -> Page[UserAdminView]:
    rows, total = await users.list_users(db, offset=offset, limit=limit, search=q, role=role)
    return Page[UserAdminView](
        items=[UserAdminView.model_validate(row) for row in rows],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get("/{user_id}", summary="Get a user", responses=error_responses(404))
async def get_user(user_id: uuid.UUID, db: DbSession) -> UserAdminView:
    return UserAdminView.model_validate(await users.get_by_id(db, user_id))


@router.patch(
    "/{user_id}", summary="Change role or activation", responses=error_responses(404, 409, 422)
)
async def update_user(
    user_id: uuid.UUID, changes: AdminUserUpdate, admin: AdminUser, db: DbSession
) -> UserAdminView:
    updated = await users.admin_update(db, actor=admin, user_id=user_id, changes=changes)
    return UserAdminView.model_validate(updated)
