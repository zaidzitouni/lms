"""User accounts and their learner profile."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import ARRAY, Boolean, DateTime, Enum, String, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class UserRole(StrEnum):
    """What a user may do. Values are stored as-is in the database."""

    LEARNER = "learner"
    INSTRUCTOR = "instructor"
    ADMIN = "admin"


class LearnerLevel(StrEnum):
    """Self-declared level, used by the rule-based recommenders."""

    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


def _enum_column(enum_type: type[StrEnum], name: str) -> Enum:
    """Store an enum as VARCHAR plus a CHECK constraint.

    A PostgreSQL native ENUM would need a migration with ``ALTER TYPE`` for
    every new value. A CHECK constraint gives the same guarantee and is
    simpler to evolve.
    """
    return Enum(
        enum_type,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    #: ``citext``: uniqueness and look-ups ignore letter case at the database level.
    email: Mapped[str] = mapped_column(CITEXT, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        _enum_column(UserRole, "user_role"),
        default=UserRole.LEARNER,
        server_default=UserRole.LEARNER.value,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )

    # Learner profile (feeds the recommenders).
    level: Mapped[LearnerLevel | None] = mapped_column(
        _enum_column(LearnerLevel, "learner_level"), nullable=True
    )
    interests: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), default=list, server_default=text("'{}'"), nullable=False
    )

    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    def __repr__(self) -> str:  # never include the password hash
        return f"<User {self.id} {self.role.value}>"
