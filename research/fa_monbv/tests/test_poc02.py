import pytest

from fa_monbv.algorithms.robust import Robust

from fa_monbv.evaluation.poc02 import (
    METHODS,
    design,
    assess,
    pareto,
)

from fa_monbv.evaluation.visibility import protocol


def test_poc02_paths():

    p = Robust(protocol())

    pool = list(
        range(0, 2 * len(p.p), 2)
    )

    paths = design(
        p,
        pool,
        matched=True,
    )

    for m in METHODS:

        full = paths[m]

        assert len(set(full)) == len(full) == 12

        assert set(full) <= set(pool)

        stop = paths[m + "_stop"]

        assert stop == full[:len(stop)]

        for key, ids in paths.items():

            if key.startswith(m + "_first"):

                assert ids == full[
                    :int(key.split("first")[1])
                ]


def test_poc02_scores():

    r = assess(
        [90, 70, 80] + [100] * 6,
        500,
        8,
    )

    assert r["weak3"] == 80

    assert r["worst"] == 70

    with pytest.raises(ValueError):

        assess(
            [90] * 8 + [float("nan")],
            500,
            8,
        )


def test_poc02_front():

    a = assess(
        [90] * 9,
        500,
        8,
    )

    b = assess(
        [90] * 9,
        600,
        12,
    )

    c = assess(
        [91] * 9,
        600,
        12,
    )

    assert pareto(
        [a, b, c]
    ) == [
        True,
        False,
        True,
    ]