"""Media files end to end: ticket, direct upload, verification, playback."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.storage import S3Storage
from app.core.time import utcnow
from app.models.media import MediaAsset, MediaStatus
from app.services import media
from tests.conftest import ClientFactory
from tests.helpers import build_course, make_instructor, register
from tests.media_files import make_mp4, make_pdf

pytestmark = pytest.mark.anyio


# --- Helpers ----------------------------------------------------------------


async def add_lesson(client: AsyncClient, course: dict[str, Any], kind: str, title: str) -> str:
    module_id = course["modules"][0]["id"]
    response = await client.post(
        f"/api/studio/modules/{module_id}/lessons", json={"title": title, "kind": kind}
    )
    assert response.status_code == 201, response.text
    lessons = response.json()["modules"][0]["lessons"]
    return str(next(lesson["id"] for lesson in lessons if lesson["title"] == title))


async def request_upload(
    client: AsyncClient,
    lesson_id: str,
    data: bytes,
    *,
    filename: str = "intro.mp4",
    content_type: str = "video/mp4",
    size: int | None = None,
) -> httpx.Response:
    return await client.post(
        f"/api/studio/lessons/{lesson_id}/media/uploads",
        json={
            "filename": filename,
            "content_type": content_type,
            "size_bytes": len(data) if size is None else size,
        },
    )


async def browser_upload(ticket: dict[str, Any], data: bytes, content_type: str) -> None:
    """What the React app will do: a multipart POST straight to the store."""
    async with httpx.AsyncClient() as browser:
        response = await browser.post(
            ticket["upload_url"],
            data=ticket["fields"],
            files={"file": ("upload", data, content_type)},
        )
    assert response.status_code in (200, 201, 204), response.text


async def upload(
    client: AsyncClient,
    lesson_id: str,
    data: bytes,
    *,
    filename: str = "intro.mp4",
    content_type: str = "video/mp4",
) -> httpx.Response:
    """Full flow; returns the completion response."""
    ticket = await request_upload(
        client, lesson_id, data, filename=filename, content_type=content_type
    )
    assert ticket.status_code == 201, ticket.text
    await browser_upload(ticket.json(), data, content_type)
    return await client.post(f"/api/studio/media/{ticket.json()['asset_id']}/complete")


def lesson_in(course: dict[str, Any], lesson_id: str) -> dict[str, Any]:
    for module in course["modules"]:
        for lesson in module["lessons"]:
            if lesson["id"] == lesson_id:
                return lesson  # type: ignore[no-any-return]
    raise AssertionError(lesson_id)


@pytest.fixture
async def draft(client: AsyncClient, db_session: AsyncSession) -> dict[str, Any]:
    """An instructor logged in on ``client`` with a draft course of one text lesson."""
    await make_instructor(client, db_session)
    return await build_course(client, lessons=("Introduction",), publish=False)


# --- Upload and verification ---------------------------------------------------


async def test_video_upload_verifies_and_measures(
    client: AsyncClient, draft: dict[str, Any], storage: S3Storage
) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Démonstration")
    response = await upload(client, lesson_id, make_mp4(duration_ms=125_200))
    assert response.status_code == 200, response.text

    lesson = lesson_in(response.json(), lesson_id)
    assert lesson["duration_seconds"] == 126  # measured from the file, rounded up
    assert lesson["media"]["content_type"] == "video/mp4"
    assert lesson["media"]["original_filename"] == "intro.mp4"
    assert lesson["media"]["verified_at"] is not None

    # The object exists under a server-chosen key.
    keys = [key for key, _ in await storage.list_keys("lessons/")]
    assert keys == [f"lessons/{lesson_id}/{lesson['media']['id']}.mp4"]


async def test_ticket_is_a_constrained_form(client: AsyncClient, draft: dict[str, Any]) -> None:
    lesson_id = await add_lesson(client, draft, "document", "Support")
    ticket = (
        await request_upload(
            client, lesson_id, make_pdf(), filename="Leçon 1.pdf", content_type="application/pdf"
        )
    ).json()
    assert ticket["upload_url"].startswith("http://127.0.0.1:")
    assert ticket["fields"]["key"].startswith(f"lessons/{lesson_id}/")
    assert ticket["fields"]["Content-Type"] == "application/pdf"
    assert {"policy", "x-amz-signature", "x-amz-credential"} <= set(ticket["fields"])


@pytest.mark.parametrize(
    ("kind", "filename", "content_type", "size", "code", "message"),
    [
        ("video", "cours.pdf", "application/pdf", 10, "media_type", "vidéos au format MP4"),
        ("video", "virus.exe", "video/mp4", 10, "media_type", "vidéos au format MP4"),
        ("document", "notes.docx", "application/pdf", 10, "media_type", "format PDF"),
        ("video", "film.mp4", "video/mp4", 2 * 1024**3, "media_too_large", "1 Go maximum"),
        ("document", "gros.pdf", "application/pdf", 60 * 1024**2, "media_too_large", "50 Mo"),
    ],
)
async def test_upload_requests_are_checked(
    client: AsyncClient,
    draft: dict[str, Any],
    kind: str,
    filename: str,
    content_type: str,
    size: int,
    code: str,
    message: str,
) -> None:
    lesson_id = await add_lesson(client, draft, kind, "Leçon")
    response = await request_upload(
        client, lesson_id, b"", filename=filename, content_type=content_type, size=size
    )
    assert response.status_code == 422
    assert response.json()["code"] == code
    assert message in response.json()["detail"]


async def test_text_lessons_take_no_file(client: AsyncClient, draft: dict[str, Any]) -> None:
    text_lesson = draft["modules"][0]["lessons"][0]["id"]
    response = await request_upload(client, text_lesson, make_pdf(), filename="x.pdf")
    assert response.json()["code"] == "media_not_allowed"


async def test_windows_path_is_reduced_to_the_name(
    client: AsyncClient, draft: dict[str, Any]
) -> None:
    lesson_id = await add_lesson(client, draft, "document", "Support")
    response = await upload(
        client,
        lesson_id,
        make_pdf(),
        filename="C:\\fakepath\\Résumé du cours.pdf",
        content_type="application/pdf",
    )
    assert lesson_in(response.json(), lesson_id)["media"]["original_filename"] == (
        "Résumé du cours.pdf"
    )


async def test_completion_before_upload_can_be_retried(
    client: AsyncClient, draft: dict[str, Any]
) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Vidéo")
    data = make_mp4()
    ticket = (await request_upload(client, lesson_id, data)).json()
    early = await client.post(f"/api/studio/media/{ticket['asset_id']}/complete")
    assert early.status_code == 409
    assert early.json()["code"] == "media_not_received"

    await browser_upload(ticket, data, "video/mp4")
    done = await client.post(f"/api/studio/media/{ticket['asset_id']}/complete")
    assert done.status_code == 200
    again = await client.post(f"/api/studio/media/{ticket['asset_id']}/complete")
    assert again.status_code == 200  # idempotent


async def test_disguised_file_is_rejected_and_deleted(
    client: AsyncClient, draft: dict[str, Any], storage: S3Storage, db_session: AsyncSession
) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Vidéo")
    response = await upload(client, lesson_id, b"MZ" + bytes(500), filename="film.mp4")
    assert response.status_code == 422
    assert response.json() == {
        "detail": "Le fichier n’est pas une vidéo MP4 valide.",
        "code": "media_rejected",
    }
    asset = (await db_session.scalars(select(MediaAsset))).one()
    assert asset.status is MediaStatus.REJECTED
    assert await storage.head(asset.object_key) is None  # bytes removed
    retry = await client.post(f"/api/studio/media/{asset.id}/complete")
    assert retry.json()["code"] == "media_rejected"


async def test_size_is_checked_even_if_the_store_did_not(
    client: AsyncClient, draft: dict[str, Any]
) -> None:
    """MinIO enforces the signed size; the emulator does not. Either way the
    backend compares the stored size with the announced one."""
    lesson_id = await add_lesson(client, draft, "document", "Support")
    pdf = make_pdf()
    ticket = (
        await request_upload(
            client, lesson_id, pdf, filename="a.pdf", content_type="application/pdf", size=10
        )
    ).json()
    await browser_upload(ticket, pdf, "application/pdf")
    response = await client.post(f"/api/studio/media/{ticket['asset_id']}/complete")
    assert response.status_code == 422
    assert "ne correspond pas" in response.json()["detail"]


async def test_replacing_a_file_removes_the_old_one(
    client: AsyncClient, draft: dict[str, Any], storage: S3Storage, db_session: AsyncSession
) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Vidéo")
    first = lesson_in((await upload(client, lesson_id, make_mp4())).json(), lesson_id)
    second = lesson_in(
        (await upload(client, lesson_id, make_mp4(duration_ms=30_000))).json(), lesson_id
    )
    assert second["media"]["id"] != first["media"]["id"]
    assert second["duration_seconds"] == 30
    keys = [key for key, _ in await storage.list_keys("lessons/")]
    assert keys == [f"lessons/{lesson_id}/{second['media']['id']}.mp4"]
    assert len((await db_session.scalars(select(MediaAsset))).all()) == 1


async def test_other_instructors_cannot_upload(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as claire, client_factory() as marc:
        await make_instructor(claire, db_session)
        await make_instructor(marc, db_session, "marc@example.com", display_name="Marc")
        course = await build_course(claire, publish=False)
        lesson_id = await add_lesson(claire, course, "video", "Vidéo")
        response = await request_upload(marc, lesson_id, make_mp4())
        assert response.status_code == 403


# --- Publication rules -------------------------------------------------------


async def test_publication_requires_the_file(client: AsyncClient, draft: dict[str, Any]) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Démonstration")
    status_url = f"/api/studio/courses/{draft['id']}/status"
    response = await client.put(status_url, json={"status": "published"})
    assert response.status_code == 409
    assert response.json()["code"] == "lesson_media_missing"
    assert "« Démonstration »" in response.json()["detail"]

    await upload(client, lesson_id, make_mp4())
    assert (await client.put(status_url, json={"status": "published"})).status_code == 200

    # Once published, the file can be replaced but not removed.
    response = await client.delete(f"/api/studio/lessons/{lesson_id}/media")
    assert response.status_code == 409
    assert response.json()["code"] == "media_required"


async def test_draft_file_can_be_removed(
    client: AsyncClient, draft: dict[str, Any], storage: S3Storage
) -> None:
    lesson_id = await add_lesson(client, draft, "document", "Support")
    await upload(client, lesson_id, make_pdf(), filename="s.pdf", content_type="application/pdf")
    response = await client.delete(f"/api/studio/lessons/{lesson_id}/media")
    assert response.status_code == 200
    assert lesson_in(response.json(), lesson_id)["media"] is None
    assert await storage.list_keys("lessons/") == []


async def test_deleting_a_draft_lesson_deletes_its_file(
    client: AsyncClient, draft: dict[str, Any], storage: S3Storage
) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Vidéo")
    await upload(client, lesson_id, make_mp4())
    assert (await client.delete(f"/api/studio/lessons/{lesson_id}")).status_code == 200
    assert await storage.list_keys("lessons/") == []


# --- Playback ------------------------------------------------------------------


async def test_enrolled_learners_get_a_signed_link(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as author, client_factory() as lea, client_factory() as tom:
        await make_instructor(author, db_session)
        course = await build_course(author, lessons=("Introduction",), publish=False)
        lesson_id = await add_lesson(author, course, "document", "Support")
        pdf = make_pdf(pages=3)
        await upload(author, lesson_id, pdf, filename="Leçon 1.pdf", content_type="application/pdf")

        # Author preview works before publication; learners see nothing yet.
        assert (await author.get(f"/api/lessons/{lesson_id}/media")).status_code == 200
        await register(lea, "lea@example.com")
        assert (await lea.get(f"/api/lessons/{lesson_id}/media")).status_code == 404

        await author.put(f"/api/studio/courses/{course['id']}/status", json={"status": "published"})
        assert (await lea.get(f"/api/lessons/{lesson_id}/media")).status_code == 403
        await lea.put(f"/api/courses/{course['id']}/enrollment")
        link = (await lea.get(f"/api/lessons/{lesson_id}/media")).json()
        assert link["filename"] == "Leçon 1.pdf"
        assert link["size_bytes"] == len(pdf)

        # The browser reads the file straight from the store.
        async with httpx.AsyncClient() as browser:
            response = await browser.get(link["url"])
        assert response.status_code == 200
        assert response.content == pdf
        assert response.headers["content-type"] == "application/pdf"
        assert "filename*=UTF-8''Le%C3%A7on%201.pdf" in response.headers["content-disposition"]

        # Without the signature, the bucket is closed.
        async with httpx.AsyncClient() as browser:
            unsigned = await browser.get(link["url"].split("?")[0])
        assert unsigned.status_code == 403

        # Lesson details expose the file facts, never a permanent address.
        detail = (await lea.get(f"/api/lessons/{lesson_id}")).json()
        assert detail["media"]["size_bytes"] == len(pdf)
        assert "url" not in detail["media"]

        await register(tom, "tom@example.com")
        anonymous_like = await tom.get(f"/api/lessons/{lesson_id}/media")
        assert anonymous_like.status_code == 403


async def test_lesson_without_file_has_no_link(client: AsyncClient, draft: dict[str, Any]) -> None:
    lesson_id = await add_lesson(client, draft, "video", "Vidéo")
    response = await client.get(f"/api/lessons/{lesson_id}/media")
    assert response.status_code == 404
    assert response.json()["detail"] == "Cette leçon n’a pas encore de fichier."


# --- Housekeeping ---------------------------------------------------------------


async def test_cleanup_removes_expired_uploads_and_orphans(
    client: AsyncClient,
    draft: dict[str, Any],
    storage: S3Storage,
    db_session: AsyncSession,
    settings: Settings,
) -> None:
    video = await add_lesson(client, draft, "video", "Vidéo")
    kept = lesson_in((await upload(client, video, make_mp4())).json(), video)["media"]

    # An upload that was started and abandoned, its object already stored.
    document = await add_lesson(client, draft, "document", "Support")
    pdf = make_pdf()
    ticket = (
        await request_upload(
            client, document, pdf, filename="a.pdf", content_type="application/pdf"
        )
    ).json()
    await browser_upload(ticket, pdf, "application/pdf")

    # An object nobody refers to (e.g. a failed deletion).
    await browser_upload(
        {**ticket, "fields": {**ticket["fields"], "key": "lessons/orphan/x.pdf"}},
        pdf,
        "application/pdf",
    )

    later = utcnow() + timedelta(days=2)
    report = await media.cleanup(db_session, storage, settings, now=later)
    assert report.expired_uploads == 1
    assert report.orphan_objects_removed == 1

    keys = [key for key, _ in await storage.list_keys("lessons/")]
    assert keys == [f"lessons/{video}/{kept['id']}.mp4"]
    abandoned = await db_session.get(MediaAsset, ticket["asset_id"])
    assert abandoned is not None
    assert abandoned.status is MediaStatus.REJECTED

    # A week later the rejected record itself goes.
    report = await media.cleanup(db_session, storage, settings, now=later + timedelta(days=8))
    assert report.rejected_rows_removed == 1
