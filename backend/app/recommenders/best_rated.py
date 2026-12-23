"""Best rated: courses whose lessons learners find useful.

The "Utile ?" answers of step 7 give, per course, ``u`` useful and ``n``
not-useful answers. The raw ratio ``u / (u + n)`` would put a course with a
single "utile" above one with 95 out of 100. A Bayesian average pulls small
samples towards the catalogue-wide ratio ``r``, as if each course started
with ``m`` imaginary answers::

    score = (u + m · r) / (u + n + m)
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, NotApplicable, Ranking, Scored, plural, top_k


class BestRated:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        prior_weight = float(parameters["prior_weight"])
        useful = sum(item.useful for item in context.items)
        total = useful + sum(item.not_useful for item in context.items)
        if total == 0:
            raise NotApplicable("Aucun avis « Utile ? » n’a encore été donné.")
        prior = useful / total
        scores = [
            (item.useful + prior_weight * prior) / (item.useful + item.not_useful + prior_weight)
            for item in context.items
        ]
        ids = [item.id for item in context.items]
        order = top_k(scores, context.candidates, ids, limit)
        return Ranking([self._scored(context, i, scores[i]) for i in order], "best_rated")

    @staticmethod
    def _scored(context: Context, index: int, score: float) -> Scored:
        item = context.items[index]
        answers = item.useful + item.not_useful
        if answers == 0:
            reason = "Pas encore d’avis"
        else:
            reason = (
                f"{round(100 * item.useful / answers)} % d’avis « utile » "
                f"({plural(answers, 'avis', 'avis')})"
            )
        return Scored(index, score, reason, {"answers": float(answers)})
