import numpy as np


def features(p, past, target="cheese"):
    h = np.asarray(past)

    if (
        h.ndim != 1
        or not h.size
        or h.dtype.kind not in "iu"
        or h.min() < 0
        or h.max() >= len(p.p)
        or len(np.unique(h)) != len(h)
    ):
        raise ValueError("Invalid history")

    mu = {
        "cheese": 10,
        "patty": 15,
        "bun-top": 65,
    }[target]

    d = p.dist[:, h]

    raw = np.maximum(
        p.k - p.k[h].max(0),
        0,
    ).mean(1)

    total = p.k.mean(1)

    if (total <= 0).any():
        raise ValueError("Undefined relative support")

    q = np.exp(
        -0.5 * ((d - 30) / 20) ** 2
    ).max(1)

    food = np.exp(
        -0.5 * ((p.el - mu) / 20) ** 2
    )

    return np.column_stack(
        (
            raw,
            raw / total,
            d.min(1) / 180,
            q,
            food,
            1 - d[:, -1] / 180,
        )
    )