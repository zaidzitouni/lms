"""Trending: courses gaining learners now.

Each enrolment of the last ``window`` days counts, and counts less as it
ages: an enrolment ``a`` days old weighs ``0.5^(a / half_life)``. A course
with ten enrolments this week thus outranks one with fifty last year, which
popularity would favour forever.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, NotApplicable, Ranking, Scored, plural, top_k


class Trending:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        window = float(parameters["window_days"])
        half_life = float(parameters["half_life_days"])
        scores, recent = [], []
        for item in context.items:
            ages = [age for age in item.enrolment_ages_days if age <= window]
            scores.append(sum(0.5 ** (age / half_life) for age in ages))
            recent.append(len(ages))
        if not any(scores[i] > 0 for i in context.candidates):
            raise NotApplicable(f"Aucune inscription ces {int(window)} derniers jours.")
        ids = [item.id for item in context.items]
        order = [i for i in top_k(scores, context.candidates, ids, limit) if scores[i] > 0]
        return Ranking(
            [
                Scored(
                    i,
                    scores[i],
                    f"{plural(recent[i], 'inscription')} ces {int(window)} derniers jours",
                    {"recent_enrolments": float(recent[i])},
                )
                for i in order
            ],
            "trending",
        )
