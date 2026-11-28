"""Error handling: every error a user can see is in French and well-shaped."""

from collections.abc import AsyncIterator
from typing import Annotated, Literal

import pytest
from fastapi import FastAPI, Query
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.core import messages
from app.core.errors import ConflictError, NotFoundError, install_exception_handlers
from app.core.validation_fr import format_number, translate_message

pytestmark = pytest.mark.anyio


# ---------------------------------------------------------------------------
# A small, self-contained app exercising typical validation rules
# ---------------------------------------------------------------------------


class Lesson(BaseModel):
    title: str = Field(min_length=1, max_length=80)


class CourseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    contact: EmailStr
    level: Literal["debutant", "intermediaire", "avance"]
    weight: float = Field(ge=0.5, le=1)
    lessons: list[Lesson] = Field(default_factory=list, max_length=2)
    code: str = ""

    @field_validator("code")
    @classmethod
    def code_is_upper(cls, value: str) -> str:
        if value != value.upper():
            raise ValueError("Le code doit être en majuscules.")
        return value


def build_demo_app() -> FastAPI:
    demo = FastAPI()
    install_exception_handlers(demo)

    @demo.post("/courses")
    async def create_course(course: CourseIn) -> CourseIn:
        return course

    @demo.get("/search")
    async def search(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict[str, int]:
        return {"limit": limit}

    @demo.get("/missing")
    async def missing() -> None:
        raise NotFoundError()

    @demo.get("/conflict")
    async def conflict() -> None:
        raise ConflictError("Ce titre est déjà utilisé.", code="duplicate_title")

    @demo.get("/crash")
    async def crash() -> None:
        raise RuntimeError("secret internal detail")

    return demo


@pytest.fixture
async def demo_client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=build_demo_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


VALID = {"title": "Python", "contact": "prof@example.com", "level": "debutant", "weight": 0.7}


def messages_by_field(body: dict[str, object]) -> dict[str, str]:
    errors = body["errors"]
    assert isinstance(errors, list)
    return {error["field"]: error["message"] for error in errors}


# ---------------------------------------------------------------------------
# Validation errors (422)
# ---------------------------------------------------------------------------


async def test_valid_payload_passes(demo_client: AsyncClient) -> None:
    response = await demo_client.post("/courses", json=VALID)
    assert response.status_code == 200


async def test_missing_fields_are_reported_in_french(demo_client: AsyncClient) -> None:
    response = await demo_client.post("/courses", json={})
    body = response.json()

    assert response.status_code == 422
    assert body["detail"] == messages.VALIDATION_FAILED
    assert body["code"] == "validation_error"
    assert messages_by_field(body) == {
        "title": "Ce champ est obligatoire.",
        "contact": "Ce champ est obligatoire.",
        "level": "Ce champ est obligatoire.",
        "weight": "Ce champ est obligatoire.",
    }
    assert {error["location"] for error in body["errors"]} == {"body"}


async def test_constraint_messages(demo_client: AsyncClient) -> None:
    payload = {
        "title": "Py",
        "contact": "not-an-email",
        "level": "expert",
        "weight": 0.2,
        "lessons": [{"title": ""}, {"title": "ok"}, {"title": "trop"}],
        "code": "abc",
        "unexpected": True,
    }
    response = await demo_client.post("/courses", json=payload)
    found = messages_by_field(response.json())

    assert found["title"] == "Ce champ doit contenir au moins 3 caractères."
    assert found["contact"] == "L’adresse e-mail est invalide."
    assert found["level"] == (
        "Valeur non autorisée. Valeurs possibles : 'debutant', 'intermediaire' ou 'avance'."
    )
    assert found["weight"] == "La valeur doit être supérieure ou égale à 0,5."
    assert found["lessons"] == "Au plus 2 éléments autorisés."
    assert found["code"] == "Le code doit être en majuscules."
    assert found["unexpected"] == "Ce champ n’est pas autorisé."


async def test_nested_field_path_and_empty_string(demo_client: AsyncClient) -> None:
    payload = {**VALID, "lessons": [{"title": "ok"}, {"title": ""}]}
    found = messages_by_field((await demo_client.post("/courses", json=payload)).json())
    assert found == {"lessons.1.title": "Ce champ ne peut pas être vide."}


async def test_query_parameter_errors(demo_client: AsyncClient) -> None:
    response = await demo_client.get("/search", params={"limit": "abc"})
    (error,) = response.json()["errors"]
    assert error == {
        "location": "query",
        "field": "limit",
        "message": "Un nombre entier est attendu.",
        "type": "int_parsing",
    }

    response = await demo_client.get("/search", params={"limit": 500})
    assert response.json()["errors"][0]["message"] == (
        "La valeur doit être inférieure ou égale à 100."
    )


async def test_malformed_json(demo_client: AsyncClient) -> None:
    response = await demo_client.post(
        "/courses", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["errors"][0]["message"] == (
        "Le corps de la requête n’est pas un JSON valide."
    )


# ---------------------------------------------------------------------------
# Application and framework errors
# ---------------------------------------------------------------------------


async def test_app_errors_use_default_or_custom_message(demo_client: AsyncClient) -> None:
    response = await demo_client.get("/missing")
    assert response.status_code == 404
    assert response.json() == {"detail": messages.NOT_FOUND, "code": "not_found"}

    response = await demo_client.get("/conflict")
    assert response.status_code == 409
    assert response.json() == {"detail": "Ce titre est déjà utilisé.", "code": "duplicate_title"}


async def test_unhandled_error_hides_internals(demo_client: AsyncClient) -> None:
    response = await demo_client.get("/crash")
    assert response.status_code == 500
    assert response.json() == {"detail": messages.INTERNAL_ERROR, "code": "internal_error"}
    assert "secret" not in response.text


async def test_framework_errors_are_translated(client: AsyncClient) -> None:
    """Uses the real application: unknown route and wrong HTTP method."""
    response = await client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json() == {"detail": messages.NOT_FOUND, "code": "not_found"}

    response = await client.post("/api/health")
    assert response.status_code == 405
    assert response.json()["detail"] == messages.METHOD_NOT_ALLOWED


# ---------------------------------------------------------------------------
# Unit tests of the translation helpers
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"), [(0.5, "0,5"), (2.0, "2"), (10, "10"), (1.25, "1,25")]
)
def test_format_number(value: float, expected: str) -> None:
    assert format_number(value) == expected


def test_singular_and_plural() -> None:
    assert translate_message("string_too_short", {"min_length": 2}) == (
        "Ce champ doit contenir au moins 2 caractères."
    )
    assert translate_message("string_too_long", {"max_length": 1}) == (
        "Ce champ doit contenir au plus 1 caractère."
    )


def test_unknown_type_and_bad_context_fall_back_safely() -> None:
    assert translate_message("brand_new_pydantic_type", {}) == "La valeur est invalide."
    assert translate_message("greater_than", {}) == "La valeur est invalide."
