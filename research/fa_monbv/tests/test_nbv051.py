import numpy as np
import pytest

from fa_monbv.algorithms.robust import (
    Robust,
    lower_tail,
)

from fa_monbv.evaluation.visibility import protocol


def test_fraction():

    assert lower_tail(
        [1, 0, .6],
        .5,
    ) == pytest.approx(.2)

    assert lower_tail(
        [1, 0, .5],
        1,
    ) == pytest.approx(.5)

    with pytest.raises(ValueError):
        lower_tail([0, 1], 0)


def test_decision():

    p = Robust(
        protocol()[:3],
        count=5,
    )

    p.k = np.array(
        [
            [0, .5, .5, .5, .5],
            [0, 1, 1, 1, 1],
            [.4, .5, .5, .5, .5],
        ]
    )

    assert p.decide(
        "support",
        [0],
    )[0] == 1

    assert p.decide(
        "tail",
        [0],
    )[0] == 2


@pytest.mark.parametrize(
    "key",
    ["minimum", "tail", "mix"],
)
def test_scores(key):

    p = Robust(protocol())

    j, scores = p.decide(
        key,
        [8, 10],
    )

    assert j not in (8, 10)

    assert np.all(scores >= -1e-12)

    np.testing.assert_allclose(
        scores[[8, 10]],
        0,
        atol=1e-12,
    )