"""Synthetic burger comparison. Run with python -m fa_monbv.simulation.budget_demo."""

import random
from fractions import Fraction
from itertools import combinations, product
from math import isclose, isfinite, radians, sin

from fa_monbv.algorithms.budget import State, plan, supported

SITES = ("O", "P", "A", "B", "C")
BASE = frozenset("OP")
ANGLE = dict(O=0, P=20, A=40, B=-20, C=-40, D=60)
PRIOR = {"cheese": frozenset("BC"), "tomato": frozenset("A")}
METHODS = ("fixed", "random", "coverage", "uncertainty", "greedy", "protected")
PROFILES = ("instant", "weighted")
CASES = ("normal", "hidden", "broken", "both")
SEED = 0

# Authored inputs in the order geometry, scale, texture, coverage, semantics.
WEIGHTS = (0.25, 0.15, 0.15, 0.20, 0.25)
GAINS = {"A": (90, 80, 90, 80, 20), "B": (60, 50, 60, 70, 100), "C": (70, 70, 80, 80, 70)}
INSTANT = {"A": 90, "B": 60, "C": 85}


def weighted_score(gains, weights=WEIGHTS, cost=0, penalty=1):
    values = (*weights, *gains, cost, penalty)
    if not all(type(x) in (int, float) and isfinite(x) for x in values):
        raise ValueError("Expected finite scoring inputs")
    if len(weights) != 5 or min(weights) < 0 or not isclose(sum(weights), 1, abs_tol=1e-8):
        raise ValueError("Five nonnegative normalized weights required")
    if cost < 0 or penalty < 0:
        raise ValueError("Cost and penalty must be nonnegative")
    gain = sum(w * g for w, g in zip(weights, gains, strict=True))
    return round(gain - penalty * cost, 8)


def initial(budget, both=False, mask_suite=False):
    observed = {"cheese": frozenset("O")}
    if both or mask_suite:
        observed["tomato"] = frozenset("P" if mask_suite else "O")
    return State(BASE, BASE, observed, budget)


def gap(a, b):
    return abs((ANGLE[a] - ANGLE[b] + 180) % 360 - 180)


def pair(patch, a, b):
    return 30 <= gap(a, b) <= 60


def links(sites):
    def moves(attempted, registered):
        return [
            site
            for site in sites
            if site not in attempted and any(gap(site, anchor) <= 25 for anchor in registered)
        ]

    return moves


def decide(state, forecast, scores, sites=SITES):
    return plan(
        state, sites=sites, forecast=forecast, allowed=links(sites), pair=pair, utility=scores
    )


def coverage(state, site):
    """Count new 5-degree samples inside a 15-degree half-width."""
    return sum(
        abs(x - ANGLE[site]) <= 15 and all(abs(x - ANGLE[old]) > 15 for old in state.registered)
        for x in range(-180, 180, 5)
    )


def uncertainty(state, site, forecast):
    """Estimated reduction in a unit-prior variance proxy from ray separation."""
    reduction = 0.0
    for patch, seen in state.observed.items():
        if site not in forecast[patch]:
            continue
        views = sorted(seen)
        precision = 1 + sum(sin(radians(gap(a, b))) ** 2 for a, b in combinations(views, 2))
        gain = sum(sin(radians(gap(a, site))) ** 2 for a in views)
        reduction += 1 / precision - 1 / (precision + gain)
    return round(reduction, 10)


def choose(method, state, forecast, scores, sites, rng):
    """All policies receive the same inputs. The outcome is revealed after selection."""
    legal = links(sites)(state.attempted, state.registered)
    if not state.remaining or not legal or supported(state.observed, pair):
        return None
    if method == "protected":
        decision = decide(state, forecast, scores, sites)
        if decision["status"] == "inconclusive":
            raise ValueError(decision["reason"])
        return decision["choice"]
    if method == "greedy":
        return max(legal, key=scores.__getitem__)
    if method == "random":
        return rng.choice(legal)
    if method == "fixed":
        return next(site for site in ("A", "D", "B", "C") if site in legal)
    if method == "coverage":
        return max(legal, key=lambda site: coverage(state, site))
    if method == "uncertainty":
        return max(legal, key=lambda site: uncertainty(state, site, forecast))
    raise ValueError(method)


def actual(state, site, forecast, case):
    linked = not (case == "broken" and site == "B")
    visible = linked and not (case == "hidden" and site == "C")
    hits = [patch for patch, views in forecast.items() if visible and site in views]
    return state.advance(site, linked, hits)


def replay(method, state, forecast, scores, sites=SITES, case="normal", seed=SEED):
    rng = random.Random(seed)
    path = []
    turn = 0
    failed = []
    while (site := choose(method, state, forecast, scores, sites, rng)) is not None:
        turn += gap(path[-1] if path else "P", site)
        path.append(site)
        state = actual(state, site, forecast, case)
        if site not in state.registered:
            failed.append(site)
    return dict(
        path=path,
        ok=supported(state.observed, pair),
        failed=failed,
        turn=turn,
        left=state.remaining,
    )


def average_random(state, forecast, sites, case="normal"):
    """Average over all legal next actions at each prefix using exact fractions."""
    if supported(state.observed, pair):
        return Fraction(1)
    legal = links(sites)(state.attempted, state.registered)
    if not legal or not state.remaining:
        return Fraction(0)
    children = (actual(state, site, forecast, case) for site in legal)
    return sum(average_random(child, forecast, sites, case) for child in children) / len(legal)


def compare_masks():
    """Enumerate every visibility subset of four extra sites for each of two patches."""
    sites = (*SITES, "D")
    scores = {**INSTANT, "D": 75}
    # Keep the original mask order so individual trials remain directly comparable.
    masks = [
        frozenset(site for site, visible in zip("CBAD", bits, strict=True) if visible)
        for bits in product((False, True), repeat=4)
    ]
    rows = []
    summary = []
    for budget in (1, 2, 3):
        state = initial(budget, mask_suite=True)
        counts = dict.fromkeys(METHODS, 0)
        expected = Fraction(0)
        for cheese, tomato in product(masks, repeat=2):
            forecast = {"cheese": cheese, "tomato": tomato}
            runs = {m: replay(m, state, forecast, scores, sites) for m in METHODS}
            chance = average_random(state, forecast, sites)
            expected += chance
            for method, run in runs.items():
                counts[method] += run["ok"]
            rows.append(
                dict(
                    budget=budget,
                    cheese=sorted(cheese),
                    tomato=sorted(tomato),
                    runs=runs,
                    exact_random=str(chance),
                )
            )
        # The exact expectation is a count out of 256. Each sampled replay restarts at seed 0.
        summary.append(
            dict(n=budget, total=len(masks) ** 2, counts=counts, random_mean=float(expected))
        )
    return summary, rows


def compare_cases(profiles):
    runs = {}
    for budget, profile, case in product((1, 2, 3), PROFILES, CASES):
        state = initial(budget, case == "both")
        forecast = {patch: PRIOR[patch] for patch in state.observed}
        rows = {m: replay(m, state, forecast, profiles[profile], case=case) for m in METHODS}
        rows["random"]["expected"] = float(average_random(state, forecast, SITES, case))
        runs[f"{budget}-{profile}-{case}"] = rows
    return runs


if __name__ == "__main__":
    weighted = {site: weighted_score(gains) for site, gains in GAINS.items()}
    cases = compare_cases({"instant": INSTANT, "weighted": weighted})
    print("Synthetic two-shot example")
    for name, run in cases["2-instant-normal"].items():
        print(name, run["path"], run["ok"])
    print("Success counts per budget. Random uses seed 0. random_mean is the expected count.")
    for row in compare_masks()[0]:
        print(row)
