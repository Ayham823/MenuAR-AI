from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import trimesh

from fa_monbv.evaluation.visibility import (
    audit_step, fixed_target, measure, protocol, sample_weights, trace,
)
from fa_monbv.simulation import reference_scene as ref


def test_first_hit():
    tri = [[0, -1, -1], [0, 1, -1], [0, 0, 1]]
    vertices = np.vstack([tri, np.array(tri) + [.5, 0, 0]])
    mesh = trimesh.Trimesh(vertices, [[0, 1, 2], [3, 4, 5]], process=False)
    points = np.array([[2, 0, 0], [0, 0, 0], [.5, 0, 0], [0, 2, 0]])
    frame, visible = trace(SimpleNamespace(mesh=mesh, points=points), 0, 0)
    assert frame.tolist() == [False, True, True, False]
    assert visible.tolist() == [False, False, True, False]


def test_reversed_copies():
    tri = [[0, 0, 0], [0, 1, 0], [0, 0, 1]]
    mesh = trimesh.Trimesh(tri + tri + [[1, 0, 0]],
                          [[0, 1, 2], [5, 4, 3], [0, 1, 6]], process=False)
    np.testing.assert_allclose(sample_weights(mesh, [0, 1, 2]), [.5, .5, 1])


def test_fixed_denominator():
    masks = np.array([[1, 0, 0, 0], [1, 1, 0, 0], [0, 0, 1, 0]], bool)
    target = fixed_target(masks)
    w = np.array([1., 2., 3., 100.])
    masks[2] = False
    assert measure(masks[0], masks[1], target, w) == pytest.approx(
        (1/6, 2/6, 3/6)
    )


def test_empty_target():
    with pytest.raises(ValueError):
        fixed_target(np.zeros((2, 3), bool))


def test_hidden_reference_swap():
    poses = [(0, 30), (90, 30), (180, 30)]
    masks = np.array([[1, 0, 0], [1, 1, 0], [0, 0, 1]], bool)
    calls = []

    def probe(public, history):
        calls.append((public, history))
        return next(i for i in range(len(public)) if i not in history)

    w = np.array([1., 2., 3.])
    j, a = audit_step(probe, poses, [0], masks, w)
    k, b = audit_step(probe, poses, [0], masks[[0, 2, 1]], w)
    assert calls == [(tuple(poses), (0,))] * 2
    assert j == k == 1
    assert a[1] == pytest.approx(2/6)
    assert b[1] == pytest.approx(3/6)


def test_burger():
    path = Path(__file__).resolve().parents[1] / "workspace" / "assets" / ref.ASSET
    s = ref.build_reference(path)
    w = sample_weights(s.mesh, s.face_ids)
    poses = protocol()
    assert poses[[8, 10]].tolist() == [[0, 30], [90, 30]]
    frames, masks = map(np.stack, zip(*(trace(s, *p) for p in poses)))
    assert not (masks & ~frames).any()
    target = fixed_target(masks)
    a, b = masks[8], masks[10]
    assert (a.sum(), b.sum(), (b & ~a).sum()) == (357, 372, 227)
    assert target.sum() == 1197
    assert measure(a, a, target, w)[1] == 0
    before, gain, after = measure(a, b, target, w)
    assert before + gain == pytest.approx(after)
    assert after == pytest.approx(498.5 / 879.5)