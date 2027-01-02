import numpy as np

from fa_monbv.algorithms.nbv05 import Policy
from fa_monbv.algorithms.robust import Robust


METHODS = (
    "uniform_az",
    "mad",
    "support",
    "shape",
    "rel",
    "mad_motion",
    "rel_motion",
    "minimum",
    "tail",
    "mix",
)


def paths(
    poses,
    start,
    budget=12,
    h=.2,
):
    ids = sorted(poses)

    if (
        len(start) != 2
        or len(set(start)) != 2
        or not set(start) <= set(ids)
        or not 2 < budget <= len(ids)
    ):
        raise ValueError(
            "Invalid start or budget"
        )

    angles = [
        poses[i]
        for i in ids
    ]

    p = Robust(angles)

    m = Policy(angles)

    initial = [
        ids.index(i)
        for i in start
    ]

    result = {}

    for key in (
        *METHODS,
        "random0",
        "random1",
        "random2",
    ):

        path = initial.copy()

        while len(path) < budget:

            if key.startswith("random"):

                j, _ = p.decide(
                    "random",
                    path,
                    seed=42 + int(key[-1]),
                )

            elif key == "uniform_az":

                step = len(path) - 1

                target = (
                    p.az[initial[0]]
                    + 360 * step / (budget - 1)
                )

                gap = abs(
                    (p.az - target + 180)
                    % 360
                    - 180
                )

                j = p.pick(
                    -gap,
                    path,
                )

            elif key in (
                "rel",
                "mad_motion",
                "rel_motion",
            ):

                method = key.split("_")[0]

                weight = (
                    0
                    if key == "rel"
                    else .3
                )

                j, _ = m.decide(
                    method,
                    path,
                    beta=weight,
                )

            else:

                j, _ = p.decide(
                    key,
                    path,
                    h=h,
                )

            path.append(j)

        result[key] = [
            ids[j]
            for j in path
        ]

    return result