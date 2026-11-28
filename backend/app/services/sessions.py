"""Server-side login sessions.

Life cycle of a session:

1. **Creation** (login, registration): a random token is generated; the
   browser receives it in an HttpOnly cookie, the database stores its hash.
2. **Resolution** (each authenticated request): the cookie's token is hashed
   and looked up. Expired sessions and inactive users are rejected.
3. **Sliding renewal**: when less than half of the lifetime remains, the
   expiry is pushed back, so an active user is not logged out mid-course,
   while an abandoned session still dies after one lifetime of inactivity.
4. **Revocation** (logout, password change, deactivation): the row is
   deleted and the token becomes worthless immediately.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import generate_token, hash_token
from app.core.time import utcnow
from app.models.auth import AuthSession
from app.models.user import User

#: Avoid one UPDATE per request: ``last_seen_at`` is refreshed at most this often.
LAST_SEEN_RESOLUTION = timedelta(minutes=5)


@dataclass(frozen=True)
class NewSession:
    token: str  # the only copy of the secret: goes into the cookie
    session: AuthSession


@dataclass(frozen=True)
class ResolvedSession:
    user: User
    session: AuthSession
    renewed: bool  # the expiry moved: the cookie must be re-sent


async def create(
    db: AsyncSession,
    user: User,
    settings: Settings,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> NewSession:
    now = utcnow()
    token = generate_token()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=now + timedelta(hours=settings.session_lifetime_hours),
        last_seen_at=now,
        user_agent=(user_agent or "")[:255] or None,
        ip_address=ip_address,
    )
    user.last_login_at = now
    db.add(session)
    await db.commit()
    return NewSession(token=token, session=session)


async def resolve(db: AsyncSession, token: str, settings: Settings) -> ResolvedSession | None:
    """Return the session's user, or ``None`` if the token is not valid now."""
    row = (
        await db.execute(
            select(AuthSession, User)
            .join(User, User.id == AuthSession.user_id)
            .where(AuthSession.token_hash == hash_token(token))
        )
    ).one_or_none()
    if row is None:
        return None
    session, user = row  # a Row unpacks like a tuple

    now = utcnow()
    if session.expires_at <= now or not user.is_active:
        await db.delete(session)
        await db.commit()
        return None

    lifetime = timedelta(hours=settings.session_lifetime_hours)
    renewed = session.expires_at - now < lifetime / 2
    if renewed:
        session.expires_at = now + lifetime
    if renewed or now - session.last_seen_at > LAST_SEEN_RESOLUTION:
        session.last_seen_at = now
        await db.commit()
    return ResolvedSession(user=user, session=session, renewed=renewed)


async def revoke(db: AsyncSession, token: str) -> None:
    """Delete the session identified by ``token`` (unknown tokens are ignored)."""
    await db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    await db.commit()


async def revoke_all(
    db: AsyncSession, user_id: uuid.UUID, *, except_session_id: uuid.UUID | None = None
) -> None:
    """Delete every session of a user, optionally keeping the current one.

    Does not commit: callers include it in their own unit of work.
    """
    statement = delete(AuthSession).where(AuthSession.user_id == user_id)
    if except_session_id is not None:
        statement = statement.where(AuthSession.id != except_session_id)
    await db.execute(statement)
