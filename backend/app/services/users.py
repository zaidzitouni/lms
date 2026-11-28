"""Business rules for user accounts and profiles.

Services receive an ``AsyncSession`` and commit when their unit of work is
complete. They raise :mod:`app.core.errors` exceptions and know nothing
about HTTP, cookies or JSON.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.core.security import hash_password, verify_password
from app.core.time import utcnow
from app.models.user import User, UserRole
from app.schemas.auth import password_contains_email
from app.schemas.user import AdminUserUpdate, ProfileUpdate
from app.services import sessions
from app.services.text import like_pattern


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    # ``email`` is CITEXT, so this comparison already ignores letter case.
    return await db.scalar(select(User).where(User.email == email.strip()))


async def get_by_id(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError(messages.USER_NOT_FOUND)
    return user


def ensure_password_allowed(
    user_email: str, new_password: str, current_hash: str | None = None
) -> None:
    """Rules that need account context, on top of the schema's length rules."""
    if password_contains_email(new_password, user_email):
        raise InvalidInputError(messages.PASSWORD_CONTAINS_EMAIL, code="password_contains_email")
    if current_hash is not None and verify_password(new_password, current_hash).valid:
        raise InvalidInputError(messages.PASSWORD_SAME_AS_OLD, code="password_unchanged")


async def create_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str,
    role: UserRole = UserRole.LEARNER,
) -> User:
    """Create an account; raises :class:`ConflictError` if the e-mail is taken."""
    email = email.strip().lower()
    if await get_by_email(db, email) is not None:
        raise ConflictError(messages.EMAIL_ALREADY_REGISTERED, code="email_taken")
    user = User(
        email=email,
        password_hash=hash_password(password),
        display_name=display_name,
        role=role,
        password_changed_at=utcnow(),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        # Two simultaneous registrations: the unique index decides.
        await db.rollback()
        raise ConflictError(messages.EMAIL_ALREADY_REGISTERED, code="email_taken") from None
    return user


async def update_profile(db: AsyncSession, user: User, changes: ProfileUpdate) -> User:
    """Apply only the fields the client actually sent."""
    for field, value in changes.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return user


async def change_password(
    db: AsyncSession,
    user: User,
    *,
    current_password: str,
    new_password: str,
    keep_session_id: uuid.UUID,
) -> None:
    """Change the password and log out every *other* browser of this user."""
    if not verify_password(current_password, user.password_hash).valid:
        raise InvalidInputError(messages.CURRENT_PASSWORD_INVALID, code="wrong_password")
    ensure_password_allowed(user.email, new_password, user.password_hash)
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    await sessions.revoke_all(db, user.id, except_session_id=keep_session_id)
    await db.commit()


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------


async def list_users(
    db: AsyncSession,
    *,
    offset: int,
    limit: int,
    search: str | None = None,
    role: UserRole | None = None,
) -> tuple[Sequence[User], int]:
    """Return one page of users and the total number of matches."""
    conditions = []
    if search:
        pattern = like_pattern(search)
        # lms_unaccent(): "helene" matches "Hélène" (see migrations 0001 and 0003).
        conditions.append(
            or_(
                User.email.ilike(pattern, escape="\\"),
                func.lms_unaccent(User.display_name).ilike(func.lms_unaccent(pattern), escape="\\"),
            )
        )
    if role is not None:
        conditions.append(User.role == role)

    total = await db.scalar(select(func.count()).select_from(User).where(*conditions))
    rows = await db.scalars(
        select(User)
        .where(*conditions)
        .order_by(User.created_at, User.id)
        .offset(offset)
        .limit(limit)
    )
    return rows.all(), total or 0


async def admin_update(
    db: AsyncSession, *, actor: User, user_id: uuid.UUID, changes: AdminUserUpdate
) -> User:
    """Change a user's role or activation; admins cannot lock themselves out."""
    target = await get_by_id(db, user_id)
    data = changes.model_dump(exclude_unset=True)
    if target.id == actor.id:
        if "role" in data and data["role"] != actor.role:
            raise ConflictError(messages.CANNOT_CHANGE_OWN_ROLE, code="own_role")
        if data.get("is_active") is False:
            raise ConflictError(messages.CANNOT_DEACTIVATE_SELF, code="own_account")
    for field, value in data.items():
        setattr(target, field, value)
    if data.get("is_active") is False:
        await sessions.revoke_all(db, target.id)  # takes effect immediately
    await db.commit()
    await db.refresh(target)
    return target
