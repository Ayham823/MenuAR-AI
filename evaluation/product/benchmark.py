"""Run product engines on one shared set of photos and check every model.

    python -m evaluation.product.benchmark prepare <set> <photo folder> [--count 24] [--source ...]
    python -m evaluation.product.benchmark run <set> <engine> [<engine> ...]
    python -m evaluation.product.benchmark table

Sets and results stay under ``.local/menuar-data/engine-runs/product-benchmark`` and are never
overwritten. Engines run through ``backend.playground.run_engine``, the same path as the product,
one after another. A set that an engine cannot take is recorded as ``incompatible``, not as failed.
"""

from __future__ import annotations

import argparse
import base64
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / ".local/menuar-data/engine-runs/product-benchmark"
MAX_BYTES = 8 * 1024**2


def prepare(args) -> None:
    import cv2
    import numpy as np

    from backend import level_generation

    files = sorted(
        p for p in args.photos.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png")
    )
    keep = np.unique(np.round(np.arange(args.count) * len(files) / args.count).astype(int))
    files = [files[i] for i in keep if i < len(files)]
    folder = RUNS / args.set
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise SystemExit(f"{args.set} exists already; choose a new name")
    # The Playground takes 24 photos at once. Video frames for a local trial may be more.
    level_generation.MAX_IMAGES = max(level_generation.MAX_IMAGES, args.count)
    level_generation.MAX_PHOTO_BYTES = level_generation.MAX_SESSION_BYTES
    photos = []
    for path in files:
        data = path.read_bytes()
        if path.suffix.lower() == ".png":
            data = cv2.imencode(".jpg", cv2.imread(str(path)), [cv2.IMWRITE_JPEG_QUALITY, 95])[
                1
            ].tobytes()
        photos.append(base64.b64encode(data).decode())
    record = {
        "set": args.set,
        "source": args.source,
        "kind": args.kind,
        "rings": args.rings,
        "originals": [p.name for p in files],
        "photos": level_generation.prepare(photos, folder),
        "created": datetime.now(UTC).isoformat(),
    }
    (folder / "set.json").write_text(json.dumps(record, indent=1), "utf-8")
    print(args.set, len(files), "photos")


def traced(playground):
    """Use ``ai.engine_trace`` until ``run_engine`` does so itself."""
    original = playground.run_measured

    def run(args, *, cwd, **kwargs):
        at = args.index("resources.json") + 1 if "resources.json" in args else None
        if at and args[at] != "ai.engine_trace":
            shutil.copyfile(ROOT / "ai/engine_trace.py", Path(cwd) / "ai/engine_trace.py")
            args = [*args[:at], "ai.engine_trace", *args[at:]]
        return original(args, cwd=cwd, **kwargs)

    playground.run_measured = run


LOCAL = {
    # engines that are not pinned yet run from the working tree, and the record says so
    "outline-hull-v2": (
        "ai.outline_hull_v2",
        (
            "ai/outline_hull_v2.py",
            "ai/outline_hull.py",
            "ai/surface.py",
            "ai/surface_realism.py",
            "ai/food_cut.py",
            "ai/food_mask.py",
            "ai/textured_ar.py",
            "ai/ar_model.py",
            "scripts/surface.py",
            "scripts/orbit_video.py",
        ),
    )
}


def unpinned(playground) -> None:
    from backend.engine_catalog import SURFACE, EngineVersion

    original = playground.checkout
    for name, (module, sources) in LOCAL.items():
        if name in playground.ENGINES:
            continue
        playground.ENGINES[name] = EngineVersion(
            id=name, order=999, title=name, summary="Local trial", limits="Local trial",
            engines=("E02", "E03"), commit="0" * 40, sources=sources, result=SURFACE,
            command=(module, "{inputs}", "{output}", "--id", "{id}", "--level", "{version}"),
        )  # fmt: skip
        playground.VERSIONS[name] = "working-tree"

    def checkout(level, location):
        if playground.VERSIONS[level] != "working-tree":
            return original(level, location)
        for source in playground.sources(level):
            path = location / source
            path.parent.mkdir(exist_ok=True, parents=True)
            (path.parent / "__init__.py").touch()
            shutil.copyfile(ROOT / source, path)
        return {
            source: playground.digest(location / source) for source in playground.sources(level)
        }

    playground.checkout = checkout


def run(args) -> None:
    from ai import geometry_check
    from backend import playground

    traced(playground)
    unpinned(playground)
    folder = RUNS / args.set
    record = json.loads((folder / "set.json").read_bytes())
    for engine in args.engines:
        result = folder / f"{engine}.json"
        if result.exists() or (folder / engine).exists():
            print(engine, "already recorded")
            continue
        trial = {"commit": playground.VERSIONS[engine]}
        if engine == "plate-orbit-v1" and record["rings"] != "12,12":
            trial |= {"status": "incompatible", "reason": "needs_two_rings_of_twelve"}
        else:
            playground.run_engine(folder, engine, trial, record["photos"])
            if trial["status"] == "succeeded":
                trial["check"] = geometry_check.check_run(folder, engine)
        result.write_text(json.dumps(trial, indent=1), "utf-8")
        check = trial.get("check", {})
        print(
            args.set, engine, trial["status"], trial.get("reason"), trial.get("seconds"),
            check.get("status"), check.get("reasons"), flush=True,
        )  # fmt: skip


COLUMNS = (
    ("photos", lambda s, t, c, m: len(s["photos"])),
    ("linked", lambda s, t, c, m: (t.get("metrics") or {}).get("registered")),
    ("sparse points", lambda s, t, c, m: (t.get("metrics") or {}).get("sparse_points")),
    ("reproj. px", lambda s, t, c, m: (t.get("metrics") or {}).get("mean_reprojection_px")),
    ("engine", lambda s, t, c, m: t["status"] + (f": {t['reason']}" if t.get("reason") else "")),
    ("check", lambda s, t, c, m: c.get("status") and c["status"] + (f": {c['reason']}" if c["reason"] else "")),
    ("outlines agree", lambda s, t, c, m: m.get("outlines_agreement")),
    ("outline IoU", lambda s, t, c, m: m.get("silhouette_iou_median")),
    ("food seen covered", lambda s, t, c, m: m.get("food_coverage")),
    ("food surface near", lambda s, t, c, m: m.get("food_surface_coverage")),
    ("background", lambda s, t, c, m: m.get("background_share")),
    ("parts", lambda s, t, c, m: m.get("components")),
    ("triangles", lambda s, t, c, m: m.get("triangles")),
    ("colour dB", lambda s, t, c, m: m.get("texture_psnr_db")),
    ("GLB MB", lambda s, t, c, m: _mb(t, "glb")),
    ("USDZ MB", lambda s, t, c, m: _mb(t, "usdz")),
    ("seconds", lambda s, t, c, m: t.get("seconds")),
    ("CPU s", lambda s, t, c, m: (t.get("resources") or {}).get("cpu_seconds")),
    ("peak GB", lambda s, t, c, m: _gb((t.get("resources") or {}).get("peak_rss_bytes"))),
)  # fmt: skip


def _mb(trial, kind):
    entry = (trial.get("files") or {}).get(kind)
    return round(entry["bytes"] / 1e6, 2) if entry else None


def _gb(value):
    return round(value / 1e9, 2) if value else None


def table(_) -> None:
    print("| set | engine | " + " | ".join(name for name, _ in COLUMNS) + " |")
    print("|" + " --- |" * (len(COLUMNS) + 2))
    for path in sorted(RUNS.glob("*/*.json")):
        if path.name == "set.json":
            continue
        if not (path.parent / "set.json").is_file() or path.name == "set.json":
            continue
        record = json.loads((path.parent / "set.json").read_bytes())
        trial = json.loads(path.read_bytes())
        check = trial.get("check") or {}
        cells = [get(record, trial, check, check.get("metrics") or {}) for _, get in COLUMNS]
        cells = ["" if value is None else str(value) for value in cells]
        print(f"| {path.parent.name} | {path.stem} | " + " | ".join(cells) + " |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("prepare")
    one.add_argument("set")
    one.add_argument("photos", type=Path)
    one.add_argument("--count", type=int, default=24)
    one.add_argument("--source", required=True)
    one.add_argument("--kind", choices=["real", "replica", "synthetic"], required=True)
    one.add_argument("--rings", default=None, help="12,12 for two rings around a round plate")
    one.set_defaults(call=prepare)
    two = commands.add_parser("run")
    two.add_argument("set")
    two.add_argument("engines", nargs="+")
    two.set_defaults(call=run)
    commands.add_parser("table").set_defaults(call=table)
    args = parser.parse_args()
    args.call(args)


if __name__ == "__main__":
    main()
