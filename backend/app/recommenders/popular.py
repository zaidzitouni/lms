"""Popularity: the courses followed by the most learners.

Not personalised, and that is the point: it is the reference every other
method must beat, and the fallback when nothing is known about a learner.
Counting distinct enrolled learners (not views) resists one person
reloading a page.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, Ranking, Scored, plural, top_k


class Popular:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        counts = [float(item.learners) for item in context.items]
        ids = [item.id for item in context.items]
        order = top_k(counts, context.candidates, ids, limit)
        return Ranking(
            [Scored(i, counts[i], reason(context.items[i].learners)) for i in order], "popular"
        )


def reason(learners: int) -> str:
    if learners == 0:
        return "Au catalogue : soyez parmi les premiers à le suivre"
    return f"Suivi par {plural(learners, 'apprenant')}"
