import pytest

from fa_monbv.geometry.views import candidates

from fa_monbv.algorithms.replay import paths


poses = dict(
    enumerate(
        candidates(81)
    )
)

start = (0, 20)


def test_replay():

    r = paths(
        poses,
        start,
    )

    assert len(r) == 13

    assert r == paths(
        dict(
            reversed(
                list(poses.items())
            )
        ),
        start,
    )

    for path in r.values():

        assert tuple(
            path[:2]
        ) == start

        assert (
            len(path)
            == len(set(path))
            == 12
        )

        assert (
            set(path)
            <= set(poses)
        )


def test_zero_shape():

    r = paths(
        poses,
        start,
        h=0,
    )

    assert (
        r["shape"]
        == r["support"]
    )


@pytest.mark.parametrize(
    "bad",
    [
        (0, 0),
        (0, 81),
    ],
)
def test_bad_start(bad):

    with pytest.raises(ValueError):

        paths(
            poses,
            bad,
        )