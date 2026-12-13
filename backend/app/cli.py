"""Administrative command-line tasks.

Usage (from ``backend/``)::

    uv run python -m app.cli create-admin
    uv run python -m app.cli create-admin --email admin@exemple.fr --name "Équipe pédagogique"
    uv run python -m app.cli seed-demo
    uv run python -m app.cli cleanup-media
    uv run python -m app.cli purge-events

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
import secrets
import sys
from collections.abc import Callable

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import Database
from app.core.errors import AppError
from app.core.storage import S3Storage, StorageError
from app.demo_content import COURSES
from app.models.course import Course, CourseStatus, LessonKind
from app.models.user import UserRole
from app.schemas.course import CourseCreate, LessonCreate, ModuleCreate
from app.schemas.user import NewPassword
from app.services import analytics, media, studio, users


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


DEMO_INSTRUCTOR_EMAIL = "formatrice.demo@example.com"


async def seed_demo(db: AsyncSession) -> list[str]:
    """Create the demonstration instructor and catalogue. Idempotent.

    Courses are built through the studio service, exactly as an instructor
    would through the API, so the demo data obeys every business rule
    (slugs, search document, publication checks).
    """
    report: list[str] = []
    instructor = await users.get_by_email(db, DEMO_INSTRUCTOR_EMAIL)
    if instructor is None:
        instructor = await users.create_user(
            db,
            email=DEMO_INSTRUCTOR_EMAIL,
            # Random and never shown: use "forgot password" to sign in as her.
            password=secrets.token_urlsafe(24) + "9a",
            display_name="Claire Dubois",
            role=UserRole.INSTRUCTOR,
        )
        report.append(f"Instructor {DEMO_INSTRUCTOR_EMAIL} created.")

    for demo in COURSES:
        if await db.scalar(select(Course.id).where(Course.title == demo.title)) is not None:
            report.append(f"Skipped (exists): {demo.title}")
            continue
        course = await studio.create_course(
            db,
            instructor,
            CourseCreate(
                title=demo.title,
                summary=demo.summary,
                description=demo.description,
                topic=demo.topic,
                level=demo.level,
                tags=list(demo.tags),
            ),
        )
        for demo_module in demo.modules:
            tree = await studio.add_module(
                db, instructor, course.id, ModuleCreate(title=demo_module.title)
            )
            module_id = tree.modules[-1].id
            for demo_lesson in demo_module.lessons:
                await studio.add_lesson(
                    db,
                    instructor,
                    module_id,
                    LessonCreate(
                        title=demo_lesson.title,
                        kind=LessonKind.TEXT,
                        body=demo_lesson.body,
                        estimated_minutes=demo_lesson.minutes,
                    ),
                )
        if demo.publish:
            await studio.change_status(db, instructor, course.id, CourseStatus.PUBLISHED)
        report.append(f"Created ({'published' if demo.publish else 'draft'}): {demo.title}")
    return report


async def _run_seed(settings: Settings) -> list[str]:
    database = Database(settings)
    try:
        async with database.session_factory() as db:
            return await seed_demo(db)
    finally:
        await database.dispose()


async def _run_cleanup(settings: Settings) -> media.CleanupReport:
    database = Database(settings)
    try:
        async with database.session_factory() as db:
            return await media.cleanup(db, S3Storage(settings), settings)
    finally:
        await database.dispose()


async def _run_purge(settings: Settings) -> int:
    database = Database(settings)
    try:
        async with database.session_factory() as db:
            return await analytics.purge_events(db, settings)
    finally:
        await database.dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create or promote an administrator")
    admin.add_argument("--email", help="defaults to ADMIN_EMAIL")
    admin.add_argument("--name", help="display name, defaults to ADMIN_DISPLAY_NAME")
    commands.add_parser("seed-demo", help="create the French demonstration catalogue")
    commands.add_parser("cleanup-media", help="remove expired uploads and orphan objects")
    commands.add_parser("purge-events", help="delete events older than EVENT_RETENTION_DAYS")
    args = parser.parse_args(argv)

    settings = get_settings()
    if args.command == "purge-events":
        removed = asyncio.run(_run_purge(settings))
        print(f"Events older than {settings.event_retention_days} days deleted: {removed}")
        return 0
    if args.command == "cleanup-media":
        try:
            result = asyncio.run(_run_cleanup(settings))
        except StorageError as error:
            print(f"Storage unreachable: {error}")
            return 1
        print(
            f"Expired uploads: {result.expired_uploads}, "
            f"old rejected records removed: {result.rejected_rows_removed}, "
            f"orphan objects deleted: {result.orphan_objects_removed}"
        )
        return 0
    if args.command == "seed-demo":
        for line in asyncio.run(_run_seed(settings)):
            print(line)
        return 0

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
