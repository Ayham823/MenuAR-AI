import numpy as np
import pytest

from fa_monbv.algorithms.nbv04 import Planner

from fa_monbv.algorithms.poc01 import (
    cheese_demo,
    explain,
    guided,
)

from fa_monbv.evaluation.visibility import protocol


def test_decomposition():
    p = Planner(protocol())

    total, overlap, score = explain(p, (8, 10))

    np.testing.assert_allclose(
        total - overlap,
        score,
        atol=1e-12,
    )

    assert np.all(score[[8, 10]] == 0)


def test_manual():
    p = Planner(protocol())

    past = (8, 10)

    j = p.decide("support", past)[0]

    assert guided(p, past, None) == (j, False)

    k, active = guided(p, past, "cheese")

    assert active
    assert k not in past
    assert p.el[k] <= 20

    b, active = guided(p, past, "bun-top")

    assert active
    assert p.el[b] >= 50


def test_exhausted_band():
    p = Planner(protocol())

    past = tuple(range(8))

    assert guided(
        p,
        past,
        "cheese",
    ) == (
        p.decide("support", past)[0],
        False,
    )


@pytest.mark.parametrize(
    "budget,expected",
    [
        (0, None),
        (1, None),
        (2, "L"),
        (3, "T"),
    ],
)
def test_slack(budget, expected):
    result = cheese_demo(budget)

    assert result["choice"] == expected

    assert result["slack"] == budget - 2

    assert result["after"]["T"] == budget - 3