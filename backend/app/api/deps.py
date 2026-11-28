"""Reusable FastAPI dependencies.

Routes declare what they need with these ``Annotated`` aliases instead of
building it themselves:

.. code-block:: python

    @router.patch("/me")
    async def update_me(user: CurrentUser, db: DbSession) -> UserPrivate: ...

    @router.get("/admin/users")
    async def list_users(admin: AdminUser, db: DbSession) -> Page[UserAdminView]: ...

Authorisation is therefore declared once per route, in its signature, and
implemented once, here. Tests replace any dependency through
``app.dependency_overrides``.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response, Security
from fastapi.security import APIKeyCookie
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.cookies import SESSION_COOKIE, set_session_cookie
from app.core import messages
from app.core.config import Settings, get_settings
from app.core.database import Database
from app.core.email import Mailer
from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.rate_limit import SlidingWindowLimiter
from app.core.storage import Storage
from app.models.auth import AuthSession
from app.models.user import User, UserRole
from app.services import sessions

# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Provide one database session per request, closed when it finishes."""
    database: Database = request.app.state.database
    async with database.session_factory() as session:
        yield session


def get_mailer(request: Request) -> Mailer:
    mailer: Mailer = request.app.state.mailer
    return mailer


def get_storage(request: Request) -> Storage:
    storage: Storage = request.app.state.storage
    return storage


@dataclass(frozen=True)
class Limiters:
    """Rate limiters owned by the application (one set per process)."""

    login: SlidingWindowLimiter
    password_reset: SlidingWindowLimiter


def get_limiters(request: Request) -> Limiters:
    limiters: Limiters = request.app.state.limiters
    return limiters


def client_ip(request: Request) -> str:
    """Best-effort client address (behind a proxy, Uvicorn's --proxy-headers sets it)."""
    return request.client.host if request.client else "unknown"


DbSession = Annotated[AsyncSession, Depends(get_db)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
MailerDep = Annotated[Mailer, Depends(get_mailer)]
StorageDep = Annotated[Storage, Depends(get_storage)]
LimitersDep = Annotated[Limiters, Depends(get_limiters)]

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

#: Declared as a security scheme so /api/docs documents the session cookie.
session_cookie = APIKeyCookie(
    name=SESSION_COOKIE,
    scheme_name="Session",
    description="Cookie HttpOnly posé par POST /api/auth/login.",
    auto_error=False,
)


@dataclass(frozen=True)
class AuthContext:
    user: User
    session: AuthSession


async def get_auth_context(
    response: Response,
    db: DbSession,
    settings: SettingsDep,
    token: Annotated[str | None, Security(session_cookie)],
) -> AuthContext:
    """Resolve the session cookie into the current user, or answer 401."""
    if not token:
        raise AuthenticationError()
    resolved = await sessions.resolve(db, token, settings)
    if resolved is None:
        raise AuthenticationError(messages.SESSION_EXPIRED, code="session_expired")
    if resolved.renewed:
        # Headers set on the injected Response are merged into the final one.
        set_session_cookie(response, token, resolved.session.expires_at, settings)
    return AuthContext(user=resolved.user, session=resolved.session)


CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]


async def get_current_user(auth: CurrentAuth) -> User:
    return auth.user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_optional_user(
    db: DbSession,
    settings: SettingsDep,
    token: Annotated[str | None, Security(session_cookie)],
) -> User | None:
    """The logged-in user if any, else ``None`` (for public pages).

    An invalid or expired cookie simply means "anonymous" here; it never
    turns a public page into a 401.
    """
    if not token:
        return None
    resolved = await sessions.resolve(db, token, settings)
    return resolved.user if resolved else None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def require_roles(*roles: UserRole) -> Callable[[User], Awaitable[User]]:
    """Dependency factory: the current user must have one of ``roles``.

    Answers 401 when nobody is logged in, 403 when the role is insufficient.
    """
    allowed = frozenset(roles)

    async def dependency(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise PermissionDeniedError()
        return user

    return dependency


AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]
StaffUser = Annotated[User, Depends(require_roles(UserRole.INSTRUCTOR, UserRole.ADMIN))]
