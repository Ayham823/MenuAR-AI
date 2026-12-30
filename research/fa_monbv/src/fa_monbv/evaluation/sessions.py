"""NBV-04. Fixed budget, perfect poses, all captures accepted."""
from time import perf_counter_ns
import numpy as np
from fa_monbv.evaluation.visibility import fixed_target, measure


def auc(curve):
    c = np.asarray(curve, float)
    if c.ndim != 1 or len(c) < 2 or not ((0 <= c) & (c <= 1)).all():
        raise ValueError("Invalid coverage curve")
    return float(((c[:-1] + c[1:]) / 2).mean())


def run(plan, method, start, masks, weights, observe, *,
        budget=12, seed=42, beta=1.):
    n = len(plan.p)
    if len(start) != 2 or len(set(start)) != 2 or not 2 < budget <= n:
        raise ValueError("Invalid start or budget")
    if min(start) < 0 or max(start) >= n or len(masks) != n:
        raise ValueError("Invalid index or reference")
    omega = fixed_target(masks)
    mass = weights[omega].sum()
    past = list(start)
    seen = masks[past].any(axis=0)
    curve = [float(weights[seen].sum() / mass)]
    log = []
    ratios = []

    def reveal(i):
        if method == "shape" and plan.el[i] <= 30:
            value = observe(i)
            if value is not None:
                ratios.append(value)

    for i in past:
        reveal(i)
    while len(past) < budget:
        h = float(np.clip(np.median(ratios), 0, 1)) if ratios else None
        left = plan.available(past)
        raw, ms = None, None
        if method != "oracle":
            t = perf_counter_ns()
            j, raw = plan.decide(method, tuple(past), h=h, beta=beta, seed=seed)
            ms = (perf_counter_ns() - t) / 1e6

        gains = ((masks & ~seen) * weights).sum(axis=1) / mass
        if method == "oracle":
            j = plan.pick(gains, past)
        if j not in left:
            raise ValueError("Illegal choice")
        before, gain, after = measure(seen, masks[j], omega, weights)
        if not np.allclose([before, gain, after],
                           [curve[-1], gains[j], before + gain], atol=1e-12, rtol=0):
            raise ArithmeticError("Coverage inconsistency")
        log.append(dict(j=j, h=h, gain=gain, predicted_gain=None,
                        regret=float(gains[left].max() - gain),
                        move=float(plan.dist[past[-1], j]), ms=ms,
                        left=left.tolist(), reference=gains[left].tolist(),
                        raw=None if raw is None else raw[left].tolist()))
        seen |= masks[j]
        past.append(j)
        curve.append(after)
        if len(past) < budget:
            reveal(j)
    return dict(path=past, curve=curve, auc=auc(curve), steps=log)