import numpy as np

from fa_monbv.algorithms.budget import decide
from fa_monbv.mathematics.pareto import front


METHODS = ("mad", "mix", "switch")


def design(p, pool, matched=False):
    """Generate the fixed and early-stopping paths."""

    paths = {}

    for method in METHODS:

        for eps in (None, .05):

            log = [(0, True)]

            while True:

                reason, j, _ = decide(
                    p,
                    log,
                    policy=method,
                    budget=12,
                    epsilon=eps,
                )

                if reason != "capture":
                    break

                log.append((j, True))

            # Convert candidate indices to original image IDs
            ids = [
                pool[i] for i, _ in log
            ]

            if eps is None:

                if len(ids) != 12:
                    raise ValueError(
                        "Incomplete baseline"
                    )

                paths[method] = ids

            else:

                # Early stopping must preserve the original path
                if ids != paths[method][:len(ids)]:

                    raise ValueError(
                        "Prefix mismatch"
                    )

                paths[method + "_stop"] = ids

    # Additional comparisons at equal image counts
    if matched:

        sizes = {
            len(ids) for ids in paths.values()
        }

        for n in sorted(sizes - {12}):

            for method in METHODS:

                paths[f"{method}_first{n}"] = (
                    paths[method][:n]
                )

    return paths


def assess(scores, degrees, n):
    """Evaluate a reconstruction using nine held-out views."""

    x = np.asarray(scores, float)

    if (
        x.shape != (9,)
        or not ((0 <= x) & (x <= 100)).all()
    ):

        raise ValueError(
            "Expected nine IoU percentages"
        )

    return dict(
        n=n,
        degrees=float(degrees),
        mean=float(x.mean()),
        worst=float(x.min()),
        weak3=float(np.sort(x)[:3].mean()),
    )


def pareto(rows):
    """Identify non-dominated reconstruction strategies."""

    return front([
        [
            r["weak3"],
            r["mean"],
            -r["n"],
            -r["degrees"],
        ]
        for r in rows
    ]).tolist()