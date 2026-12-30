"""Public inputs only. No mesh, surface masks or evaluator imports."""
import numpy as np
from fa_monbv.geometry.views import candidates, pose

METHODS = ("random", "fixed", "mad", "az_gap", "support", "shape")


def ratio(mask):
    if mask.ndim != 2 or mask.dtype != np.bool_ or not mask.any():
        return None
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        return None
    y, x = np.nonzero(mask)
    return float((np.ptp(y) + 1) / (np.ptp(x) + 1))


class Planner:
    def __init__(self, poses, count=512):
        self.p = np.array(poses, float, copy=True)
        if self.p.ndim != 2 or self.p.shape[1] != 2 or len(self.p) < 2:
            raise ValueError("Invalid poses")
        u = np.stack([pose(*p)[0] for p in self.p])
        if len(np.unique(u.round(12), axis=0)) != len(u):
            raise ValueError("Duplicate direction")
        self.az, self.el = self.p.T
        self.az[:] %= 360
        self.az[self.el == 90] = 0
        self.order = np.lexsort((self.az, self.el))
        self.tie = np.empty(len(u), int)
        self.tie[self.order] = np.random.default_rng(42).permutation(len(u))
        self.dist = np.degrees(np.arccos(np.clip(u @ u.T, -1, 1)))
        np.fill_diagonal(self.dist, 0)
        q = np.stack([pose(*p)[0] for p in candidates(count)])
        self.k = np.maximum(u @ q.T, 0)**2
        self.side = 1 - q[:, 2]**2

    def available(self, history):
        return np.flatnonzero(~np.isin(np.arange(len(self.p)), history))

    def pick(self, scores, history):
        left = self.available(history)
        if not len(left):
            raise ValueError("No unused view")
        motion = self.dist[history[-1], left]
        order = np.lexsort((self.tie[left], motion.round(10),
                            -scores[left].round(12)))
        return int(left[order[0]])

    def decide(self, method, history, *, h=None, beta=1., seed=42):
        n = len(self.p)
        if not len(history) or any(i < 0 or i >= n for i in history):
            raise ValueError("Invalid history")
        if not np.isfinite(beta) or beta < 0 or (h is not None and not 0 <= h <= 1):
            raise ValueError("Invalid shape parameters")
        ids = list(history)
        if method == "random":
            scores = np.empty(n)
            rng = np.random.default_rng([seed, len(ids)])
            scores[self.order] = rng.random(n)
        elif method == "fixed":
            rank = np.argsort(self.order)
            anchor = ids[1] if len(ids) > 1 else ids[0]
            scores = -((rank - rank[anchor]) % n)
        elif method == "mad":
            scores = self.dist[:, ids].min(axis=1)
        elif method == "az_gap":
            a = self.az[ids][self.el[ids] < 90]
            d = (self.az[:, None] - a + 180) % 360 - 180
            scores = np.abs(d).min(axis=1) if len(a) else np.zeros(n)
            scores[self.el == 90] = -1
        elif method in ("support", "shape"):
            support = self.k[ids].max(axis=0)
            extra = np.maximum(self.k - support, 0)
            strength = beta * h if method == "shape" and h is not None else 0.
            w = 1 + strength * self.side
            scores = (extra * w).sum(axis=1) / w.sum()
        else:
            raise ValueError("Unknown policy")
        return self.pick(scores, ids), scores