"""Word overlap (Jaccard): the simplest content-based method.

Kept from the original project as a reference. The profile and each course
become sets of words; their similarity is the share of words in common::

    J(A, B) = |A ∩ B| / |A ∪ B|

No weighting: "python" counts as much as a rare, telling word, and a long
description dilutes the score.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, NotApplicable, Ranking, Scored, top_k
from .text import tokens
from .vectors import empty_profile_message


class Jaccard:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        source = str(parameters["profile_source"])
        words: set[str] = set()
        if source in ("both", "interests"):
            for interest in context.profile.interests:
                words |= set(tokens(interest))
        if source in ("both", "history"):
            for index, _ in context.history:
                item = context.items[index]
                words |= set(tokens(" ".join([item.title, item.topic, *item.tags])))
        if not words:
            raise NotApplicable(empty_profile_message(source))
        sets = [set(tokens(item.document)) for item in context.items]
        scores = [len(words & s) / len(words | s) if s else 0.0 for s in sets]
        positive = [i for i in context.candidates if scores[i] > 0]
        if not positive:
            raise NotApplicable("Aucun cours ne partage de mot avec ce profil.")
        ids = [item.id for item in context.items]
        entries = []
        for i in top_k(scores, positive, ids, limit):
            shared = sorted(words & sets[i])[:3]
            entries.append(Scored(i, scores[i], "Mots en commun : " + ", ".join(shared)))
        return Ranking(entries, "jaccard")
