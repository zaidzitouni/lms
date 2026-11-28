"""The current user's own account: profile, password, sessions."""

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import CurrentAuth, CurrentUser, DbSession
from app.api.responses import error_responses
from app.schemas.course import MyCourse
from app.schemas.user import PasswordChange, ProfileUpdate, UserPrivate
from app.services import learning, sessions, users

router = APIRouter(prefix="/me", tags=["me"], responses=error_responses(401))


@router.get("", summary="Current user")
async def read_me(user: CurrentUser) -> UserPrivate:
    return UserPrivate.model_validate(user)


@router.patch("", summary="Update my profile", responses=error_responses(403, 422))
async def update_me(changes: ProfileUpdate, user: CurrentUser, db: DbSession) -> UserPrivate:
    updated = await users.update_profile(db, user, changes)
    return UserPrivate.model_validate(updated)


@router.put(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change my password",
    responses=error_responses(403, 422),
)
async def change_my_password(data: PasswordChange, auth: CurrentAuth, db: DbSession) -> None:
    """The current browser stays logged in; every other one is logged out."""
    await users.change_password(
        db,
        auth.user,
        current_password=data.current_password,
        new_password=data.new_password,
        keep_session_id=auth.session.id,
    )


@router.delete(
    "/sessions",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log out of every other device",
    responses=error_responses(403),
)
async def logout_other_sessions(auth: CurrentAuth, db: DbSession) -> None:
    await sessions.revoke_all(db, auth.user.id, except_session_id=auth.session.id)
    await db.commit()


@router.get("/courses", summary="My enrolled courses with progress")
async def my_courses(user: CurrentUser, db: DbSession) -> list[MyCourse]:
    return await learning.my_courses(db, user)
