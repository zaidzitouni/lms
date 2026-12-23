"""Running an algorithm: validation, fallback, filling, timing.

``recommend`` is what the API and, in step 11, the evaluation call. It
guarantees, whatever the algorithm:

* parameters are checked against the algorithm's declaration;
* only candidates are returned (never an enrolled or authored course), each
  at most once;
* when the algorithm cannot rank (empty profile, no common word, model not
  ready), popularity takes over and ``fallback`` says why, in French;
* with ``fill``, a list shorter than ``limit`` is completed by popularity,
  each added course marked as such. Learners see full lists; evaluations
  turn filling off to measure the algorithm alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from time import perf_counter
from typing import Any

from .base import Context, ModelUnavailable, NotApplicable, Ranking, Scored
from .parameters import InvalidParameters, validate
from .registry import FALLBACK_ALGORITHM, REGISTRY, Spec

MAX_LIMIT = 50


class UnknownAlgorithm(KeyError):
    pass


@dataclass(frozen=True)
class Result:
    algorithm: str
    version: str
    #: Algorithm that produced the list (differs on fallback).
    effective_algorithm: str
    #: Why the requested algorithm was replaced, in French.
    fallback: str | None
    parameters: dict[str, Any]
    entries: list[Scored]
    #: Index -> True when the course was added by filling.
    filled: frozenset[int]
    elapsed_ms: float
    metadata: dict[str, Any]


def spec_of(algorithm: str) -> Spec:
    try:
        return REGISTRY[algorithm]
    except KeyError:
        raise UnknownAlgorithm(algorithm) from None


def check_parameters(algorithm: str, parameters: Mapping[str, Any] | None) -> dict[str, Any]:
    return validate(spec_of(algorithm).parameters, parameters)


def recommend(
    algorithm: str,
    context: Context,
    *,
    limit: int = 6,
    parameters: Mapping[str, Any] | None = None,
    fill: bool = True,
) -> Result:
    spec = spec_of(algorithm)
    if not 1 <= limit <= MAX_LIMIT:
        raise InvalidParameters(f"Le nombre de recommandations doit être entre 1 et {MAX_LIMIT}.")
    checked = validate(spec.parameters, parameters)
    if "candidate_pool" in checked and checked["candidate_pool"] < limit:
        raise InvalidParameters("Le nombre de candidats MMR doit être au moins égal à K.")

    started = perf_counter()
    fallback: str | None = None
    if not context.candidates:
        ranking = Ranking([], algorithm)
    else:
        try:
            ranking = spec.algorithm.rank(context, limit, checked)
        except (NotApplicable, ModelUnavailable) as reason:
            fallback = str(reason)
            ranking = _popular(context, limit)

    entries = _unique_candidates(context, ranking.entries)[:limit]
    filled: set[int] = set()
    if fill and len(entries) < limit:
        present = {entry.index for entry in entries}
        for extra in _popular(context, limit + len(present)).entries:
            if len(entries) >= limit:
                break
            if extra.index not in present:
                entries.append(extra)
                filled.add(extra.index)
                present.add(extra.index)

    return Result(
        algorithm=algorithm,
        version=spec.version,
        effective_algorithm=ranking.algorithm,
        fallback=fallback,
        parameters=checked,
        entries=entries,
        filled=frozenset(filled),
        elapsed_ms=round((perf_counter() - started) * 1000, 2),
        metadata=ranking.metadata,
    )


def _popular(context: Context, limit: int) -> Ranking:
    return REGISTRY[FALLBACK_ALGORITHM].algorithm.rank(context, limit, {})


def _unique_candidates(context: Context, entries: list[Scored]) -> list[Scored]:
    """A safety net: algorithms should already respect this."""
    allowed = set(context.candidates)
    seen: set[int] = set()
    kept = []
    for entry in entries:
        if entry.index in allowed and entry.index not in seen:
            seen.add(entry.index)
            kept.append(entry)
    return kept


__all__ = [
    "InvalidParameters",
    "Result",
    "UnknownAlgorithm",
    "check_parameters",
    "recommend",
    "spec_of",
]
