import numpy as np

from fa_monbv.algorithms.nbv04 import ratio
from fa_monbv.algorithms.robust import Robust


def height_proxy(r, el):

    if r is None or not 0 <= el <= 55:
        return None

    if not np.isfinite(r) or r <= 0:
        raise ValueError("Invalid ratio")

    e = np.radians(el)

    z = (
        r * r - np.sin(e) ** 2
    ) / np.cos(e) ** 2

    return float(
        np.sqrt(
            np.clip(z, 0, 1)
        )
    )


class Adaptive(Robust):

    def __init__(self, poses, observe):

        super().__init__(poses)

        self.observe = observe

        self.cache = {}

        self.trace = []


    def decide(
        self,
        method,
        history,
        **kw,
    ):

        if method not in (
            "side05",
            "adaptive",
        ):
            return super().decide(
                method,
                history,
                **kw,
            )

        h = .5

        if method == "adaptive":

            for j in history:

                if (
                    j not in self.cache
                    and self.el[j] <= 55
                ):

                    self.cache[j] = height_proxy(
                        ratio(self.observe(j)),
                        self.el[j],
                    )

            valid = [
                self.cache[j]
                for j in history
                if self.cache.get(j) is not None
            ]

            h = (
                float(np.median(valid))
                if valid
                else 0.
            )

        self.trace.append(h)

        _, mean = super().decide(
            "shape",
            history,
            h=h,
        )

        _, tail = super().decide(
            "tail",
            history,
        )

        score = (mean + tail) / 2

        return self.pick(
            score,
            history,
        ), score


def stable_until(poses, path):

    p = Robust(poses)

    bound = np.inf

    for t, j in enumerate(
        path[1:],
        1,
    ):

        before = p.k[
            path[:t]
        ].max(0)

        extra = np.maximum(
            p.k - before,
            0,
        )

        a = extra.mean(1)

        b = (
            extra * p.side
        ).mean(1)

        for i in p.available(path[:t]):

            if b[i] > b[j]:

                bound = min(
                    bound,
                    (a[j] - a[i])
                    / (b[i] - b[j]),
                )

    return float(bound)