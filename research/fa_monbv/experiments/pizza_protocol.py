import numpy as np

from fa_monbv.algorithms.nbv05 import Policy
from fa_monbv.algorithms.robust import Robust


TEST = list(range(5, 90, 10))

POOL = [
    i
    for i in range(90)
    if i not in TEST
]


def select(angles, budget=12):

    a = np.asarray(
        angles,
        float,
    )

    if (
        a.shape != (81, 2)
        or not np.isfinite(a).all()
    ):
        raise ValueError(
            "Expected 81 finite azimuth/elevation pairs"
        )

    if (
        type(budget) is not int
        or not 2 <= budget <= 81
    ):
        raise ValueError("Invalid budget")

    p = Robust(a)

    m = Policy(a)

    plans = {}

    for key in (
        "mad",
        "support",
        "shape",
        "minimum",
        "tail",
        "mix",
        "rel",
        "mad_motion",
        "rel_motion",
    ):

        path = [0]

        while len(path) < budget:

            if key in (
                "rel",
                "mad_motion",
                "rel_motion",
            ):

                method = key.split("_")[0]

                j, _ = m.decide(
                    method,
                    path,
                    beta=0 if key == "rel" else .3,
                )

            else:

                j, _ = p.decide(
                    key,
                    path,
                    h=.2,
                )

            path.append(int(j))

        plans[key] = [
            POOL[j]
            for j in path
        ]

    az = dict(
        zip(
            POOL,
            a[:, 0],
        )
    )

    ids = [0]

    for k in range(1, budget):

        left = (
            i
            for i in POOL
            if i not in ids
        )

        ids.append(
            min(
                left,
                key=lambda i: abs(
                    (
                        az[i]
                        - az[0]
                        - 360 * k / budget
                        + 180
                    )
                    % 360
                    - 180
                ),
            )
        )

    plans["uniform"] = ids

    for i in range(3):

        rng = np.random.default_rng(
            42 + i
        )

        plans[f"random{i}"] = (
            [0]
            + rng.choice(
                POOL[1:],
                budget - 1,
                replace=False,
            ).tolist()
        )

    for path in plans.values():

        if (
            len(path) != budget
            or len(set(path)) != budget
            or path[0] != 0
            or not set(path) <= set(POOL)
        ):
            raise ValueError("Invalid selection")

    return plans