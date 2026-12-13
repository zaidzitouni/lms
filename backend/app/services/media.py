"""Video and PDF files of lessons: upload, verification, playback, cleanup.

The file never passes through the API::

    browser ──1. "I want to upload cours.pdf (2 Mo)"──> API
    browser <──2. upload form signed for one key, one type, one size── API
    browser ──3. multipart POST of the file──────────────> MinIO
    browser ──4. "finished"────────────────────────────> API
                                API ──5. HEAD + range reads──> MinIO
    browser <──6. lesson updated, or a French reason for refusal── API

Step 3 is the heavy transfer; it goes straight to the object store, so a
one-gigabyte video neither occupies an API worker nor fills its memory.
Step 5 trusts nothing the browser said: it checks the stored size and the
file's actual content before the lesson points to it.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import NoReturn

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import messages
from app.core.config import Settings
from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.core.storage import Storage, delete_quietly
from app.core.time import utcnow
from app.models.activity import EventType
from app.models.course import CourseStatus, LessonKind
from app.models.media import MediaAsset, MediaStatus
from app.models.user import User
from app.schemas.course import StudioCourse
from app.schemas.media import MediaLink, UploadRequest, UploadTicket
from app.services import events, learning, studio
from app.services.media_formats import InvalidMediaError, MediaFacts, inspect_mp4, inspect_pdf

logger = logging.getLogger(__name__)

#: Objects of lesson files live under this prefix (and nothing else does).
KEY_PREFIX = "lessons/"


@dataclass(frozen=True)
class MediaRule:
    content_type: str
    extensions: tuple[str, ...]
    wrong_type_message: str


RULES: dict[LessonKind, MediaRule] = {
    LessonKind.VIDEO: MediaRule("video/mp4", (".mp4", ".m4v"), messages.MEDIA_VIDEO_ONLY),
    LessonKind.DOCUMENT: MediaRule("application/pdf", (".pdf",), messages.MEDIA_PDF_ONLY),
}


def max_bytes(kind: LessonKind, settings: Settings) -> int:
    megabytes = (
        settings.media_max_video_mb if kind is LessonKind.VIDEO else settings.media_max_document_mb
    )
    return megabytes * 1024 * 1024


def format_size(size_bytes: int) -> str:
    """French size label: "1 Go", "50 Mo", "1,5 Go"."""
    megabytes = size_bytes / (1024 * 1024)
    if megabytes >= 1024:
        value, unit = megabytes / 1024, "Go"
    else:
        value, unit = megabytes, "Mo"
    text = f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{text} {unit}"


# ---------------------------------------------------------------------------
# 1-2. Upload ticket
# ---------------------------------------------------------------------------


async def request_upload(
    db: AsyncSession,
    storage: Storage,
    settings: Settings,
    user: User,
    lesson_id: uuid.UUID,
    data: UploadRequest,
) -> UploadTicket:
    _module, lesson, _course = await studio.editable_lesson(db, user, lesson_id)
    rule = RULES.get(lesson.kind)
    if rule is None:
        raise InvalidInputError(messages.MEDIA_TEXT_LESSON, code="media_not_allowed")
    if data.content_type != rule.content_type or not data.filename.lower().endswith(
        rule.extensions
    ):
        raise InvalidInputError(rule.wrong_type_message, code="media_type")
    limit = max_bytes(lesson.kind, settings)
    if data.size_bytes > limit:
        raise InvalidInputError(
            messages.MEDIA_TOO_LARGE.format(limit=format_size(limit)), code="media_too_large"
        )

    asset_id = uuid.uuid4()
    asset = MediaAsset(
        id=asset_id,
        lesson_id=lesson.id,
        uploaded_by_id=user.id,
        object_key=f"{KEY_PREFIX}{lesson.id}/{asset_id}{rule.extensions[0]}",
        content_type=rule.content_type,
        original_filename=data.filename,
        size_bytes=data.size_bytes,
        status=MediaStatus.PENDING,
    )
    db.add(asset)
    await db.commit()

    lifetime = settings.media_upload_url_minutes * 60
    form = storage.presign_upload(
        asset.object_key,
        content_type=asset.content_type,
        size=asset.size_bytes,
        expires_seconds=lifetime,
    )
    return UploadTicket(
        asset_id=asset.id,
        upload_url=form.url,
        fields=form.fields,
        expires_at=utcnow() + timedelta(seconds=lifetime),
    )


# ---------------------------------------------------------------------------
# 4-6. Completion and verification
# ---------------------------------------------------------------------------


async def complete_upload(
    db: AsyncSession, storage: Storage, settings: Settings, user: User, asset_id: uuid.UUID
) -> StudioCourse:
    asset = await db.get(MediaAsset, asset_id)
    if asset is None:
        raise NotFoundError(messages.MEDIA_NOT_FOUND)
    _module, lesson, course = await studio.editable_lesson(db, user, asset.lesson_id)

    if asset.status is MediaStatus.READY:
        return await studio.get_course(db, user, course.id)  # idempotent retry
    if asset.status is MediaStatus.REJECTED:
        raise ConflictError(messages.MEDIA_ALREADY_REJECTED, code="media_rejected")

    stored = await storage.head(asset.object_key)
    if stored is None:
        if _upload_expired(asset, settings):
            await _reject(db, storage, asset, messages.MEDIA_UPLOAD_EXPIRED)
        # Not an error of the file: the browser may simply be early.
        raise ConflictError(messages.MEDIA_NOT_RECEIVED, code="media_not_received")
    if stored.size != asset.size_bytes:
        await _reject(db, storage, asset, messages.MEDIA_SIZE_MISMATCH)

    try:
        facts = await _inspect(storage, asset, lesson.kind)
    except InvalidMediaError as error:
        await _reject(db, storage, asset, str(error))

    previous = lesson.media
    if previous is not None:
        # The partial unique index allows one ready asset per lesson:
        # remove the old one before promoting the new one.
        await db.delete(previous)
        await db.flush()
    asset.status = MediaStatus.READY
    asset.verified_at = utcnow()
    asset.duration_seconds = facts.duration_seconds
    if lesson.kind is LessonKind.VIDEO:
        lesson.duration_seconds = facts.duration_seconds
    await db.commit()
    if previous is not None:
        await delete_quietly(storage, [previous.object_key])
    logger.info("Media %s verified for lesson %s", asset.id, lesson.id)
    return await studio.get_course(db, user, course.id)


async def _inspect(storage: Storage, asset: MediaAsset, kind: LessonKind) -> MediaFacts:
    async def read(offset: int, length: int) -> bytes:
        return await storage.read_range(asset.object_key, offset, length)

    if kind is LessonKind.VIDEO:
        return await inspect_mp4(read, asset.size_bytes)
    return await inspect_pdf(read, asset.size_bytes)


async def _reject(db: AsyncSession, storage: Storage, asset: MediaAsset, reason: str) -> NoReturn:
    """Record the refusal, delete the object, answer 422 with the reason."""
    asset.status = MediaStatus.REJECTED
    asset.rejection_reason = reason[:300]
    asset.verified_at = utcnow()
    await db.commit()
    await delete_quietly(storage, [asset.object_key])
    raise InvalidInputError(reason, code="media_rejected")


def _upload_expired(asset: MediaAsset, settings: Settings, *, now: datetime | None = None) -> bool:
    deadline = asset.created_at + timedelta(minutes=settings.media_upload_url_minutes)
    return (now or utcnow()) > deadline


# ---------------------------------------------------------------------------
# Removal and playback
# ---------------------------------------------------------------------------


async def remove_media(
    db: AsyncSession, storage: Storage, user: User, lesson_id: uuid.UUID
) -> StudioCourse:
    _module, lesson, course = await studio.editable_lesson(db, user, lesson_id)
    asset = lesson.media
    if asset is None:
        raise NotFoundError(messages.LESSON_HAS_NO_MEDIA)
    if course.status is not CourseStatus.DRAFT:
        raise ConflictError(messages.MEDIA_REQUIRED, code="media_required")
    await db.delete(asset)
    lesson.duration_seconds = None
    await db.commit()
    await delete_quietly(storage, [asset.object_key])
    return await studio.get_course(db, user, course.id)


async def media_link(
    db: AsyncSession, storage: Storage, settings: Settings, user: User, lesson_id: uuid.UUID
) -> MediaLink:
    """A short-lived signed address, for exactly the users who may read the lesson."""
    _module, lesson, course = await learning.lesson_with_course(db, lesson_id)
    enrollment = await learning.check_lesson_access(db, user, course)
    asset = lesson.media
    if asset is None:
        raise NotFoundError(messages.LESSON_HAS_NO_MEDIA)
    if enrollment is not None and lesson.kind is LessonKind.DOCUMENT:
        # Videos report what was actually watched; for a PDF, opening it is
        # the only signal there is.
        events.record(
            db, EventType.DOCUMENT_OPENED, user=user, course_id=course.id, lesson_id=lesson.id
        )
        await db.commit()
    lifetime = settings.media_download_url_minutes * 60
    return MediaLink(
        url=storage.presign_download(
            asset.object_key,
            content_type=asset.content_type,
            filename=asset.original_filename,
            expires_seconds=lifetime,
        ),
        expires_at=utcnow() + timedelta(seconds=lifetime),
        content_type=asset.content_type,
        filename=asset.original_filename,
        size_bytes=asset.size_bytes,
    )


# ---------------------------------------------------------------------------
# Housekeeping (``python -m app.cli cleanup-media``)
# ---------------------------------------------------------------------------


@dataclass
class CleanupReport:
    expired_uploads: int = 0
    rejected_rows_removed: int = 0
    orphan_objects_removed: int = 0


async def cleanup(
    db: AsyncSession,
    storage: Storage,
    settings: Settings,
    *,
    now: datetime | None = None,
    keep_rejected: timedelta = timedelta(days=7),
    orphan_grace: timedelta = timedelta(days=1),
) -> CleanupReport:
    """Remove what interrupted uploads and failed deletions leave behind.

    * pending assets whose upload form has expired become ``rejected``;
    * rejected rows older than ``keep_rejected`` are deleted;
    * objects under ``lessons/`` that no row refers to, older than
      ``orphan_grace`` (so an upload in progress is never touched), are
      deleted from the bucket.
    """
    now = now or utcnow()
    report = CleanupReport()

    pending = await db.scalars(select(MediaAsset).where(MediaAsset.status == MediaStatus.PENDING))
    expired = [asset for asset in pending if _upload_expired(asset, settings, now=now)]
    for asset in expired:
        asset.status = MediaStatus.REJECTED
        asset.rejection_reason = messages.MEDIA_UPLOAD_EXPIRED
        asset.verified_at = now
    report.expired_uploads = len(expired)

    old_rejected = list(
        await db.scalars(
            select(MediaAsset).where(
                MediaAsset.status == MediaStatus.REJECTED,
                MediaAsset.verified_at < now - keep_rejected,
            )
        )
    )
    for asset in old_rejected:
        await db.delete(asset)
    report.rejected_rows_removed = len(old_rejected)
    await db.commit()

    known = set(
        await db.scalars(
            select(MediaAsset.object_key).where(MediaAsset.status != MediaStatus.REJECTED)
        )
    )
    expired_keys = {asset.object_key for asset in expired}
    orphans = [
        key
        for key, modified in await storage.list_keys(KEY_PREFIX)
        if key not in known and key not in expired_keys and modified < now - orphan_grace
    ]
    await storage.delete([*orphans, *expired_keys])
    report.orphan_objects_removed = len(orphans)
    return report
