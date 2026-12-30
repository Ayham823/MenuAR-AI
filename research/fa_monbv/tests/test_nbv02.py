import numpy as np
import pytest

from fa_monbv.geometry.views import (
    angles, candidates, distance_deg, pose, project,
)


def test_nb01_pair():
    a, _ = pose(0, 30)
    b, _ = pose(90, 30)
    np.testing.assert_allclose(a, [np.sqrt(3)/2, 0, .5])
    assert distance_deg(a, b) == pytest.approx(75.5224878)


def test_wrap_and_extremes():
    a = pose(350, 0)[0]
    b = pose(10, 0, 3)[0]
    assert distance_deg(a, b) == pytest.approx(20)
    assert distance_deg(a, 2*a) == 0
    assert distance_deg([1, 0, 0], [-1, 0, 0]) == pytest.approx(180)


def test_pole():
    c, r = pose(241, 90)
    assert angles(c) == (0, 90)
    np.testing.assert_allclose(r, pose(0, 90)[1])


@pytest.mark.parametrize("rings", [None, 5])
def test_views(rings):
    views = candidates(50, 10, 80, rings=rings)
    assert views.shape == (50, 2)
    assert len(np.unique(views, axis=0)) == 50
    for az, el in views:
        assert 0 <= az < 360 and 10 < el < 80
        c, r = pose(az, el, 1.5)
        np.testing.assert_allclose(angles(c), [az, el], atol=1e-10)
        np.testing.assert_allclose(r @ r.T, np.eye(3), atol=1e-12)
        assert np.linalg.det(r) == pytest.approx(1)
        np.testing.assert_allclose(r @ (-c), [0, 0, 1.5], atol=1e-12)


def test_area_strata():
    el = candidates(100)[:, 1]
    np.testing.assert_allclose(np.sin(np.deg2rad(el)), (np.arange(100)+.5)/100)


def test_projection():
    c, r = pose(0, 0)
    points = [[0, 0, 0], [0, .5, 0], [0, 0, .5],
              [2, 0, 0], [1, 0, 0], [0, 2, 0]]
    uv, mask = project(points, c, r, hfov=90)
    np.testing.assert_allclose(uv[:3], [[320, 240], [480, 240], [320, 80]])
    assert np.isnan(uv[3:5]).all()
    assert mask.tolist() == [True, True, True, False, False, False]


def test_no_occlusion_claim():
    uv, mask = project([[.5, 0, 0], [0, 0, 0]], *pose(0, 0))
    np.testing.assert_allclose(uv[0], uv[1])
    assert mask.all()


def test_invalid_inputs():
    with pytest.raises(ValueError):
        pose(10, 91)
    with pytest.raises(ValueError):
        pose(0, 0, 0)
    with pytest.raises(ValueError):
        candidates(50, rings=3)
    with pytest.raises(ValueError):
        distance_deg([0, 0, 0], [1, 0, 0])
    with pytest.raises(ValueError):
        project([[0, 0, 0]], *pose(0, 0), hfov=180)