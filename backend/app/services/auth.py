"""Authentication and account recovery rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.config import Settings
from app.core.errors import AppError, AuthenticationError
from app.core.security import generate_token, hash_password, hash_token, verify_password
from app.core.time import utcnow
from app.models.auth import PasswordResetToken
from app.models.user import User
from app.services import sessions, users


async def authenticate(db: AsyncSession, email: str, password: str) -> User | None:
    """Return the user when the credentials are valid, else ``None``.

    The function does the same amount of work whether or not the e-mail
    exists (see :func:`app.core.security.verify_password`), and it returns
    the same ``None`` for "unknown e-mail" and "wrong password", so neither
    the timing nor the response reveals which accounts exist.

    A *disabled* account is only reported after a correct password, so the
    information is given to the account owner, not to a guesser.
    """
    user = await users.get_by_email(db, email)
    check = verify_password(password, user.password_hash if user else None)
    if user is None or not check.valid:
        return None
    if not user.is_active:
        raise AuthenticationError(messages.ACCOUNT_DISABLED, code="account_disabled")
    if check.upgraded_hash is not None:
        # Hashing parameters were strengthened since this hash was made.
        user.password_hash = check.upgraded_hash
        await db.commit()
    return user


# ---------------------------------------------------------------------------
# Password reset
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ResetRequest:
    user: User
    token: str  # sent by e-mail, never stored


async def request_password_reset(
    db: AsyncSession, email: str, settings: Settings
) -> ResetRequest | None:
    """Create a reset token for an active account, or do nothing.

    The caller answers the same way in both cases, so the endpoint cannot be
    used to discover which e-mail addresses are registered. Earlier unused
    tokens of the user are invalidated: only the most recent e-mail works.
    """
    user = await users.get_by_email(db, email)
    if user is None or not user.is_active:
        return None
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    token = generate_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(minutes=settings.password_reset_lifetime_minutes),
        )
    )
    await db.commit()
    return ResetRequest(user=user, token=token)


def _invalid_token() -> AppError:
    return AppError(messages.PASSWORD_RESET_INVALID, code="invalid_reset_token")


async def complete_password_reset(db: AsyncSession, token: str, new_password: str) -> User:
    """Set a new password from a valid token, then revoke every session.

    The token is single-use. Logging out every browser ensures that an
    attacker who knew the old password loses access. The user is not logged
    in automatically: they sign in with the new password, which confirms it.
    """
    row = (
        await db.execute(
            select(PasswordResetToken, User)
            .join(User, User.id == PasswordResetToken.user_id)
            .where(PasswordResetToken.token_hash == hash_token(token))
            .with_for_update(of=PasswordResetToken)  # two clicks: one wins
        )
    ).one_or_none()
    if row is None:
        raise _invalid_token()
    reset, user = row
    if reset.used_at is not None or reset.expires_at <= utcnow() or not user.is_active:
        raise _invalid_token()

    users.ensure_password_allowed(user.email, new_password)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    reset.used_at = utcnow()
    await sessions.revoke_all(db, user.id)
    await db.commit()
    return user
