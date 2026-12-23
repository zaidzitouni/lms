"""Newest: the most recently published courses.

A simple answer to the "cold start" of new courses, which no learner has
followed yet and which popularity therefore never shows.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, Ranking, Scored, plural, top_k


class Newest:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        # Unpublished dates (should not happen for a published course) sort last.
        stamps = [
            item.published_at.timestamp() if item.published_at else float("-inf")
            for item in context.items
        ]
        ids = [item.id for item in context.items]
        order = top_k(stamps, context.candidates, ids, limit)
        entries = []
        for i in order:
            published = context.items[i].published_at
            days = (context.now - published).days if published else None
            # Freshness in ]0, 1]: 1 today, 0.5 yesterday, 0.1 nine days ago…
            entries.append(Scored(i, 1 / (1 + max(days or 0, 0)), reason(days)))
        return Ranking(entries, "newest")


def reason(days: int | None) -> str:
    if days is None:
        return "Au catalogue"
    if days <= 0:
        return "Publié aujourd’hui"
    return f"Publié il y a {plural(days, 'jour')}"
