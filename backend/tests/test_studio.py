"""Course authoring: permissions, status workflow, structure rules, ordering."""

from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import UserRole
from tests.conftest import ClientFactory
from tests.helpers import build_course, lesson_ids, make_instructor, register, set_role

pytestmark = pytest.mark.anyio


async def test_learners_cannot_open_the_studio(client: AsyncClient) -> None:
    await register(client)
    response = await client.get("/api/studio/courses")
    assert response.status_code == 403
    response = await client.post(
        "/api/studio/courses", json={"title": "X", "topic": "Y", "level": "beginner"}
    )
    assert response.status_code == 403


async def test_create_course_generates_unique_slugs(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_instructor(client, db_session)
    first = await build_course(client, "Économie & société", lessons=(), publish=False)
    second = await build_course(client, "Économie & société", lessons=(), publish=False)
    assert first["slug"] == "economie-societe"
    assert second["slug"] == "economie-societe-2"
    assert first["status"] == "draft"
    assert first["structure_deletable"] is True


async def test_slug_change_conflict(client: AsyncClient, db_session: AsyncSession) -> None:
    await make_instructor(client, db_session)
    await build_course(client, "Cours A", publish=False)
    other = await build_course(client, "Cours B", publish=False)
    response = await client.patch(f"/api/studio/courses/{other['id']}", json={"slug": "cours-a"})
    assert response.status_code == 409
    assert response.json()["code"] == "slug_taken"
    response = await client.patch(
        f"/api/studio/courses/{other['id']}", json={"slug": "Mauvais Slug"}
    )
    assert response.status_code == 422


async def test_instructors_only_edit_their_own_courses(
    client_factory: ClientFactory, db_session: AsyncSession
) -> None:
    async with client_factory() as claire, client_factory() as marc, client_factory() as admin:
        await make_instructor(claire, db_session)
        await make_instructor(marc, db_session, "marc@example.com", display_name="Marc")
        await register(admin, "admin@example.com", display_name="Admin")
        await set_role(db_session, "admin@example.com", UserRole.ADMIN)
        course = await build_course(claire, publish=False)

        response = await marc.patch(f"/api/studio/courses/{course['id']}", json={"title": "Volé"})
        assert response.status_code == 403
        assert response.json()["code"] == "not_course_owner"
        assert (await marc.get("/api/studio/courses")).json()["total"] == 0

        response = await admin.patch(
            f"/api/studio/courses/{course['id']}", json={"title": "Corrigé par l’admin"}
        )
        assert response.status_code == 200
        assert (await admin.get("/api/studio/courses")).json()["total"] == 1


async def test_publication_requires_content(client: AsyncClient, db_session: AsyncSession) -> None:
    await make_instructor(client, db_session)
    empty = await build_course(client, "Vide", lessons=(), publish=False)
    response = await client.put(
        f"/api/studio/courses/{empty['id']}/status", json={"status": "published"}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "course_empty"

    module_id = empty["modules"][0]["id"]
    await client.post(
        f"/api/studio/modules/{module_id}/lessons",
        json={"title": "Sans texte", "kind": "text", "body": "   "},
    )
    response = await client.put(
        f"/api/studio/courses/{empty['id']}/status", json={"status": "published"}
    )
    assert response.status_code == 409
    assert response.json()["code"] == "lesson_empty"
    assert "Sans texte" in response.json()["detail"]


async def test_status_workflow(client_factory: ClientFactory, db_session: AsyncSession) -> None:
    async with client_factory() as author, client_factory() as learner:
        await make_instructor(author, db_session)
        course = await build_course(author)
        url = f"/api/studio/courses/{course['id']}/status"
        assert course["status"] == "published"
        first_published = course["published_at"]

        # Same status again: no-op.
        assert (await author.put(url, json={"status": "published"})).status_code == 200

        # Unpublishing is allowed while nobody is enrolled...
        assert (await author.put(url, json={"status": "draft"})).json()["status"] == "draft"
        republished = (await author.put(url, json={"status": "published"})).json()
        assert republished["published_at"] == first_published  # first date kept

        # ...but not once a learner has joined.
        await register(learner, "lea@example.com")
        assert (await learner.put(f"/api/courses/{course['id']}/enrollment")).status_code == 200
        response = await author.put(url, json={"status": "draft"})
        assert response.status_code == 409
        assert response.json()["code"] == "has_learners"

        # Archive and back.
        assert (await author.put(url, json={"status": "archived"})).json()["status"] == "archived"
        response = await author.put(url, json={"status": "draft"})
        assert response.status_code == 409
        assert response.json()["code"] == "invalid_transition"
        assert (await author.put(url, json={"status": "published"})).status_code == 200


async def test_structure_locked_after_first_publication(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await make_instructor(client, db_session)
    draft = await build_course(client, "Brouillon", publish=False)
    first_lesson = lesson_ids(draft)[0]
    response = await client.delete(f"/api/studio/lessons/{first_lesson}")
    assert response.status_code == 200
    remaining = response.json()["modules"][0]["lessons"]
    assert [lesson["position"] for lesson in remaining] == [1]  # renumbered

    published = await build_course(client, "Publié")
    assert published["structure_deletable"] is False
    module_id = published["modules"][0]["id"]
    for url in (
        f"/api/studio/lessons/{lesson_ids(published)[0]}",
        f"/api/studio/modules/{module_id}",
        f"/api/studio/courses/{published['id']}",
    ):
        response = await client.delete(url)
        assert response.status_code == 409, url
        assert response.json()["code"] == "structure_locked"

    # Editing and adding stay possible.
    response = await client.patch(
        f"/api/studio/lessons/{lesson_ids(published)[0]}", json={"title": "Variables (v2)"}
    )
    assert response.status_code == 200
    response = await client.post(
        f"/api/studio/modules/{module_id}/lessons",
        json={"title": "Fonctions", "kind": "text", "body": "def f(): ..."},
    )
    assert len(response.json()["modules"][0]["lessons"]) == 3

    # A published text lesson cannot be emptied.
    response = await client.patch(
        f"/api/studio/lessons/{lesson_ids(published)[0]}", json={"body": ""}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "lesson_empty"


async def test_draft_course_can_be_deleted(client: AsyncClient, db_session: AsyncSession) -> None:
    await make_instructor(client, db_session)
    course = await build_course(client, publish=False)
    assert (await client.delete(f"/api/studio/courses/{course['id']}")).status_code == 204
    assert (await client.get(f"/api/studio/courses/{course['id']}")).status_code == 404


async def test_reorder_lessons_and_modules(client: AsyncClient, db_session: AsyncSession) -> None:
    await make_instructor(client, db_session)
    course = await build_course(client, lessons=("A", "B", "C"), publish=False)
    module_id = course["modules"][0]["id"]
    a, b, c = lesson_ids(course)

    response = await client.put(
        f"/api/studio/modules/{module_id}/lessons/order", json={"ids": [c, a, b]}
    )
    assert response.status_code == 200
    lessons = response.json()["modules"][0]["lessons"]
    assert [(lesson["title"], lesson["position"]) for lesson in lessons] == [
        ("C", 1),
        ("A", 2),
        ("B", 3),
    ]

    for ids in ([a, b], [a, b, b], [a, b, c, course["id"]]):
        response = await client.put(
            f"/api/studio/modules/{module_id}/lessons/order", json={"ids": ids}
        )
        assert response.status_code == 422, ids
        assert response.json()["code"] == "reorder_mismatch"

    second = (
        await client.post(f"/api/studio/courses/{course['id']}/modules", json={"title": "Module 2"})
    ).json()["modules"][1]["id"]
    response = await client.put(
        f"/api/studio/courses/{course['id']}/modules/order", json={"ids": [second, module_id]}
    )
    assert [module["title"] for module in response.json()["modules"]] == ["Module 2", "Module 1"]


async def test_lesson_kind_cannot_change(client: AsyncClient, db_session: AsyncSession) -> None:
    await make_instructor(client, db_session)
    course = await build_course(client, publish=False)
    response = await client.patch(
        f"/api/studio/lessons/{lesson_ids(course)[0]}", json={"kind": "video"}
    )
    assert response.status_code == 422


async def test_studio_list_counts(client_factory: ClientFactory, db_session: AsyncSession) -> None:
    async with client_factory() as author, client_factory() as learner:
        await make_instructor(author, db_session)
        course = await build_course(author, lessons=("A", "B", "C"))
        await build_course(author, "Autre", publish=False)
        await register(learner, "lea@example.com")
        await learner.put(f"/api/courses/{course['id']}/enrollment")

        page = (await author.get("/api/studio/courses")).json()
        assert page["total"] == 2
        published = next(item for item in page["items"] if item["id"] == course["id"])
        assert published["lesson_count"] == 3
        assert published["enrollment_count"] == 1
        drafts = (await author.get("/api/studio/courses?course_status=draft")).json()
        assert [item["title"] for item in drafts["items"]] == ["Autre"]
