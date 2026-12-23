"""Random: a uniformly shuffled catalogue.

Useless to a learner, essential to an evaluation: any method worth keeping
must do clearly better than chance (step 11). The shuffle is seeded by the
learner and by the ``seed`` parameter, so a learner sees the same list on
every visit and an experiment can be repeated exactly.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from .base import Context, Ranking, Scored


class RandomBaseline:
    def rank(self, context: Context, limit: int, parameters: Mapping[str, Any]) -> Ranking:
        rng = np.random.default_rng([context.profile.seed, int(parameters["seed"])])
        order = [context.candidates[i] for i in rng.permutation(len(context.candidates))][:limit]
        return Ranking(
            [Scored(i, 0.0, "Choisi au hasard (méthode de référence)") for i in order], "random"
        )
