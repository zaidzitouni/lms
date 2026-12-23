"""What every algorithm receives and returns.

An algorithm is any object with a ``rank(context, limit, parameters)``
method. It sees the whole published catalogue (``context.items``, sorted by
id so that results never depend on database order) but may only return
*candidates*: courses the learner has not already enrolled in.

Ties are always broken by course id, so the same input gives the same
output: a requirement for the offline evaluation of step 11.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class Item:
    """A published course, as the recommenders see it.

    Only teaching metadata and aggregate counts: no media address and no
    learner identity ever reaches an algorithm.
    """

    id: str
    title: str
    #: Text used by content-based methods (see ``text.course_document``).
    document: str
    topic: str = ""
    tags: tuple[str, ...] = ()
    level: str = "beginner"
    published_at: datetime | None = None
    #: Distinct learners enrolled.
    learners: int = 0
    #: Age in days of each enrolment of the last year (for trending).
    enrolment_ages_days: tuple[float, ...] = ()
    #: "Utile ?" answers on the course's lessons.
    useful: int = 0
    not_useful: int = 0


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    """A course in the learner's past, with how much it says about them."""

    item_id: str
    weight: float
    #: French phrase completing "… que vous ___": "suivez", "avez terminé"…
    relation: str = "suivez"


@dataclass(frozen=True, slots=True)
class Profile:
    """What is known about the learner."""

    interests: tuple[str, ...] = ()
    history: tuple[HistoryEntry, ...] = ()
    #: Courses never to recommend: already enrolled, or authored.
    exclude: frozenset[str] = frozenset()
    level: str | None = None
    #: Per-learner seed for the random baseline (stable across visits).
    seed: int = 0


@dataclass(frozen=True)
class Context:
    items: tuple[Item, ...]
    profile: Profile
    now: datetime

    def __post_init__(self) -> None:
        ids = [item.id for item in self.items]
        if ids != sorted(ids):
            raise ValueError("items must be sorted by id")

    @cached_property
    def index(self) -> dict[str, int]:
        return {item.id: position for position, item in enumerate(self.items)}

    @cached_property
    def documents(self) -> tuple[str, ...]:
        return tuple(item.document for item in self.items)

    @cached_property
    def candidates(self) -> list[int]:
        """Indices of the items that may be recommended, in id order."""
        excluded = self.profile.exclude
        return [i for i, item in enumerate(self.items) if item.id not in excluded]

    @cached_property
    def history(self) -> list[tuple[int, HistoryEntry]]:
        """History entries whose course is still in the catalogue."""
        return [
            (self.index[entry.item_id], entry)
            for entry in self.profile.history
            if entry.item_id in self.index
        ]


@dataclass(frozen=True, slots=True)
class Scored:
    """One recommended course."""

    index: int
    score: float
    #: Why, in French, for the learner.
    reason: str
    #: Extra numbers shown in the lab (MMR score, partial scores…).
    details: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class Ranking:
    entries: list[Scored]
    #: Id of the algorithm that actually produced the list.
    algorithm: str
    metadata: dict[str, Any] = field(default_factory=dict)


class NotApplicable(Exception):
    """The algorithm cannot rank for this profile; the message says why, in French.

    The service then falls back to popularity and shows the message.
    """


class ModelUnavailable(Exception):
    """The semantic model is not installed or not prepared (French message)."""


class Algorithm(Protocol):
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking: ...


def top_k(scores: Sequence[float], indices: Sequence[int], ids: Sequence[str], k: int) -> list[int]:
    """The ``k`` best indices by score, ties broken by id (deterministic)."""
    return sorted(indices, key=lambda i: (-scores[i], ids[i]))[:k]


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    """``plural(1, "apprenant")`` -> "1 apprenant"; 2 -> "2 apprenants"."""
    word = singular if count <= 1 else (plural_form or singular + "s")
    return f"{count} {word}"
