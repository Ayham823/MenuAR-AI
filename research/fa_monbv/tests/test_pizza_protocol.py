import numpy as np
import pytest

from fa_monbv.geometry.views import candidates

from experiments.pizza_protocol import (
    select,
    POOL,
    TEST,
)


@pytest.mark.parametrize(
    "budget",
    [
        4,
        6,
        8,
        10,
        12,
        16,
        20,
    ],
)
def test_split(budget):

    rows = select(
        candidates(81),
        budget,
    )

    assert len(rows) == 13

    for ids in rows.values():

        assert ids[0] == 0

        assert (
            len(set(ids))
            == len(ids)
            == budget
        )

        assert not set(ids).intersection(
            TEST
        )

    ref = np.random.default_rng(
        42
    ).choice(
        POOL[1:],
        budget - 1,
        replace=False,
    )

    assert rows["random0"] == (
        [0] + ref.tolist()
    )


def test_only_candidates():

    with pytest.raises(ValueError):

        select(
            candidates(90)
        )