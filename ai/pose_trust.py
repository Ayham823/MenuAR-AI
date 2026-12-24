"""Split-half check of camera poses: do two disjoint sets of evidence place a photo the same way?

A photo count or a low reprojection error does not show that a pose is right: guided matching
once joined a photo of another burger to a scene (level L15). This check needs no ground truth.

1. Verified matches are grouped into feature tracks (connected components over all photo pairs).
2. Every track goes to half A or half B, so the halves share no feature.
3. The mapper runs on each half with unchanged settings.
4. The two results are aligned and compared photo by photo.

``agree``       both halves place the photo in the same place.
``conflict``    both halves place it, in different places. At least one pose is wrong.
``unsupported`` at least one half cannot place it. The pose rests on too little evidence.

Agreement is necessary, not sufficient: a repeated pattern or a moving background can mislead
both halves in the same way.
"""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path

import numpy as np

VERSION = "pose-split-half-v1"
MAX_PAIR_ID = 2147483647
MIN_COMMON = 3


def pair_images(pair_id: int) -> tuple[int, int]:
    second = pair_id % MAX_PAIR_ID
    return (pair_id - second) // MAX_PAIR_ID, second


def tracks(pairs: dict[tuple[int, int], np.ndarray]) -> dict[tuple[int, int], np.ndarray]:
    """Track label (root ``image, keypoint`` as one integer) of every match of every pair."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    base = 1 << 32
    nodes = {
        pair: (pair[0] * base + m[:, 0].astype(np.int64), pair[1] * base + m[:, 1].astype(np.int64))
        for pair, m in pairs.items()
    }
    if not nodes:
        return {}
    keys = np.unique(np.concatenate([np.concatenate(n) for n in nodes.values()]))
    a = np.concatenate([np.searchsorted(keys, n[0]) for n in nodes.values()])
    b = np.concatenate([np.searchsorted(keys, n[1]) for n in nodes.values()])
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(keys), len(keys)))
    label = connected_components(graph, directed=False)[1]
    root = np.full(label.max() + 1, np.iinfo(np.int64).max)
    np.minimum.at(root, label, keys)
    return {pair: root[label[np.searchsorted(keys, n[0])]] for pair, n in nodes.items()}


def half_of(roots: np.ndarray, seed: int) -> np.ndarray:
    """0 or 1 per track, fixed by the track and the seed only."""
    unique, inverse = np.unique(roots, return_inverse=True)
    bits = [sha256(f"{seed}:{int(r)}".encode()).digest()[0] & 1 for r in unique]
    return np.array(bits, np.int64)[inverse] if len(unique) else np.zeros(0, np.int64)


def split_database(database: Path, out: Path, seed: int = 42, min_matches: int = 15) -> list[Path]:
    """Write ``half0.db`` and ``half1.db``; the source database is only read."""
    with closing(sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT pair_id, data FROM two_view_geometries WHERE rows > 0 ORDER BY pair_id"
        ).fetchall()
    pairs = {pair_images(pid): np.frombuffer(d, np.uint32).reshape(-1, 2) for pid, d in rows}
    label = tracks(pairs)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for half in (0, 1):
        path = out / f"half{half}.db"
        shutil.copyfile(database, path)
        with closing(sqlite3.connect(path)) as db, db:
            for pid, _ in rows:
                pair = pair_images(pid)
                kept = pairs[pair][half_of(label[pair], seed) == half]
                if len(kept) < min_matches:
                    db.execute("DELETE FROM two_view_geometries WHERE pair_id = ?", (pid,))
                    db.execute("DELETE FROM matches WHERE pair_id = ?", (pid,))
                    continue
                for table in ("two_view_geometries", "matches"):
                    db.execute(
                        f"UPDATE {table} SET rows = ?, cols = 2, data = ? WHERE pair_id = ?",
                        (len(kept), kept.astype(np.uint32).tobytes(), pid),
                    )
        paths.append(path)
    return paths


def poses(rec) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """``name -> (world-to-camera rotation, camera centre)`` for every registered photo."""
    result = {}
    for image_id in rec.reg_image_ids():
        image = rec.images[image_id]
        matrix = np.asarray(image.cam_from_world().matrix())
        result[image.name] = (matrix[:, :3], np.asarray(image.projection_center()))
    return result


def _angle(rotation: np.ndarray) -> float:
    return float(np.degrees(np.arccos(np.clip((np.trace(rotation) - 1) / 2, -1, 1))))


def pose_differences(first: dict, second: dict, target: np.ndarray) -> dict[str, dict]:
    """Per common photo: rotation and viewpoint difference in degrees after a robust alignment.

    The frames are aligned with the photo pair that brings most photos into agreement, so a few
    wrong photos cannot pull the alignment. ``target`` is the scene centre in the first frame; a
    centre offset is reported as the angle it spans at the scene, which needs no physical scale.
    """
    names = sorted(first.keys() & second.keys())
    if len(names) < MIN_COMMON:
        return {}
    best = None
    for i, a in enumerate(names):
        rotation = first[a][0].T @ second[a][0]  # second world -> first world
        for b in names[i + 1 :]:
            u, v = first[b][1] - first[a][1], second[b][1] - second[a][1]
            if np.linalg.norm(v) < 1e-9 or np.linalg.norm(u) < 1e-9:
                continue
            scale = np.linalg.norm(u) / np.linalg.norm(v)
            result = {}
            for name in names:
                moved = scale * rotation @ (second[name][1] - second[a][1]) + first[a][1]
                turn = _angle(first[name][0] @ rotation @ second[name][0].T)
                distance = np.linalg.norm(first[name][1] - target)
                shift = np.degrees(np.arctan2(np.linalg.norm(moved - first[name][1]), distance))
                result[name] = {"rotation_deg": turn, "viewpoint_deg": float(shift)}
            score = float(np.median([max(r.values()) for r in result.values()]))
            if best is None or score < best[0]:
                best = (score, result)
    return best[1] if best else {}


def judge(names: list[str], differences: dict[str, dict], limit_deg: float) -> list[dict]:
    rows = []
    for name in sorted(names):
        diff = differences.get(name)
        if diff is None:
            rows.append({"photo": name, "verdict": "unsupported"})
            continue
        worst = max(diff.values())
        rows.append(
            {
                "photo": name,
                "verdict": "agree" if worst <= limit_deg else "conflict",
                **{key: round(value, 3) for key, value in diff.items()},
            }
        )
    return rows


def _map(database: Path, images: Path, out: Path, seed: int):
    import pycolmap

    out.mkdir(parents=True, exist_ok=True)
    maps = pycolmap.incremental_mapping(
        database,
        images,
        out,
        options=pycolmap.IncrementalPipelineOptions(
            num_threads=1, ba_use_gpu=False, random_seed=seed, min_model_size=3
        ),
    )
    return max(maps.values(), key=lambda r: (r.num_reg_images(), r.num_points3D()), default=None)


def check(
    database: Path, images: Path, reference, out: Path, limit_deg: float = 3.0, seed: int = 42
) -> dict:
    """Judge every photo registered in ``reference`` (a pycolmap reconstruction)."""
    names = list(poses(reference))
    halves = [
        _map(path, images, out / path.stem, seed)
        for path in split_database(database, out / "split", seed)
    ]
    differences: dict = {}
    if all(halves):
        first = poses(halves[0])
        target = np.median(np.array([p.xyz for p in halves[0].points3D.values()]), axis=0)
        differences = pose_differences(first, poses(halves[1]), target)
    photos = judge(names, differences, limit_deg)
    counts = {
        v: sum(p["verdict"] == v for p in photos) for v in ("agree", "conflict", "unsupported")
    }
    return {
        "version": VERSION,
        "limit_deg": limit_deg,
        "seed": seed,
        "registered": len(names),
        "half_registered": [h.num_reg_images() if h else 0 for h in halves],
        "half_points": [h.num_points3D() if h else 0 for h in halves],
        **counts,
        "trusted": bool(names) and counts["agree"] == len(names),
        "photos": photos,
    }


def check_repeated(database: Path, images: Path, reference, out: Path, seeds, **options) -> dict:
    """Repeat the check over several random splits.

    With few matches one split alone also doubts right poses, because half the evidence is too
    little to map. A photo that no split confirms is ``rejected``; one confirmed by fewer than
    half of the splits is ``weak``; the rest are ``confirmed``.
    """
    runs = [check(database, images, reference, out / f"seed{s}", seed=s, **options) for s in seeds]
    agreed = dict.fromkeys((p["photo"] for p in runs[0]["photos"]), 0)
    for row in (p for r in runs for p in r["photos"]):
        agreed[row["photo"]] += row["verdict"] == "agree"
    photos = summarise(agreed, len(runs))
    return {"version": VERSION, "seeds": list(seeds), "photos": photos, "runs": runs}


def summarise(agreed: dict[str, int], splits: int) -> list[dict]:
    def verdict(count):
        return "rejected" if count == 0 else "weak" if count < splits / 2 else "confirmed"

    return [
        {"photo": name, "agreed": count, "splits": splits, "verdict": verdict(count)}
        for name, count in sorted(agreed.items())
    ]


def main(argv: list[str] | None = None) -> int:
    """``python -m ai.pose_trust <run folder> <photos> <new folder>`` for a run folder that holds
    ``database.db`` and ``sparse/`` (``scripts.engines sfm`` or ``scripts.matching_sweep``)."""
    import argparse
    import json

    import pycolmap

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run", type=Path)
    parser.add_argument("photos", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="11,12,13,14,15")
    args = parser.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"refusing to write into existing {args.out}")
    pycolmap.logging.minloglevel = 2
    models = [pycolmap.Reconstruction(p) for p in sorted((args.run / "sparse").iterdir())]
    best = max(models, key=lambda r: (r.num_reg_images(), r.num_points3D()))
    seeds = [int(s) for s in args.seeds.split(",")]
    report = check_repeated(args.run / "database.db", args.photos, best, args.out, seeds)
    (args.out / "trust.json").write_text(json.dumps(report, indent=1), "utf-8")
    for row in report["photos"]:
        print(row["photo"], row["verdict"], f"{row['agreed']}/{row['splits']}")
    return 1 if any(r["verdict"] == "rejected" for r in report["photos"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
