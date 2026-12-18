"""Matching sweep: the COLMAP v1 recipe against stronger SIFT matching settings on the same photos.

Every configuration uses PyCOLMAP's own SIFT (no learned weights), one thread and mapper seed 42,
so the comparison changes only the named matching options. Usage:

    python -m scripts.matching_sweep --images <prepared folder> --out <new folder> [--config ...]
"""

from __future__ import annotations

import argparse
import json
import platform
import sqlite3
import time
from hashlib import sha256
from pathlib import Path

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}

# Each config only lists what differs from the v1 recipe (scripts.engines sfm --cpu-profile).
CONFIGS: dict[str, dict] = {
    "v1": {},
    "feat8k": {"max_num_features": 8192},
    "res1600": {"max_num_features": 8192, "max_image_size": 1600},
    "dsp-affine": {"max_num_features": 8192, "dsp": True, "affine": True},
    "guided": {"max_num_features": 8192, "guided": True},
    "stationary": {"max_num_features": 8192, "stationary": True},
    "relaxed": {"max_num_features": 8192, "relaxed": True},
    "sequential": {"max_num_features": 8192, "matcher": "sequential"},
    "dsp-guided": {"max_num_features": 8192, "dsp": True, "affine": True, "guided": True},
    "dsp-guided-1600": {
        "max_num_features": 8192,
        "max_image_size": 1600,
        "dsp": True,
        "affine": True,
        "guided": True,
    },
    "full": {
        "max_num_features": 8192,
        "dsp": True,
        "affine": True,
        "guided": True,
        "relaxed": True,
    },
}


def _images(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)


def _verified_pairs(database: Path, min_inliers: int) -> int:
    with sqlite3.connect(database) as db:
        return db.execute(
            "SELECT COUNT(*) FROM two_view_geometries WHERE rows >= ? AND config >= 2",
            (min_inliers,),
        ).fetchone()[0]


def distinct_views(rec, min_degrees: float = 0.5) -> int:
    """Registered photos whose viewing direction differs by at least ``min_degrees``.

    Measured around the median 3D point, so photos taken from the same spot (for example a video
    paused on a turntable) count once. A model of 14 photos from one viewpoint has 1 distinct view.
    """
    import numpy as np

    if not rec.num_points3D():
        return 0
    centre = np.median(np.array([p.xyz for p in rec.points3D.values()]), axis=0)
    kept: list = []
    for image_id in sorted(rec.reg_image_ids()):
        ray = rec.images[image_id].projection_center() - centre
        ray = ray / np.linalg.norm(ray)
        if all(np.degrees(np.arccos(np.clip(ray @ other, -1, 1))) >= min_degrees for other in kept):
            kept.append(ray)
    return len(kept)


def run(name: str, images: Path, out: Path, threads: int = 1) -> dict:
    import pycolmap

    cfg = CONFIGS[name]
    out.mkdir(parents=True)
    database = out / "database.db"
    extraction = pycolmap.FeatureExtractionOptions()
    extraction.num_threads = threads
    extraction.use_gpu = False
    extraction.max_image_size = cfg.get("max_image_size", 1200)
    extraction.sift.max_num_features = cfg.get("max_num_features", 2048)
    if cfg.get("dsp"):
        extraction.sift.domain_size_pooling = True
    if cfg.get("affine"):
        extraction.sift.estimate_affine_shape = True
    if cfg.get("upright"):
        extraction.sift.upright = True
    if "peak_threshold" in cfg:
        extraction.sift.peak_threshold = cfg["peak_threshold"]
    reader = pycolmap.ImageReaderOptions()
    reader.camera_model = "SIMPLE_RADIAL"
    matching = pycolmap.FeatureMatchingOptions(num_threads=threads, use_gpu=False)
    if cfg.get("guided"):
        matching.guided_matching = True
    # COLMAP's matcher needs this to hold all affine-shape features of one image.
    matching.max_num_matches = max(32768, extraction.sift.max_num_features * 2)
    verification = pycolmap.TwoViewGeometryOptions()
    if cfg.get("stationary"):
        # Drop matches that do not move between views (fixed rig, background, overlays).
        verification.filter_stationary_matches = True
    mapping = pycolmap.IncrementalPipelineOptions(
        num_threads=threads, ba_use_gpu=False, random_seed=42, min_model_size=3
    )
    if cfg.get("relaxed"):
        # Lower acceptance limits so weakly overlapping views can join (more risk of bad poses;
        # reprojection error and track length are reported to show it).
        verification.min_num_inliers = 12
        mapping.min_num_matches = 12
        mapping.mapper.init_min_num_inliers = 50
        mapping.mapper.abs_pose_min_num_inliers = 15
        mapping.mapper.abs_pose_min_inlier_ratio = 0.15
        mapping.mapper.init_min_tri_angle = 8.0
        mapping.init_num_trials = 400
    started = time.perf_counter()
    pycolmap.extract_features(
        database,
        images,
        camera_mode=pycolmap.CameraMode.SINGLE,
        reader_options=reader,
        extraction_options=extraction,
        device=pycolmap.Device.cpu,
    )
    extracted = time.perf_counter()
    if cfg.get("matcher") == "sequential":
        pairing = pycolmap.SequentialPairingOptions(overlap=5, quadratic_overlap=True)
        pycolmap.match_sequential(
            database,
            matching_options=matching,
            pairing_options=pairing,
            verification_options=verification,
            device=pycolmap.Device.cpu,
        )
    else:
        pycolmap.match_exhaustive(
            database,
            matching_options=matching,
            verification_options=verification,
            device=pycolmap.Device.cpu,
        )
    matched = time.perf_counter()
    maps = pycolmap.incremental_mapping(database, images, out / "sparse", options=mapping)
    finished = time.perf_counter()
    files = _images(images)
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
    linked = sorted({name for m in models for name in m["images"]})
    summary = {
        "format": "menuar.matching-sweep.v1",
        "config": name,
        "settings": cfg,
        "engine": {"pycolmap": pycolmap.__version__, "threads": threads, "seed": 42},
        "host": {"python": platform.python_version(), "machine": platform.machine()},
        "inputs": [{"name": p.name, "sha256": sha256(p.read_bytes()).hexdigest()} for p in files],
        "photos": len(files),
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
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--config", action="append", choices=sorted(CONFIGS))
    parser.add_argument("--threads", type=int, default=1)
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {args.out}")
    rows = []
    for name in args.config or list(CONFIGS):
        s = run(name, args.images.resolve(), args.out / name, args.threads)
        rows.append(s)
        print(
            f"{name:18s} pairs={s['verified_pairs']:3d} largest={s['largest_registered']:2d}/"
            f"{s['photos']} distinct={s['largest_distinct_views']:2d} linked={s['linked_any_model']:2d} models={len(s['models'])} "
            f"points={s['largest_points']:6d} reproj={s['largest_reprojection_px']} "
            f"t={s['seconds']['total']}s",
            flush=True,
        )
    (args.out / "sweep.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
