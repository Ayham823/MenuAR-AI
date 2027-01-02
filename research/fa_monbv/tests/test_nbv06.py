from itertools import combinations

import numpy as np
import pytest

from fa_monbv.algorithms.budget import (
    decide,
    remaining_bound,
)

from fa_monbv.algorithms.robust import (
    Robust,
    lower_tail,
)


P = Robust(
    [(i * 45, 0) for i in range(8)],
    count=32,
)

L = [(0, True)]


def test_bound():

    def value(ids):

        d = P.k[list(ids)].max(axis=0)

        return .5 * (
            d.mean()
            + lower_tail(d, .2)
        )

    for n in range(1, 8):

        for s in combinations(range(8), n):

            left = P.available(s)

            for b in range(1, len(left) + 1):

                best = max(
                    value(s + t)
                    for t in combinations(left, b)
                )

                assert (
                    best - value(s)
                    <= remaining_bound(
                        P.k,
                        s,
                        b,
                    ) + 1e-12
                )


def test_mix_equivalence():

    log = L.copy()

    while len(log) < 8:

        j, _ = P.decide(
            "mix",
            [i for i, _ in log],
        )

        assert decide(P, log)[:2] == (
            "capture",
            j,
        )

        log.append((j, True))

    assert decide(P, log)[0] == "exhausted"


def test_failure():

    log = L + [(4, False)]

    assert decide(
        P,
        log,
        budget=2,
    )[0] == "budget"

    _, j, u = decide(
        P,
        log,
        budget=3,
        max_move=46,
    )

    assert j in (3, 5)

    assert u == pytest.approx(
        remaining_bound(P.k, [0], 1)
    )

    assert decide(
        P,
        log,
        current=0,
        max_move=46,
    )[1] in (1, 7)


def test_constraints():

    assert decide(
        P,
        L,
        max_move=30,
    )[0] == "blocked"

    assert decide(
        P,
        L,
        epsilon=1,
    )[0] == "capture"

    assert decide(
        P,
        L,
        epsilon=1,
        min_ok=1,
    )[0] == "low_return"


@pytest.mark.parametrize(
    "kw",
    [
        dict(budget=0),
        dict(current=-1),
        dict(epsilon=np.nan),
        dict(max_move=181),
        dict(min_ok=0),
    ],
)
def test_invalid(kw):

    with pytest.raises(ValueError):
        decide(P, L, **kw)


def test_switch():

    log = L.copy()

    for method in (
        "mad",
        "mad",
        "mix",
        "mix",
        "mix",
    ):

        expected = P.decide(
            method,
            [i for i, ok in log],
        )[0]

        got = decide(
            P,
            log,
            budget=6,
            policy="switch",
        )[1]

        assert got == expected

        log.append((got, True))


def test_cost_and_budget():

    for policy in ("mad", "mix", "switch"):

        for budget in (3, 6, 8):

            log = L.copy()

            while len(log) < budget:

                status, j, _ = decide(
                    P,
                    log,
                    budget=budget,
                    policy=policy,
                )

                assert status == "capture"

                log.append((j, True))

            assert decide(
                P,
                log,
                budget=budget,
                policy=policy,
            )[0] == "budget"