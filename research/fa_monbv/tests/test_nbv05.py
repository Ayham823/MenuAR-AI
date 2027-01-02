import numpy as np
import pytest

from fa_monbv.algorithms.nbv05 import (
    Policy,
    BASE,
)

from fa_monbv.mathematics.objectives import features

from fa_monbv.mathematics.pareto import (
    front,
    crossing,
)

from fa_monbv.evaluation.visibility import protocol

from fa_monbv.evaluation.multiobjective import evaluate


p = Policy(protocol())

h = (8, 10)


def test_features():
    x = features(p, h)

    assert np.all(
        (x >= 0) & (x <= 1)
    )

    np.testing.assert_allclose(
        x[:, 1] * p.k.mean(1),
        x[:, 0],
    )

    assert np.all(
        x[:, 2] <= 1 - x[:, 5] + 1e-12
    )

    assert x[5, 1] > x[21, 1]

    assert x[5, 0] < x[21, 0]

    assert x[5, 4] == 1


@pytest.mark.parametrize("key", BASE)
def test_policy(key):
    j, s = p.decide(
        key,
        h,
        beta=.2,
    )

    ids = p.available(h)

    assert j in ids

    assert s[j] == pytest.approx(
        max(s[ids])
    )

    w = np.r_[
        np.array(BASE[key]) * .8,
        .2,
    ]

    assert w.sum() == pytest.approx(1)

    assert front(
        features(p, h)[ids][:, w > 0]
    )[ids == j].item()

    k, _ = p.decide(
        key,
        h,
        beta=1,
    )

    assert p.dist[10, k] == pytest.approx(
        p.dist[10, ids].min()
    )


def test_math():
    assert front(
        [
            [1, 2],
            [1, 1],
            [2, 1],
            [1, 2],
        ]
    ).tolist() == [
        True,
        False,
        True,
        True,
    ]

    assert crossing(
        .12,
        .5,
    ) == pytest.approx(.12 / .62)

    assert crossing(0, 0) is None


def test_invalid():
    for z in (-1, 2, np.nan):

        with pytest.raises(ValueError):
            p.decide(
                "rel",
                h,
                beta=z,
            )

    with pytest.raises(ValueError):
        features(p, [1, 1])


def test_hidden_swap():
    f = dict(
        m=np.eye(33, dtype=bool),
        w=np.ones(33),
    )

    a = evaluate(
        p,
        f,
        h,
        "V3",
        .2,
    )

    f["m"] = np.ones(
        (33, 33),
        bool,
    )

    b = evaluate(
        p,
        f,
        h,
        "V3",
        .2,
    )

    assert a["path"] == b["path"]

    assert a["auc"] < b["auc"]

    assert len(set(a["path"])) == 12