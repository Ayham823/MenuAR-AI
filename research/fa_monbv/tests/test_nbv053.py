import numpy as np
import pytest

from fa_monbv.algorithms.adaptive import (
    Adaptive,
    height_proxy,
    stable_until,
)

from fa_monbv.evaluation.visibility import protocol


def test_proxy():

    r = np.sqrt(
        .25 + .75 * .4 ** 2
    )

    assert height_proxy(
        r,
        30,
    ) == pytest.approx(.4)

    assert height_proxy(
        .9,
        70,
    ) is None

    assert height_proxy(
        None,
        10,
    ) is None


def test_causal():

    calls = []

    def observe(j):

        calls.append(j)

        return np.zeros(
            (8, 8),
            bool,
        )

    p = Adaptive(
        protocol(),
        observe,
    )

    j, score = p.decide(
        "adaptive",
        [8, 10],
    )

    k, base = p.decide(
        "mix",
        [8, 10],
    )

    assert calls == [8, 10]

    assert j == k

    np.testing.assert_allclose(
        score,
        base,
    )


def test_threshold():

    p = Adaptive(
        protocol(),
        None,
    )

    path = [0]

    while len(path) < 12:

        path.append(
            p.decide(
                "support",
                path,
            )[0]
        )

    limit = stable_until(
        p.p,
        path,
    )

    assert limit >= -1e-10

    h = min(
        .2,
        max(0, limit / 2),
    )

    for i in range(1, 12):

        assert p.decide(
            "shape",
            path[:i],
            h=h,
        )[0] == path[i]