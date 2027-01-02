import numpy as np

from fa_monbv.algorithms.nbv04 import Planner
from fa_monbv.mathematics.objectives import features


BASE = {
    "raw": (1, 0, 0, 0, 0),

    "rel": (0, 1, 0, 0, 0),

    "mad": (0, 0, 1, 0, 0),

    "V2": (0, .8, 0, .2, 0),

    "V3": (0, .6, .2, .2, 0),

    "V4": (0, .45, .15, .15, .25),
}


class Policy(Planner):

    def decide(
        self,
        method,
        history,
        *,
        beta=0.,
        target="cheese",
        **kw,
    ):
        if not 0 <= beta <= 1:
            raise ValueError("Invalid motion weight")

        x = features(
            self,
            history,
            target,
        )

        w = np.r_[
            (1 - beta) * np.array(BASE[method]),
            beta,
        ]

        score = x @ w

        return self.pick(
            score,
            history,
        ), score