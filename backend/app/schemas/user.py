"""User-related request and response schemas.

Two response views exist on purpose:

* :class:`UserPrivate` is returned only to the user themselves (and admins);
* :class:`UserPublic` is safe to embed anywhere (course authors, comments).
  It carries no e-mail address.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core import messages
from app.models.user import LearnerLevel, UserRole

# ---------------------------------------------------------------------------
# Reusable field types
# ---------------------------------------------------------------------------


def _strip_not_blank(value: str) -> str:
    value = " ".join(value.split())  # trim and collapse inner whitespace
    if not value:
        raise ValueError(messages.DISPLAY_NAME_BLANK)
    return value


DisplayName = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_strip_not_blank)]


def _password_has_letter_and_digit(value: str) -> str:
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError(messages.PASSWORD_TOO_SIMPLE)
    return value


#: 10 characters minimum (NIST SP 800-63B recommends length over complexity
#: rules); 128 maximum, because hashing an unbounded string is a DoS vector.
NewPassword = Annotated[
    str, Field(min_length=10, max_length=128), AfterValidator(_password_has_letter_and_digit)
]


def normalize_interests(values: list[str]) -> list[str]:
    """Trim, reject empty or long entries, drop case-insensitive duplicates."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = " ".join(raw.split())
        if not 1 <= len(value) <= 50:
            raise ValueError(messages.INTEREST_INVALID)
        if value.casefold() not in seen:
            seen.add(value.casefold())
            cleaned.append(value)
    return cleaned


Interests = Annotated[list[str], Field(max_length=15), AfterValidator(normalize_interests)]


# ---------------------------------------------------------------------------
# Responses
# ---------------------------------------------------------------------------


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str


class UserPrivate(UserPublic):
    email: EmailStr
    role: UserRole
    level: LearnerLevel | None
    interests: list[str]
    created_at: datetime
    last_login_at: datetime | None


class UserAdminView(UserPrivate):
    is_active: bool
    updated_at: datetime


# ---------------------------------------------------------------------------
# Requests
# ---------------------------------------------------------------------------


class ProfileUpdate(BaseModel):
    """Partial update of one's own profile: omitted fields are left unchanged."""

    model_config = ConfigDict(extra="forbid")

    display_name: DisplayName | None = None
    level: LearnerLevel | None = None
    interests: Interests | None = None

    @field_validator("display_name", "interests")
    @classmethod
    def not_null(cls, value: object) -> object:
        # ``null`` would mean "erase": allowed for level only.
        if value is None:
            raise ValueError(messages.FIELD_NOT_NULLABLE)
        return value


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=128)
    new_password: NewPassword


class AdminUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole | None = None
    is_active: bool | None = None


class AccountDeletion(BaseModel):
    """The password, asked again before an irreversible action."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=128)
