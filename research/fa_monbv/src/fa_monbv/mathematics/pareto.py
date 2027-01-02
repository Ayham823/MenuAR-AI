import numpy as np


def front(x):
    x = np.asarray(x, float)

    if (
        x.ndim != 2
        or not x.size
        or not np.isfinite(x).all()
    ):
        raise ValueError("Invalid objectives")

    return np.array(
        [
            not (
                (x >= r).all(1)
                & (x > r).any(1)
            ).any()
            for r in x
        ]
    )


def crossing(dp, dc):
    if dp + dc == 0:
        return None

    z = dp / (dp + dc)

    return z if 0 <= z <= 1 else None
