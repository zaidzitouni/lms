"""The current user's own account: profile, password, sessions, data rights."""

from __future__ import annotations

from fastapi import APIRouter, Response, status
from fastapi.responses import JSONResponse

from app.api.cookies import clear_session_cookie, set_csrf_cookie
from app.api.deps import CurrentAuth, CurrentUser, DbSession, SettingsDep
from app.api.responses import error_responses
from app.core.security import generate_token
from app.schemas.course import CourseSummary, MyCourse
from app.schemas.user import AccountDeletion, PasswordChange, ProfileUpdate, UserPrivate
from app.services import activity, learning, privacy, sessions, users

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


@router.get("/favorites", summary="My favourite courses")
async def my_favorites(user: CurrentUser, db: DbSession) -> list[CourseSummary]:
    return await activity.favorite_courses(db, user)


@router.get("/export", summary="Download all my data (JSON)")
async def export_my_data(user: CurrentUser, db: DbSession) -> JSONResponse:
    data = await privacy.export_personal_data(db, user)
    return JSONResponse(
        data,
        headers={"Content-Disposition": 'attachment; filename="mes-donnees.json"'},
    )


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete my account",
    responses=error_responses(409, 422),
)
async def delete_my_account(
    data: AccountDeletion,
    response: Response,
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
) -> None:
    await privacy.delete_account(db, user, password=data.password)
    clear_session_cookie(response, settings)
    set_csrf_cookie(response, generate_token(), settings)
