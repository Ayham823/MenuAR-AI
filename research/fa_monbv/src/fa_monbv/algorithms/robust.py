import numpy as np

from fa_monbv.algorithms.nbv04 import Planner


def lower_tail(x, alpha):
    x = np.asarray(x, float)

    if (
        not x.ndim
        or not x.shape[-1]
        or not np.isfinite(x).all()
        or not 0 < alpha <= 1
    ):
        raise ValueError("Invalid tail inputs")

    y = np.sort(x, axis=-1)

    mass = alpha * y.shape[-1]

    w = np.clip(
        mass - np.arange(y.shape[-1]),
        0,
        1,
    )

    return (y * w).sum(axis=-1) / mass


class Robust(Planner):

    def decide(
        self,
        method,
        history,
        **kw,
    ):
        if method not in (
            "minimum",
            "tail",
            "mix",
        ):
            return super().decide(
                method,
                history,
                **kw,
            )

        h = np.asarray(history)

        if (
            h.ndim != 1
            or not h.size
            or h.dtype.kind not in "iu"
            or h.min() < 0
            or h.max() >= len(self.p)
        ):
            raise ValueError("Invalid history")

        before = self.k[h].max(axis=0)

        after = np.maximum(
            self.k,
            before,
        )

        if method == "minimum":

            score = (
                after.min(axis=1)
                - before.min()
            )

        else:

            score = (
                lower_tail(after, .2)
                - lower_tail(before, .2)
            )

            if method == "mix":

                score = .5 * (
                    score
                    + (after - before).mean(axis=1)
                )

        return self.pick(
            score,
            history,
        ), score