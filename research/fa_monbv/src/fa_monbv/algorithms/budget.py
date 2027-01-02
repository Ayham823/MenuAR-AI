import numpy as np

from fa_monbv.algorithms.robust import lower_tail


def remaining_bound(k, accepted, b):
    """Upper bound on future Mix improvement."""

    # Current directional support
    d = k[list(accepted)].max(axis=0)

    # Maximum attainable directional support
    ceiling = k.max(axis=0)

    # First upper bound
    gap = 0.5 * (
        (ceiling - d).mean()
        + lower_tail(ceiling, .2)
        - lower_tail(d, .2)
    )

    # Lower-tail weights
    mass = .2 * d.size

    w = np.empty_like(d, dtype=float)

    w[np.argsort(d)] = (
        np.clip(
            mass - np.arange(d.size),
            0,
            1,
        ) / mass
    )

    # Combined weights
    a = .5 * (1 / d.size + w)

    # Upper contribution of every candidate
    upper = np.maximum(k - d, 0) @ a

    # Budget-limited upper bound
    top = np.sort(upper)[::-1][:b].sum()

    return float(max(0, min(gap, top)))


def decide(
    p,
    log,
    *,
    budget=12,
    epsilon=None,
    min_ok=4,
    max_move=180.,
    current=None,
    policy="mix",
):
    """Choose the next viewpoint or return a stopping reason."""

    if policy not in ("mix", "mad", "switch"):
        raise ValueError("Invalid policy")

    def valid(i):
        return (
            isinstance(i, (int, np.integer))
            and not isinstance(i, bool)
            and 0 <= i < len(p.p)
        )

    if (
        type(budget) is not int
        or not 1 <= len(log) <= budget
        or type(min_ok) is not int
        or min_ok < 1
        or not 0 <= max_move <= 180
        or (
            epsilon is not None
            and not 0 <= epsilon <= 1
        )
    ):
        raise ValueError("Invalid budget or limits")

    if any(
        not valid(i) or type(ok) is not bool
        for i, ok in log
    ):
        raise ValueError("Invalid attempt")

    # Only successful captures provide information
    accepted = [
        i for i, ok in log if ok
    ]

    last, success = log[-1]

    here = last if current is None else current

    if (
        not valid(here)
        or not log[0][1]
        or len(set(accepted)) != len(accepted)
    ):
        raise ValueError("Invalid state")

    # Remaining attempts
    b = budget - len(log)

    if not b:
        return "budget", None, 0.

    # Unobserved candidate viewpoints
    left = p.available(accepted)

    if not len(left):
        return "exhausted", None, 0.

    # Compute remaining utility upper bound
    bound = remaining_bound(
        p.k,
        accepted,
        b,
    )

    # Avoid immediately repeating a failed capture
    if not success:
        left = left[left != last]

    # Apply hard movement constraint
    move = p.dist[here]

    ids = left[
        move[left] <= max_move + 1e-10
    ]

    if not len(ids):
        return "blocked", None, bound

    # Early stopping
    if (
        epsilon is not None
        and len(accepted) >= min_ok
        and bound <= epsilon
    ):
        return "low_return", None, bound

    # Select active policy
    method = policy

    if policy == "switch":

        method = (
            "mad"
            if 2 * len(accepted) < budget
            else "mix"
        )

    # Compute candidate scores
    _, scores = p.decide(
        method,
        accepted,
    )

    # Maximize score, then minimize movement
    order = np.lexsort((
        p.tie[ids],
        move[ids].round(10),
        -scores[ids].round(12),
    ))

    return (
        "capture",
        int(ids[order[0]]),
        bound,
    )