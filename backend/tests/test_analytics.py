"""Analytics, export, retention, and the learner's data rights."""

from __future__ import annotations

import csv
import io
import json
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.time import utcnow
from app.models.activity import LearningEvent, VideoWatch
from app.models.course import Enrollment
from app.models.user import User, UserRole
from app.services import analytics
from tests.conftest import ClientFactory
from tests.helpers import PASSWORD, build_course, lesson_ids, make_instructor, register, set_role
from tests.test_activity import add_video, backdate_watch, report

pytestmark = pytest.mark.anyio


@pytest.fixture
async def world(
    client_factory: ClientFactory, db_session: AsyncSession
) -> AsyncIterator[dict[str, Any]]:
    """A course with two text lessons and a video; Léa and Tom enrolled, Léa further."""
    async with (
        client_factory() as author,
        client_factory() as lea,
        client_factory() as tom,
        client_factory() as admin,
    ):
        await make_instructor(author, db_session)
        course = await build_course(author, lessons=("Un", "Deux"))
        video = await add_video(author, db_session, course)
        first, second, _ = lesson_ids(
            (await author.get(f"/api/studio/courses/{course['id']}")).json()
        )
        for client, email in ((lea, "lea@example.com"), (tom, "tom@example.com")):
            await register(client, email)
            await client.put(f"/api/courses/{course['id']}/enrollment")
            await client.get(f"/api/lessons/{first}")
            await client.put(f"/api/lessons/{first}/progress", json={"completed": True})
        await lea.put(f"/api/lessons/{second}/progress", json={"completed": True})
        await lea.put(f"/api/lessons/{first}/feedback", json={"useful": True})
        await tom.put(f"/api/lessons/{first}/feedback", json={"useful": False})
        await lea.put(f"/api/courses/{course['id']}/favorite")
        # Léa watches the first half of the video, Tom the first fifth.
        await lea.post(f"/api/lessons/{video}/watch", json=report((0, 50), position=50))
        await tom.post(f"/api/lessons/{video}/watch", json=report((0, 20), position=20))
        await register(admin, "admin@example.com", display_name="Admin")
        await set_role(db_session, "admin@example.com", UserRole.ADMIN)
        yield {
            "author": author,
            "lea": lea,
            "tom": tom,
            "admin": admin,
            "course": course,
            "video": video,
            "lessons": (first, second, video),
        }


async def test_course_indicators(world: dict[str, Any]) -> None:
    data = (await world["author"].get(f"/api/analytics/courses/{world['course']['id']}")).json()
    assert data["enrolled"] == 2
    assert data["completed"] == 0
    assert data["average_progress"] == 50  # (2 + 1) lessons done of 2 x 3
    assert data["active_learners_7_days"] == 2
    assert data["favorites"] == 1
    first, second, video = data["lessons"]
    assert (first["order"], first["viewers"], first["completions"], first["completion_rate"]) == (
        1,
        2,
        2,
        100,
    )
    assert (first["useful"], first["not_useful"]) == (1, 1)
    assert (second["completions"], second["completion_rate"]) == (1, 50)  # drop-off
    assert video["average_watched_percent"] == 35  # (50 + 20) / 2 of 100 s
    assert first["average_watched_percent"] is None


async def test_heatmap(world: dict[str, Any]) -> None:
    data = (
        await world["author"].get(
            f"/api/analytics/lessons/{world['video']}/heatmap", params={"buckets": 10}
        )
    ).json()
    assert data["learners"] == 2
    assert data["bucket_seconds"] == 10
    assert data["counts"] == [2, 2, 1, 1, 1, 0, 0, 0, 0, 0]
    text_lesson = world["lessons"][0]
    response = await world["author"].get(f"/api/analytics/lessons/{text_lesson}/heatmap")
    assert response.json()["code"] == "not_a_video"


async def test_analytics_permissions(
    world: dict[str, Any], client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    course_url = f"/api/analytics/courses/{world['course']['id']}"
    assert (await world["lea"].get(course_url)).status_code == 403
    assert (await world["admin"].get(course_url)).status_code == 200
    async with client_factory() as other:
        await make_instructor(other, db_session, "marc@example.com", display_name="Marc")
        assert (await other.get(course_url)).status_code == 403
        assert (await other.get("/api/analytics/overview")).status_code == 403
        export = await other.get("/api/analytics/events.csv")
        assert export.json()["code"] == "course_required"


async def test_overview(world: dict[str, Any], client: AsyncClient) -> None:
    await client.get("/api/courses", params={"q": "Python"})
    await client.get("/api/courses", params={"q": "quantique"})
    await client.get("/api/courses", params={"q": "Quantique"})
    data = (await world["admin"].get("/api/analytics/overview")).json()
    assert data["users"] == 4
    assert data["enrollments"] == 2
    assert data["active_users_7_days"] == 2
    assert data["daily_activity"][-1]["active_users"] == 2
    assert data["top_searches"][0] == {"query": "quantique", "count": 2, "without_results": 2}


async def test_export_is_pseudonymised(
    world: dict[str, Any], db_session: AsyncSession, settings: Settings
) -> None:
    response = await world["author"].get(
        "/api/analytics/events.csv", params={"course_id": world["course"]["id"]}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"].startswith('attachment; filename="activite-')
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert {row["event"] for row in rows} >= {"course_enrolled", "lesson_viewed", "video_watched"}

    lea = await db_session.scalar(select(User).where(User.email == "lea@example.com"))
    assert lea is not None
    pseudonym = analytics.pseudonym(lea.id, settings)
    assert pseudonym.startswith("a_") and len(pseudonym) == 18
    lea_rows = [row for row in rows if row["learner"] == pseudonym]
    assert lea_rows  # stable: all of Léa's rows carry the same pseudonym
    assert str(lea.id) not in response.text
    assert "lea@example.com" not in response.text
    assert json.loads(lea_rows[-1]["data"]) is not None

    other_key = settings.model_copy(update={"analytics_pseudonym_key": SecretStr("autre-cle")})
    assert analytics.pseudonym(lea.id, other_key) != pseudonym


async def test_purge_keeps_derived_state(
    world: dict[str, Any], db_session: AsyncSession, settings: Settings
) -> None:
    total = await db_session.scalar(select(func.count()).select_from(LearningEvent))
    assert await analytics.purge_events(db_session, settings) == 0
    later = utcnow() + timedelta(days=settings.event_retention_days + 1)
    assert await analytics.purge_events(db_session, settings, now=later) == total
    assert await db_session.scalar(select(func.count()).select_from(LearningEvent)) == 0
    # What learners see is kept: progress, watched video.
    assert await db_session.scalar(select(func.count()).select_from(VideoWatch)) == 2
    assert await db_session.scalar(select(func.count()).select_from(Enrollment)) == 2


# --- Data rights --------------------------------------------------------------------


async def test_personal_data_export(world: dict[str, Any], db_session: AsyncSession) -> None:
    response = await world["lea"].get("/api/me/export")
    assert response.status_code == 200
    assert 'filename="mes-donnees.json"' in response.headers["content-disposition"]
    data = response.json()
    assert data["account"]["email"] == "lea@example.com"
    assert [item["course"] for item in data["enrollments"]] == ["Les bases de Python"]
    assert {item["lesson"] for item in data["lessons_completed"]} == {"Un", "Deux"}
    assert data["videos_watched"][0]["intervals"] == [[0, 50]]
    assert data["favorite_courses"][0]["course"] == "Les bases de Python"
    assert data["lesson_feedback"] == [
        {"lesson": "Un", "course": "Les bases de Python", "useful": True}
    ]
    assert "course_enrolled" in {item["event"] for item in data["activity"]}
    assert "tom@example.com" not in response.text


async def test_account_deletion(world: dict[str, Any], db_session: AsyncSession) -> None:
    lea = world["lea"]
    wrong = await lea.request("DELETE", "/api/me", json={"password": "pas-le-bon"})
    assert wrong.status_code == 422
    assert wrong.json()["code"] == "wrong_password"

    lea_id = await db_session.scalar(select(User.id).where(User.email == "lea@example.com"))
    events_before = await db_session.scalar(
        select(func.count()).select_from(LearningEvent).where(LearningEvent.user_id == lea_id)
    )
    assert events_before

    response = await lea.request("DELETE", "/api/me", json={"password": PASSWORD})
    assert response.status_code == 204
    assert (await lea.get("/api/me")).status_code == 401
    assert await db_session.get(User, lea_id) is None
    # Her events remain, anonymous: they count in totals, not as a learner.
    remaining = await db_session.scalar(
        select(func.count()).select_from(LearningEvent).where(LearningEvent.user_id == lea_id)
    )
    assert remaining == 0
    anonymous = await db_session.scalar(
        select(func.count()).select_from(LearningEvent).where(LearningEvent.user_id.is_(None))
    )
    assert anonymous is not None and anonymous >= events_before
    assert await db_session.scalar(select(func.count()).select_from(Enrollment)) == 1


async def test_authors_cannot_delete_their_account(world: dict[str, Any]) -> None:
    response = await world["author"].request("DELETE", "/api/me", json={"password": PASSWORD})
    assert response.status_code == 409
    assert response.json()["code"] == "owns_courses"
    assert "confiez-les" in response.json()["detail"]


async def test_watch_reports_after_a_pause_are_accepted(
    world: dict[str, Any], db_session: AsyncSession
) -> None:
    """The plausibility check scales with the time since the previous report."""
    await backdate_watch(db_session, 40)  # 40 s x 2.5 + 30 = 130 s allowed
    response = await world["lea"].post(
        f"/api/lessons/{world['video']}/watch", json=report((50, 100), position=100)
    )
    assert response.status_code == 200
    assert response.json()["completed"] is True
    assert uuid.UUID(world["video"])  # the lesson id is a UUID
