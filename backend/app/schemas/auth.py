"""Authentication request and response schemas."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, EmailStr, Field, ValidationInfo, field_validator

from app.core import messages
from app.schemas.user import DisplayName, NewPassword


def password_contains_email(password: str, email: str) -> bool:
    """True when the password contains the e-mail's local part (e.g. "alice")."""
    local_part = email.split("@", 1)[0].casefold()
    return len(local_part) >= 4 and local_part in password.casefold()


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    display_name: DisplayName
    password: NewPassword  # declared after email so the validator can see it

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("password")
    @classmethod
    def not_based_on_email(cls, value: str, info: ValidationInfo) -> str:
        email = info.data.get("email")
        if email and password_contains_email(value, email):
            raise ValueError(messages.PASSWORD_CONTAINS_EMAIL)
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)
    # No strength rules on login: only on choosing a password.
    password: str = Field(min_length=1, max_length=128)


class PasswordResetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=254)


class PasswordResetConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=20, max_length=100)
    new_password: NewPassword


class CsrfTokenResponse(BaseModel):
    csrf_token: str


class MessageResponse(BaseModel):
    """A French confirmation message to display as is."""

    detail: str
