"""Activity tracking: events, video watching, favourites, feedback."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.activity import EventType, LearningEvent, VideoWatch
from app.models.course import Lesson
from tests.conftest import ClientFactory
from tests.helpers import build_course, lesson_ids, make_instructor, register

pytestmark = pytest.mark.anyio

VIDEO_SECONDS = 100


async def events(db: AsyncSession, *types: EventType) -> list[LearningEvent]:
    statement = select(LearningEvent).order_by(LearningEvent.id)
    if types:
        statement = statement.where(LearningEvent.type.in_(types))
    return list(await db.scalars(statement))


async def add_video(author: AsyncClient, db: AsyncSession, course: dict[str, Any]) -> str:
    """A video lesson of known duration (as if its file had been verified)."""
    module_id = course["modules"][0]["id"]
    tree = (
        await author.post(
            f"/api/studio/modules/{module_id}/lessons", json={"title": "Vidéo", "kind": "video"}
        )
    ).json()
    lesson_id = tree["modules"][0]["lessons"][-1]["id"]
    await db.execute(
        update(Lesson)
        .where(Lesson.id == uuid.UUID(lesson_id))
        .values(duration_seconds=VIDEO_SECONDS)
    )
    await db.commit()
    return str(lesson_id)


async def backdate_watch(db: AsyncSession, seconds: int) -> None:
    """Pretend the previous report was sent ``seconds`` ago."""
    await db.execute(
        update(VideoWatch).values(updated_at=VideoWatch.updated_at - timedelta(seconds=seconds))
    )
    await db.commit()


def report(
    *segments: tuple[float, float], position: float = 0, ended: bool = False
) -> dict[str, Any]:
    return {
        "session_id": str(uuid.uuid4()),
        "segments": [list(segment) for segment in segments],
        "position": position,
        "ended": ended,
    }


@pytest.fixture
async def setup(
    client_factory: ClientFactory, db_session: AsyncSession
) -> AsyncIterator[dict[str, Any]]:
    """An instructor's published course (2 text lessons + 1 video), a learner enrolled."""
    async with client_factory() as author, client_factory() as learner:
        await make_instructor(author, db_session)
        course = await build_course(author, lessons=("Un", "Deux"))
        video = await add_video(author, db_session, course)
        await register(learner, "lea@example.com", display_name="Léa")
        await learner.put(f"/api/courses/{course['id']}/enrollment")
        yield {"author": author, "learner": learner, "course": course, "video": video}


# --- Events recorded by the services ---------------------------------------------


async def test_enrolment_and_leaving_are_recorded_once(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    learner, course = setup["learner"], setup["course"]
    await learner.put(f"/api/courses/{course['id']}/enrollment")  # again: no new event
    await learner.delete(f"/api/courses/{course['id']}/enrollment")
    await learner.delete(f"/api/courses/{course['id']}/enrollment")
    recorded = await events(db_session, EventType.COURSE_ENROLLED, EventType.COURSE_LEFT)
    assert [event.type for event in recorded] == [EventType.COURSE_ENROLLED, EventType.COURSE_LEFT]
    assert all(str(event.course_id) == course["id"] for event in recorded)


async def test_lesson_views_are_counted_once_per_window(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    learner, author = setup["learner"], setup["author"]
    first = lesson_ids(setup["course"])[0]
    for _ in range(3):
        assert (await learner.get(f"/api/lessons/{first}")).status_code == 200
    await author.get(f"/api/lessons/{first}")  # author preview: not activity
    views = await events(db_session, EventType.LESSON_VIEWED)
    assert len(views) == 1
    assert views[0].data == {"kind": "text"}


async def test_completion_changes_are_recorded(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    learner = setup["learner"]
    first = lesson_ids(setup["course"])[0]
    for completed in (True, True, False):
        await learner.put(f"/api/lessons/{first}/progress", json={"completed": completed})
    recorded = await events(db_session, EventType.LESSON_COMPLETED, EventType.LESSON_UNCOMPLETED)
    assert [(event.type, event.data) for event in recorded] == [
        (EventType.LESSON_COMPLETED, {"automatic": False}),
        (EventType.LESSON_UNCOMPLETED, {"automatic": False}),
    ]


async def test_searches_are_recorded_on_the_first_page_only(
    client: AsyncClient, setup: dict[str, Any], db_session: AsyncSession
) -> None:
    await client.get("/api/courses", params={"q": "Python"})
    await client.get("/api/courses", params={"q": "Python", "offset": 12})
    await client.get("/api/courses", params={"q": "quantique"})
    await client.get("/api/courses")  # browsing is not searching
    searches = await events(db_session, EventType.CATALOGUE_SEARCHED)
    assert [(event.data["q"], event.data["results"]) for event in searches] == [
        ("Python", 1),
        ("quantique", 0),
    ]
    assert searches[0].user_id is None  # an anonymous visitor


# --- Video watching ---------------------------------------------------------------


async def test_watch_reports_merge_and_remember_the_position(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    learner, video = setup["learner"], setup["video"]
    url = f"/api/lessons/{video}/watch"
    state = (await learner.post(url, json=report((0, 20.4), position=20.4))).json()
    assert state == {
        "watched_seconds": 21,
        "duration_seconds": 100,
        "watched_percent": 21,
        "last_position_seconds": 20,
        "completed": False,
        "course_progress": None,
    }
    await backdate_watch(db_session, 60)
    # Rewatch 10-30 and skip ahead: only new seconds count.
    state = (await learner.post(url, json=report((10, 30), (60, 70), position=70))).json()
    assert state["watched_seconds"] == 40
    watch = await db_session.scalar(select(VideoWatch))
    assert watch is not None
    assert watch.intervals == [[0, 30], [60, 70]]

    detail = (await learner.get(f"/api/lessons/{video}")).json()
    assert detail["watched_percent"] == 40
    assert detail["resume_position_seconds"] == 70

    recorded = await events(db_session, EventType.VIDEO_WATCHED)
    assert [event.data["new_seconds"] for event in recorded] == [21, 19]


async def test_video_completes_itself_at_ninety_percent(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    learner, video = setup["learner"], setup["video"]
    url = f"/api/lessons/{video}/watch"
    await learner.post(url, json=report((0, 60), position=60))
    await backdate_watch(db_session, 60)
    state = (await learner.post(url, json=report((60, 89), position=89))).json()
    assert state["completed"] is False  # 89 %
    await backdate_watch(db_session, 60)
    state = (await learner.post(url, json=report((89, 100), position=100, ended=True))).json()
    assert state["completed"] is True
    assert state["course_progress"]["completed_lessons"] == 1

    completions = await events(db_session, EventType.LESSON_COMPLETED)
    assert [event.data for event in completions] == [{"automatic": True}]
    # Near the end, the next visit starts from the beginning.
    detail = (await learner.get(f"/api/lessons/{video}")).json()
    assert detail["completed"] is True
    assert detail["resume_position_seconds"] is None


async def test_implausible_reports_are_refused(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    learner, video = setup["learner"], setup["video"]
    url = f"/api/lessons/{video}/watch"
    await learner.post(url, json=report((0, 10), position=10))
    # A second later, claiming 80 more seconds watched.
    response = await learner.post(url, json=report((10, 90), position=90))
    assert response.status_code == 422
    assert response.json()["code"] == "watch_implausible"
    assert "pas cohérent" in response.json()["detail"]


async def test_segments_are_clamped_to_the_video(setup: dict[str, Any]) -> None:
    state = (
        await setup["learner"].post(
            f"/api/lessons/{setup['video']}/watch", json=report((95, 400), position=400)
        )
    ).json()
    assert state["watched_seconds"] == 5
    assert state["last_position_seconds"] == 100


async def test_watch_reports_need_an_enrolled_learner_and_a_video(
    setup: dict[str, Any], client_factory: ClientFactory
) -> None:
    video, text = setup["video"], lesson_ids(setup["course"])[0]
    preview = await setup["author"].post(f"/api/lessons/{video}/watch", json=report((0, 5)))
    assert preview.status_code == 403
    async with client_factory() as outsider:
        await register(outsider, "tom@example.com")
        response = await outsider.post(f"/api/lessons/{video}/watch", json=report())
        assert response.status_code == 403
    response = await setup["learner"].post(f"/api/lessons/{text}/watch", json=report((0, 5)))
    assert response.json()["code"] == "not_a_video"
    bad = await setup["learner"].post(
        f"/api/lessons/{video}/watch", json={**report(), "segments": [[1, 2, 3]]}
    )
    assert bad.status_code == 422


# --- Favourites and feedback ------------------------------------------------------


async def test_favourites(setup: dict[str, Any], db_session: AsyncSession) -> None:
    learner, course = setup["learner"], setup["course"]
    url = f"/api/courses/{course['id']}/favorite"
    assert (await learner.put(url)).json() == {"favorite": True}
    assert (await learner.put(url)).json() == {"favorite": True}

    listed = (await learner.get("/api/courses")).json()["items"][0]
    assert listed["favorite"] is True
    assert (await learner.get(f"/api/courses/{course['id']}")).json()["favorite"] is True
    assert [item["id"] for item in (await learner.get("/api/me/favorites")).json()] == [
        course["id"]
    ]
    assert (await learner.get("/api/me/courses")).json()[0]["course"]["favorite"] is True

    assert (await learner.delete(url)).json() == {"favorite": False}
    assert (await learner.get("/api/me/favorites")).json() == []
    recorded = await events(db_session, EventType.COURSE_FAVORITED, EventType.COURSE_UNFAVORITED)
    assert [e.type.value for e in recorded] == ["course_favorited", "course_unfavorited"]


async def test_favourites_of_hidden_courses_are_refused(
    setup: dict[str, Any], db_session: AsyncSession
) -> None:
    draft = await build_course(setup["author"], "Brouillon", publish=False)
    response = await setup["learner"].put(f"/api/courses/{draft['id']}/favorite")
    assert response.status_code == 404


async def test_feedback(setup: dict[str, Any], db_session: AsyncSession) -> None:
    learner = setup["learner"]
    first = lesson_ids(setup["course"])[0]
    url = f"/api/lessons/{first}/feedback"
    assert (await learner.put(url, json={"useful": False})).json() == {"useful": False}
    assert (await learner.put(url, json={"useful": True})).json() == {"useful": True}
    assert (await learner.get(f"/api/lessons/{first}")).json()["feedback"] is True
    assert (await learner.put(url, json={"useful": None})).json() == {"useful": None}
    assert (await learner.get(f"/api/lessons/{first}")).json()["feedback"] is None
    assert len(await events(db_session, EventType.LESSON_FEEDBACK)) == 3

    response = await setup["author"].put(url, json={"useful": True})
    assert response.status_code == 403
