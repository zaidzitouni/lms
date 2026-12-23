"""TF-IDF and cosine similarity: the lexical reference.

Courses and interests become TF-IDF vectors over the catalogue's vocabulary
(see ``lexical.py``); courses are ranked by cosine with the learner's profile
vector (see ``vectors.py``). Fast, explainable, and strong when learners and
authors use the same words; blind to synonyms ("IA" and "intelligence
artificielle" share nothing).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .base import Context, NotApplicable, Ranking
from .lexical import lexical_index
from .vectors import Space, rank_in_space


def lexical_space(context: Context) -> Space:
    index = lexical_index(context.documents)
    if index is None:
        raise NotApplicable("Le catalogue ne contient aucun mot exploitable.")
    return Space(index.matrix, index.embed)


class Tfidf:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        return rank_in_space(
            context, lexical_space(context), algorithm="tfidf", limit=limit, parameters=parameters
        )
