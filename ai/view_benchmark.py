"""Next-photo benchmark: every method picks from the same recorded photos under the same rules.

A method is a function ``choose(state) -> photo index``. The state holds only what a phone would
know at that moment: where each photo of the recording was taken, and what the photos taken so far
show. Later methods, FA-MONBV included, join by adding one function to ``METHODS``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from math import radians
from pathlib import Path

import numpy as np

VERSION = "next-photo-v1"
VISIBLE_DEG = 60.0


@dataclass(frozen=True)
class Evidence:
    """What the photos taken so far show. ``seen[i, k]``: point i is seen in ``taken[k]``."""

    points: np.ndarray
    seen: np.ndarray
    linked: np.ndarray  # one flag per taken photo


@dataclass(frozen=True)
class State:
    sites: np.ndarray  # camera position of every recorded photo; food at the origin, z up
    taken: tuple[int, ...]
    linked: tuple[int, ...]
    allowed: np.ndarray  # photos every method may pick now, in name order
    points: np.ndarray
    seen: np.ndarray
    sensor: str  # "photo" or "depth"
    start: int  # number of starting photos
    total: int  # photos allowed in all, the start included
    plan: np.ndarray  # directions of the scene's declared fixed path, one per added photo
    seed: int
    files: Mapping[int, Path] = field(default_factory=dict)  # taken photos only


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def best(allowed: np.ndarray, score: np.ndarray) -> int:
    """Highest score; equal scores go to the first photo by name."""
    return int(allowed[np.argmax(np.round(score, 9))])


# ---------------------------------------------------------------- the four simple methods


def fixed(state: State) -> int:
    """Follow the declared path, whatever the photos show."""
    target = state.plan[len(state.taken) - state.start]
    return best(state.allowed, unit(state.sites[state.allowed]) @ target)


def random(state: State) -> int:
    rng = np.random.default_rng([state.seed, *state.taken])
    return int(rng.choice(state.allowed))


def coverage(state: State) -> int:
    """The direction farthest from every direction already photographed (as in ai.next_view)."""
    way = unit(state.sites)
    nearest = (way[state.allowed] @ way[list(state.taken)].T).max(axis=1)
    return best(state.allowed, -nearest)


def _information(way: np.ndarray, distance: np.ndarray, sensor: str) -> np.ndarray:
    """Information one photo gives about a point: only across the ray, unless depth is measured."""
    outer = way[..., :, None] * way[..., None, :]
    along = 1 / 9 if sensor == "depth" else 0.0
    across = np.eye(3) - outer
    return (across + along * outer) / (distance**2)[..., None, None]


def uncertainty(state: State) -> int:
    """The photo expected to add most information about the positions of the points found so far.

    A point counts as visible within 60 degrees of the mean direction it was seen from; hidden
    parts of the food have no points yet, so this method cannot ask for them.
    """
    if not len(state.points):
        return best(state.allowed, np.zeros(len(state.allowed)))
    points, seen = state.points, state.seen.astype(float)
    if len(points) > 1500:
        pick = np.linspace(0, len(points) - 1, 1500).astype(int)
        points, seen = points[pick], seen[pick]
    scale = np.linalg.norm(state.sites, axis=1).mean()

    def rays(ids):
        d = (state.sites[ids][None] - points[:, None]) / scale
        r = np.linalg.norm(d, axis=2)
        return d / r[..., None], r

    way, r = rays(list(state.taken))
    known = (_information(way, r, state.sensor) * seen[..., None, None]).sum(axis=1)
    known += 1e-3 * np.eye(3)
    facing = unit((way * seen[..., None]).sum(axis=1))
    new, r = rays(state.allowed)
    visible = (new * facing[:, None]).sum(axis=2) > np.cos(radians(VISIBLE_DEG))
    after = known[:, None] + _information(new, r, state.sensor)
    gain = np.linalg.slogdet(after)[1] - np.linalg.slogdet(known)[1][:, None]
    return best(state.allowed, (gain * visible).sum(axis=0))


METHODS: dict[str, Callable[[State], int]] = {
    "fixed": fixed,
    "random": random,
    "coverage": coverage,
    "uncertainty": uncertainty,
}


# ---------------------------------------------------------------- one run


def allowed_photos(sites, taken, linked, step_deg: float | None) -> np.ndarray:
    """Unused photos; when photos must link, only those within ``step_deg`` of a linked one."""
    free = np.setdiff1d(np.arange(len(sites)), taken)
    if step_deg is None:
        return free
    way = unit(sites)
    near = (way[free] @ way[list(linked or taken)].T).max(axis=1)
    return free[near >= np.cos(radians(step_deg)) - 1e-9]


def run(scene, method: str, start: tuple[int, ...], total: int, seed: int = 0) -> dict:
    """Take photos one at a time until ``total``. A photo that fails to link still counts."""
    taken, picks = list(start), []
    # Each scene and start draws its own random photos.
    seed = int(digest([scene.name, scene.names[start[0]], seed])[:8], 16)
    plan = unit(np.asarray(scene.plan(start, total - len(start)), float))
    while True:
        evidence = scene.evidence(tuple(taken))
        linked = tuple(i for i, ok in zip(taken, evidence.linked, strict=True) if ok)
        picks.append({"photos": len(taken), "linked": len(linked), "points": len(evidence.points)})
        allowed = allowed_photos(scene.sites, taken, linked, scene.step_deg)
        if len(taken) >= total or not len(allowed):
            break
        state = State(
            scene.sites, tuple(taken), linked, allowed, evidence.points, evidence.seen,
            scene.sensor, len(start), total, plan, seed, {i: scene.files[i] for i in taken},
        )  # fmt: skip
        choice = METHODS[method](state)
        if choice not in allowed:
            raise ValueError(f"{method} picked photo {choice}, which is not allowed")
        taken.append(choice)
    way = unit(scene.sites[taken])
    turn = np.degrees(np.arccos(np.clip((way[1:] * way[:-1]).sum(axis=1), -1, 1)))
    return {
        "taken": taken,
        "names": [scene.names[i] for i in taken],
        "steps": picks,
        "moved_deg": round(float(turn[len(start) - 1 :].sum()), 1),
        "reached_total": len(taken) == total,
    }


def digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- comparison


def compare(rows: list[dict], metric: str, seed: int = 0, rounds: int = 10_000) -> dict:
    """Mean per method and photo count, and paired differences with intervals over scenes.

    Rows hold ``scene, start, seed, method, photos`` and the metric. Random seeds and starts are
    averaged inside a scene first, because only different foods or objects are independent. A
    missing value means no usable model and counts as 0.
    """
    counts = sorted({r["photos"] for r in rows})
    scenes = sorted({r["scene"] for r in rows})
    methods = [m for m in METHODS if any(r["method"] == m for r in rows)]
    cells: dict = {}
    for r in rows:
        by_start = cells.setdefault((r["scene"], r["method"], r["photos"]), {})
        by_start.setdefault(tuple(r["start"]), []).append(r[metric] or 0.0)
    for (scene, method, n), found in cells.items():
        for other in methods:
            if set(cells.get((scene, other, n), ())) != set(found):
                raise ValueError(f"{method} and {other} have different starts in {scene} at {n}")
    value = {k: float(np.mean([np.mean(v) for v in x.values()])) for k, x in cells.items()}
    out = {}
    for n in counts:
        table = np.array([[value[s, m, n] for m in methods] for s in scenes])
        rng = np.random.default_rng(seed)
        draw = rng.integers(0, len(scenes), (rounds, len(scenes)))
        pairs = {}
        for i, a in enumerate(methods):
            for j, b in enumerate(methods[:i]):
                gap = table[:, i] - table[:, j]
                low, high = np.percentile(gap[draw].mean(axis=1), [2.5, 97.5])
                pairs[f"{a} - {b}"] = {
                    "mean": round(float(gap.mean()), 4),
                    "interval_95": [round(float(low), 4), round(float(high), 4)],
                    "better_in": f"{int((gap > 0).sum())} of {len(scenes)}",
                }
        mean = {m: round(float(x), 4) for m, x in zip(methods, table.mean(axis=0), strict=True)}
        out[str(n)] = {"mean": mean, "paired": pairs}
    return out
