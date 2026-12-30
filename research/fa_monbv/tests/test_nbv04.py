import numpy as np
import pytest

from fa_monbv.algorithms.nbv04 import METHODS, Planner, ratio
from fa_monbv.evaluation.sessions import auc, run
from fa_monbv.evaluation.visibility import protocol


def test_auc():
    assert auc([.40, .55, .55]) == pytest.approx(.5125)


def test_ratio():
    a = np.zeros((8, 8), bool)
    a[2:4, 1:5] = True
    assert ratio(a) == .5
    a[0, 2] = True
    assert ratio(a) is None


def test_shape_fallback():
    p = Planner(protocol())
    j, s = p.decide("support", (8, 10))
    for h, beta in [(None, 1), (.8, 0), (0, 1)]:
        k, t = p.decide("shape", (8, 10), h=h, beta=beta)
        assert j == k
        np.testing.assert_array_equal(s, t)


def test_mad_and_ties():
    p = Planner(protocol())
    assert p.decide("mad", (8, 10))[0] == 5
    assert p.decide("support", (8, 10))[0] == 21
    j = p.pick(np.zeros(33), [8, 10])
    assert p.dist[10, j] == pytest.approx(p.dist[10, p.available([8, 10])].min())


@pytest.mark.parametrize("method", METHODS)
def test_permutation(method):
    poses = protocol()
    order = np.random.default_rng(17).permutation(len(poses))
    a, b = Planner(poses), Planner(poses[order])
    past = [8, 10]
    for _ in range(10):
        j, s = a.decide(method, past, h=.7)
        k, t = b.decide(method, np.argsort(order)[past], h=.7)
        assert j == order[k] and j not in past
        np.testing.assert_allclose(s[order], t, atol=1e-12)
        past.append(j)


def test_hidden_swap():
    p = Planner(protocol())
    m = np.eye(33, dtype=bool)
    w = np.arange(1., 34.)
    for method in METHODS:
        def step(x):
            reads = []
            def read(i):
                reads.append(i)
                return .7
            r = run(p, method, [8, 10], x, w, read, budget=3)
            assert reads == ([8, 10] if method == "shape" else [])
            return r["steps"][0]
        a = step(m)
        other = m.copy()
        j = a["j"]
        k = next(i for i in range(33) if i not in (8, 10, j))
        other[[j, k]] = other[[k, j]]
        b = step(other)
        assert (a["j"], a["raw"]) == (b["j"], b["raw"])
        assert a["gain"] != b["gain"]


def test_budget():
    p = Planner(protocol())
    with pytest.raises(ValueError):
        run(p, "mad", [8, 10], np.eye(33, dtype=bool), np.ones(33),
            lambda i: None, budget=34)