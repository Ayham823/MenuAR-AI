"""Does the next-view choice change the shape? A controlled replay on real burger photos.

    .venv/Scripts/python.exe -B integration/e06/experiment.py [clip ...]

Every method picks from the same 90 real frames of a clip, from the same two neighbouring start
frames, and sees only the camera directions (Shape also sees the outline of the frames it took).
The shape is the outline hull at a coarse grid. Two scores: overlap with the outlines of 30 frames
that no method may pick, and with the hull of all 90 frames. That hull is a reference, not the
measured food. Cameras come from the linking of the whole clip and outlines ship with uCO3D
(Meta, CC BY 4.0), so linking and cutting are not tested here.
"""

from __future__ import annotations

import json
import os
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import frames  # noqa: E402

CLIPS = ROOT / ".local/menuar-data/engine-runs/uco3d-burgers/2026-12-25-final"
OUT = ROOT / ".local/e06/experiment-v1"
POLICIES = ("support", "shape", "mad", "az_gap", "fixed")
STARTS, SEEDS, COUNTS, VOXELS = 8, 5, (4, 6, 8, 10, 12), 64
SMALLER = 4  # outlines are scored at a quarter of the photo size


def load(clip: str):
    """Undistorted outlines with cameras of every linked frame, in clip order."""
    import cv2
    import pycolmap

    from ai.surface import View

    with TemporaryDirectory() as folder:
        with zipfile.ZipFile(CLIPS / clip / "sparse.zip") as archive:
            for name in ("cameras.bin", "images.bin", "points3D.bin", "frames.bin", "rigs.bin"):
                Path(folder, name).write_bytes(archive.read(name))
        model = pycolmap.Reconstruction(folder)
    views, outlines = [], []
    for image in sorted((i for i in model.images.values() if i.has_pose), key=lambda i: i.name):
        focal, cx, cy, radial = model.cameras[image.camera_id].params
        K = np.array([[focal, 0, cx - 0.5], [0, focal, cy - 0.5], [0, 0, 1.0]])
        mask = cv2.imread(str(CLIPS / clip / "masks" / f"{image.name}.png"), cv2.IMREAD_GRAYSCALE)
        mask = cv2.undistort(mask, K, np.array([radial, 0, 0, 0]))
        h, w = mask.shape
        size = (w // SMALLER, h // SMALLER)
        outlines.append(cv2.resize(mask, size, interpolation=cv2.INTER_AREA) >= 128)
        K = np.diag([size[0] / w, size[1] / h, 1]) @ (K + [[0, 0, 0.5], [0, 0, 0.5], [0, 0, 0]])
        K[:2, 2] -= 0.5
        pose = np.asarray(image.cam_from_world().matrix())
        views.append(View(image.name, None, K, pose[:, :3], pose[:, 3]))
    return views, outlines


def directions(views, middle, up) -> np.ndarray:
    side = np.linalg.svd(up[None])[2][1]
    axes = np.stack([side, np.cross(up, side), up])
    return np.array([
        (s.az, s.el) if (s := frames.station(v.R @ axes.T, v.t + v.R @ middle)) else (np.nan, np.nan)
        for v in views
    ])  # fmt: skip


def run(clip: str) -> dict:
    import cv2
    from bridge import runtime

    from ai import outline_hull_v2 as hull

    cv2.setNumThreads(1)
    began = perf_counter()
    Planner = runtime()[0]
    ratio = sys.modules["fa_monbv.algorithms.nbv04"].ratio
    views, outlines = load(clip)
    unseen = list(range(len(views)))[3::4]
    pool = [i for i in range(len(views)) if i not in unseen]
    middle, radius = hull.aim([views[i] for i in pool], [outlines[i] for i in pool])
    up = hull.level([views[i] for i in pool])
    where = directions([views[i] for i in pool], middle, up)
    pool = [i for i, w in zip(pool, where, strict=True) if np.isfinite(w).all()]
    where = where[np.isfinite(where).all(axis=1)]
    plan = Planner(where)

    side = np.linspace(-1.5 * radius, 1.5 * radius, VOXELS)
    grid = np.stack(np.meshgrid(side, side, side, indexing="ij"), -1).reshape(-1, 3) + middle
    miss, shown = [], []
    for i in pool:  # one table per frame, so that any set of frames is only a sum
        uv, z = views[i].project(grid)
        h, w = outlines[i].shape
        col, row = np.rint(np.nan_to_num(uv, nan=-1, posinf=-1, neginf=-1)).astype(int).T
        ok = (z > 0) & (col >= 0) & (row >= 0) & (col < w) & (row < h)
        inside = ~ok & (z > 0)
        inside[ok] = outlines[i][row[ok], col[ok]]
        miss.append(~inside)
        shown.append(ok)

    def solid(chosen):
        missed = sum(miss[k].astype(np.uint8) for k in chosen)
        seen = sum(shown[k].astype(np.uint8) for k in chosen)
        return (missed <= hull.allowed_misses(len(chosen))) & (seen >= 0.6 * len(chosen))

    whole = solid(range(len(pool)))
    tests = unseen[::3]  # 10 frames all around the clip
    found: dict = {}

    def score(chosen) -> tuple[float, float]:
        key = tuple(sorted(chosen))
        if key not in found:
            cells = solid(key)
            points = grid[cells]
            fit = hull.overlaps(
                [views[i] for i in tests], [outlines[i] for i in tests], points, side[1] - side[0]
            ) if len(points) else [0.0]  # fmt: skip
            found[key] = float(np.median(fit)), hull.overlap(cells, whole)
        return found[key]

    shape = [ratio(outlines[i]) for i in pool]
    n, rows = len(pool), []

    def path(method, start, seed=42):
        past = [start, (start + 1) % n]
        while len(past) < max(COUNTS):
            if method == "in_order":
                past.append((past[-1] + 1) % n)
                continue
            low = [shape[k] for k in past if plan.el[k] <= 30 and shape[k] is not None]
            h = float(np.clip(np.median(low), 0, 1)) if low and method == "shape" else None
            past.append(plan.decide(method, past, h=h, seed=seed)[0])
        return past

    for s in range(STARTS):
        start = s * n // STARTS
        runs = [(m, 42, path(m, start)) for m in ("in_order", *POLICIES)]
        runs += [("random", seed, path("random", start, seed)) for seed in range(42, 42 + SEEDS)]
        for method, seed, past in runs:
            scores = [score(past[:c]) for c in COUNTS]
            rows.append(dict(method=method, start=start, seed=seed, path=past,
                             unseen=[a for a, _ in scores], volume=[b for _, b in scores]))  # fmt: skip
        # the same number of photos spread evenly over the walk, from the same start
        even = [[(start + k * n // c) % n for k in range(c)] for c in COUNTS]
        scores = [score(e) for e in even]
        rows.append(dict(method="even_walk", start=start, seed=42, path=even[-1],
                         unseen=[a for a, _ in scores], volume=[b for _, b in scores]))  # fmt: skip
    return dict(
        clip=clip, pool=n, tests=[views[i].name for i in tests], directions=where.round(3).tolist(),
        ceiling=score(range(n))[0], rows=rows, seconds=round(perf_counter() - began, 1),
    )  # fmt: skip


def main(clips) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for clip in clips:  # one after another: the engine runs need the computer too
        result = run(clip)
        (OUT / (clip + ".json")).write_text(json.dumps(result), "utf-8")
        print(clip, result["pool"], "frames", result["seconds"], "s", flush=True)


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    main(
        sys.argv[1:]
        or [p.name for p in sorted(CLIPS.iterdir()) if p.is_dir() and "16-" not in p.name]
    )
