"""Learned matching: ALIKED keypoints and LightGlue matches fed to the same COLMAP mapper as v1.

The PyPI PyCOLMAP 4.2.1 wheel lists ALIKED and LightGlue but is built without ONNX, so it aborts
with "ALIKED feature extraction requires ONNX support". This script runs COLMAP's own pinned ONNX
exports (the files and SHA-256 digests compiled into PyCOLMAP 4.2.1) with ONNX Runtime and follows
COLMAP's ``aliked.cc`` and ``lightglue.cc`` pre- and post-processing. Keypoints and matches go
into a COLMAP database; geometric verification and incremental mapping are PyCOLMAP's, with the
v1 mapper settings (one thread, seed 42). Usage:

    python -m scripts.learned_matching --images <prepared folder> --weights <folder> --out <new folder>

The weights are not committed. Download them from the COLMAP 3.13.0 release (see ``WEIGHTS``);
the script refuses files whose digest differs.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from hashlib import sha256
from itertools import combinations
from pathlib import Path

from scripts.matching_sweep import _images, _verified_pairs, distinct_views

RELEASE = "https://github.com/colmap/colmap/releases/download/3.13.0"
# Same URLs and digests as kDefaultAliked*Uri in the PyCOLMAP 4.2.1 binary.
WEIGHTS = {
    "aliked-n16rot.onnx": "39c423d0a6f03d39ec89d3d1d61853765c2fb6a8b8381376c703e5758778a547",
    "aliked-lightglue.onnx": "b9a5de7204648b18a8cf5dcac819f9d30de1a5961ef03756803c8b86c2dceb8d",
}

# COLMAP defaults: ALIKED max_image_size 1600, max_num_features 2048, min_score 0.2;
# ALIKED LightGlue min_score 0.1.
CONFIGS: dict[str, dict] = {
    "aliked-lg": {"max_image_size": 1600, "max_num_features": 2048},
    "aliked-lg-4k": {"max_image_size": 1600, "max_num_features": 4096},
}
KEYPOINT_MIN_SCORE = 0.2
MATCH_MIN_SCORE = 0.1


def check_weights(folder: Path) -> dict[str, Path]:
    paths = {}
    for name, digest in WEIGHTS.items():
        path = folder / name
        if not path.is_file():
            raise SystemExit(f"missing {path}; download {RELEASE}/{name}")
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{path} does not match the pinned SHA-256 {digest}")
        paths[name] = path
    return paths


def _session(path: Path, threads: int):
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    # The arena keeps the largest activation per shape; without it ALIKED at 1600 px needs
    # about 2 GB instead of growing past 7 GB over a run.
    options.enable_cpu_mem_arena = False
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def load_rgb(path: Path, max_image_size: int):
    """RGB float CHW in [0, 1] and the scale back to original pixels, as COLMAP's reader does."""
    import numpy as np
    from PIL import Image

    with Image.open(path) as image:
        image = image.convert("RGB")
        width, height = image.size
        if max(width, height) > max_image_size:
            scale = max_image_size / max(width, height)
            image = image.resize(
                (round(width * scale), round(height * scale)), Image.Resampling.BILINEAR
            )
        array = np.asarray(image, dtype=np.uint8)
    scale_xy = (width / array.shape[1], height / array.shape[0])
    return array, (width, height), scale_xy


def pad32(chw):
    """Replicate the right and bottom edges up to a multiple of 32 (COLMAP ``InputPadder``)."""
    import numpy as np

    _, height, width = chw.shape
    padded_h, padded_w = -(-height // 32) * 32, -(-width // 32) * 32
    return np.pad(chw, ((0, 0), (0, padded_h - height), (0, padded_w - width)), mode="edge")


def extract(session, array, max_num_features: int):
    """ALIKED keypoints in COLMAP pixel convention (pixel centre at +0.5) and descriptors."""
    import numpy as np

    height, width = array.shape[:2]
    chw = np.ascontiguousarray(array.transpose(2, 0, 1), dtype=np.float32) / np.float32(255)
    padded = pad32(chw)[None]
    keypoints, descriptors, scores = session.run(
        None,
        {
            "image": padded,
            "max_keypoints": np.array(max_num_features, dtype=np.int64),
            "min_score": np.array(KEYPOINT_MIN_SCORE, dtype=np.float32),
        },
    )
    keypoints, descriptors, scores = keypoints[0], descriptors[0], scores[0]
    scale = np.array([0.5 * (padded.shape[3] - 1), 0.5 * (padded.shape[2] - 1)], np.float32)
    pixels = (keypoints + 1.0) * scale + 0.5
    keep = (
        (scores >= KEYPOINT_MIN_SCORE)
        & (pixels[:, 0] >= 0)
        & (pixels[:, 0] < width)
        & (pixels[:, 1] >= 0)
        & (pixels[:, 1] < height)
    )
    return pixels[keep].astype(np.float32), descriptors[keep].astype(np.float32)


def match(session, kp0, desc0, size0, kp1, desc1, size1):
    """LightGlue matches (index pairs), keeping scores >= MATCH_MIN_SCORE."""
    import numpy as np

    matches0, scores0 = session.run(
        None,
        {
            "kpts0": (kp0 - 0.5)[None].astype(np.float32),
            "kpts1": (kp1 - 0.5)[None].astype(np.float32),
            "desc0": desc0[None],
            "desc1": desc1[None],
            "image_size0": np.array([size0], dtype=np.float32),
            "image_size1": np.array([size1], dtype=np.float32),
        },
    )
    idx0 = np.nonzero((matches0 >= 0) & (scores0 >= MATCH_MIN_SCORE))[0]
    return np.stack([idx0, matches0[idx0]], axis=1).astype(np.uint32)


def run(name: str, images: Path, weights: dict[str, Path], out: Path, threads: int = 1) -> dict:
    import numpy as np
    import pycolmap

    cfg = CONFIGS[name]
    out.mkdir(parents=True)
    database = out / "database.db"
    files = _images(images)
    reader = pycolmap.ImageReaderOptions()
    reader.camera_model = "SIMPLE_RADIAL"
    pycolmap.Database.open(database).close()
    pycolmap.import_images(database, images, pycolmap.CameraMode.SINGLE, options=reader)
    extractor = _session(weights["aliked-n16rot.onnx"], threads)
    matcher = _session(weights["aliked-lightglue.onnx"], threads)
    started = time.perf_counter()
    features = {}
    db = pycolmap.Database.open(database)
    try:
        ids = {image.name: image.image_id for image in db.read_all_images()}
        for path in files:
            array, size, (sx, sy) = load_rgb(path, cfg["max_image_size"])
            kp, desc = extract(extractor, array, cfg["max_num_features"])
            kp = kp * np.array([sx, sy], np.float32)
            rows = np.zeros((len(kp), 6), np.float32)
            rows[:, :2], rows[:, 2], rows[:, 5] = kp, 1.0, 1.0  # identity affine shape
            db.write_keypoints(ids[path.name], rows)
            features[path.name] = (kp, desc, size)
        extracted = time.perf_counter()
        raw_matches = 0
        pairs = []
        for a, b in combinations([p.name for p in files], 2):
            kp0, desc0, size0 = features[a]
            kp1, desc1, size1 = features[b]
            pair = match(matcher, kp0, desc0, size0, kp1, desc1, size1)
            db.write_matches(ids[a], ids[b], pair)
            raw_matches += len(pair)
            pairs.append(f"{a} {b}")
    finally:
        db.close()
    (out / "pairs.txt").write_text("\n".join(pairs) + "\n", encoding="utf-8")
    verification = pycolmap.TwoViewGeometryOptions()
    pycolmap.verify_matches(database, out / "pairs.txt", options=verification)
    matched = time.perf_counter()
    mapping = pycolmap.IncrementalPipelineOptions(
        num_threads=threads, ba_use_gpu=False, random_seed=42, min_model_size=3
    )
    maps = pycolmap.incremental_mapping(database, images, out / "sparse", options=mapping)
    finished = time.perf_counter()
    models = []
    for key, rec in sorted(maps.items()):
        ply = out / f"model{key}.ply"
        rec.export_PLY(ply)
        models.append(
            {
                "id": key,
                "registered": rec.num_reg_images(),
                "images": sorted(rec.images[i].name for i in rec.reg_image_ids()),
                "points": rec.num_points3D(),
                "mean_reprojection_px": round(rec.compute_mean_reprojection_error(), 4),
                "mean_track_length": round(rec.compute_mean_track_length(), 3),
                "distinct_views": distinct_views(rec),
                "ply_sha256": sha256(ply.read_bytes()).hexdigest(),
            }
        )
    largest = max(models, key=lambda m: (m["registered"], m["points"]), default=None)
    linked = sorted({n for m in models for n in m["images"]})
    import onnxruntime

    summary = {
        "format": "menuar.learned-matching.v1",
        "config": name,
        "settings": {
            **cfg,
            "keypoint_min_score": KEYPOINT_MIN_SCORE,
            "match_min_score": MATCH_MIN_SCORE,
        },
        "weights": {n: {"url": f"{RELEASE}/{n}", "sha256": d} for n, d in WEIGHTS.items()},
        "engine": {
            "pycolmap": pycolmap.__version__,
            "onnxruntime": onnxruntime.__version__,
            "threads": threads,
            "seed": 42,
        },
        "host": {"python": platform.python_version(), "machine": platform.machine()},
        "inputs": [{"name": p.name, "sha256": sha256(p.read_bytes()).hexdigest()} for p in files],
        "photos": len(files),
        "keypoints_mean": round(sum(len(f[0]) for f in features.values()) / len(features), 1),
        "raw_matches": raw_matches,
        "verified_pairs": _verified_pairs(database, verification.min_num_inliers),
        "models": models,
        "largest_registered": largest["registered"] if largest else 0,
        "largest_points": largest["points"] if largest else 0,
        "largest_distinct_views": largest["distinct_views"] if largest else 0,
        "largest_reprojection_px": largest["mean_reprojection_px"] if largest else None,
        "linked_any_model": len(linked),
        "seconds": {
            "extract": round(extracted - started, 1),
            "match": round(matched - extracted, 1),
            "map": round(finished - matched, 1),
            "total": round(finished - started, 1),
        },
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", action="append", choices=sorted(CONFIGS))
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {args.out}")
    weights = check_weights(args.weights)
    rows = []
    for name in args.config or list(CONFIGS):
        s = run(name, args.images.resolve(), weights, args.out / name, args.threads)
        rows.append(s)
        print(
            f"{name:14s} kp={s['keypoints_mean']:7.1f} pairs={s['verified_pairs']:3d} "
            f"largest={s['largest_registered']:2d}/{s['photos']} "
            f"distinct={s['largest_distinct_views']:2d} linked={s['linked_any_model']:2d} "
            f"models={len(s['models'])} points={s['largest_points']:6d} "
            f"reproj={s['largest_reprojection_px']} t={s['seconds']['total']}s",
            flush=True,
        )
    (args.out / "sweep.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
