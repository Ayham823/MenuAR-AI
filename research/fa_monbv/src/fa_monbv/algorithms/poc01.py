"""PoC-01. Public geometry, manual intent, and an independent toy case."""

import numpy as np


def explain(plan, past):
    _, score = plan.decide("support", past)

    best = plan.k[list(past)].max(axis=0)

    total = plan.k.mean(axis=1)

    overlap = np.minimum(
        plan.k,
        best,
    ).mean(axis=1)

    return total, overlap, score


def guided(plan, past, target):
    j, scores = plan.decide("support", past)

    if target is None:
        return j, False

    if target == "cheese":
        allowed = plan.el <= 20

    elif target == "bun-top":
        allowed = plan.el >= 50

    else:
        raise ValueError("Unknown manual target")

    if not allowed[plan.available(past)].any():
        return j, False

    return plan.pick(
        np.where(allowed, scores, -np.inf),
        past,
    ), True


def cheese_demo(budget):
    """Synthetic: L and R form the only valid pair for one cheese landmark."""

    if type(budget) is not int or budget < 0:
        raise ValueError("Invalid budget")

    utility = {
        "T": 20,
        "L": 12,
        "R": 9,
    }

    required = {"L", "R"}

    slack = budget - len(required)

    after = {
        v: budget - 1 - len(required - {v})
        for v in utility
    }

    legal = [
        v
        for v in utility
        if after[v] >= 0
    ]

    greedy = (
        max(utility, key=utility.get)
        if budget
        else None
    )

    choice = max(
        legal,
        key=utility.get,
        default=None,
    )

    return dict(
        slack=slack,
        after=after,
        greedy=greedy,
        choice=choice,
        utility=utility,
    )