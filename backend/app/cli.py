"""Administrative command-line tasks.

Usage (from ``backend/``)::

    uv run python -m app.cli create-admin
    uv run python -m app.cli create-admin --email admin@exemple.fr --name "Équipe pédagogique"

The e-mail and password default to ``ADMIN_EMAIL`` and ``ADMIN_PASSWORD``
from ``.env``. When no password is configured, it is asked interactively,
so it never appears in the shell history.

Creating the first administrator is an explicit command, not something the
API does at start-up (as the original project did): starting a server should
never silently grant privileges.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from collections.abc import Callable

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import Database
from app.core.errors import AppError
from app.models.user import UserRole
from app.schemas.user import NewPassword
from app.services import users


async def create_admin(
    db: AsyncSession, *, email: str, name: str, get_password: Callable[[], str]
) -> str:
    """Create the administrator, or promote the existing account. Returns a report.

    ``get_password`` is only called when a new account must be created, so
    promoting an existing user never asks for a password.
    """
    existing = await users.get_by_email(db, email)
    if existing is not None:
        if existing.role is UserRole.ADMIN and existing.is_active:
            return f"{email} is already an active administrator (unchanged)."
        existing.role = UserRole.ADMIN
        existing.is_active = True
        await db.commit()
        return f"{email} promoted to administrator (password unchanged)."

    password = get_password()
    users.ensure_password_allowed(email, password)
    await users.create_user(
        db, email=email, password=password, display_name=name, role=UserRole.ADMIN
    )
    return f"Administrator {email} created."


class PasswordRejected(Exception):
    pass


def _password_source(settings: Settings) -> Callable[[], str]:
    """ADMIN_PASSWORD if configured, else an interactive prompt (not echoed)."""

    def read() -> str:
        configured = settings.admin_password.get_secret_value() if settings.admin_password else ""
        # An empty ADMIN_PASSWORD= line in .env means "ask me".
        password = configured or getpass.getpass("Password for the new administrator: ")
        try:
            TypeAdapter(NewPassword).validate_python(password)
        except ValidationError:
            raise PasswordRejected from None
        return password

    return read


async def _run_create_admin(settings: Settings, *, email: str, name: str) -> str:
    database = Database(settings)
    try:
        async with database.session_factory() as db:
            return await create_admin(
                db, email=email, name=name, get_password=_password_source(settings)
            )
    finally:
        await database.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create or promote an administrator")
    admin.add_argument("--email", help="defaults to ADMIN_EMAIL")
    admin.add_argument("--name", help="display name, defaults to ADMIN_DISPLAY_NAME")
    args = parser.parse_args(argv)

    settings = get_settings()
    email = (args.email or settings.admin_email or "").strip().lower()
    if not email:
        parser.error("no e-mail: pass --email or set ADMIN_EMAIL in .env")
    name = args.name or settings.admin_display_name
    try:
        report = asyncio.run(_run_create_admin(settings, email=email, name=name))
    except PasswordRejected:
        print("Password rejected: at least 10 characters, with a letter and a digit.")
        return 1
    except AppError as error:  # e.g. the password contains the e-mail address
        print(f"Refused: {error.message}")
        return 1
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
