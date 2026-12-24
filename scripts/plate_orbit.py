"""Textured 3D food from photos taken around a round, light plate (``plate-orbit-v1``).

    python -m scripts.plate_orbit build <photos> <new-folder> --rings 12,12,12 [--plate-mm 260]
    python -m scripts.plate_orbit unseen <photos> <new-folder> --rings 12,12,12 --skip 4,10,16

Photos are read in name order, one ring (camera height) after the other, with equal turns inside
a ring. ``build`` writes ``summary.json`` and a GLB/USDZ package. ``unseen`` leaves photos out of
every step and scores the model at those viewpoints. ``turns`` measures how well wrong turns are
corrected on photos that have equal turns. No feature matching and no weights.
"""

from __future__ import annotations

import argparse
import json
import platform
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parent.parent


def load(folder: Path, rings: str):
    import cv2

    from ai.surface import image_files

    files = image_files(folder)
    counts = [int(n) for n in rings.split(",")]
    if sum(counts) != len(files) or min(counts) < 6:
        raise SystemExit(f"--rings {rings} does not match {len(files)} photos (at least 6 a ring)")
    images = [cv2.cvtColor(cv2.imread(str(f)), cv2.COLOR_BGR2RGB) for f in files]
    if len({i.shape for i in images}) != 1:
        raise SystemExit("all photos must have the same size and zoom")
    return files, images, [ring for ring, n in enumerate(counts) for _ in range(n)]


def main(argv: list[str] | None = None) -> int:
    import cv2

    from ai import plate_orbit
    from scripts.surface import package

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["build", "unseen", "turns"])
    parser.add_argument("photos", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--rings", required=True, help="photos per camera height, e.g. 12,12")
    parser.add_argument("--step", type=float, help="degrees between photos (default 360 / ring)")
    parser.add_argument("--skip", default="", help="unseen: photo numbers, counted from 1")
    parser.add_argument("--uneven", action="store_true", help="correct unequal turns (handheld)")
    parser.add_argument("--plate-mm", type=float, help="measured plate diameter for real size")
    parser.add_argument("--id", default="plate-orbit-result")
    parser.add_argument("--class", dest="data_class", default="preview")
    parser.add_argument("--source", default="Local photos")
    parser.add_argument("--note", default="Shape from outlines: hollows are not modelled.")
    parser.add_argument("--level")
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {args.out}")
    cv2.setNumThreads(1)
    files, images, rings = load(args.photos, args.rings)
    step = args.step or 360 / rings.count(0)
    options = plate_orbit.Options(step_deg=step)
    skip = tuple(int(n) - 1 for n in args.skip.split(",") if n)
    if (args.command == "unseen") != bool(skip):
        raise SystemExit("--skip belongs to the unseen command and is required there")
    if args.command == "turns":
        rows = [
            plate_orbit.turn_recovery(images, rings, options, spread, seed)
            for spread, seed in ((0, 1), (4, 1), (4, 2), (8, 1), (8, 2))
        ]
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "turns.json").write_text(json.dumps(rows, indent=1), "utf-8")
        print(*rows, sep="\n")
        return 0
    started = monotonic()
    mesh, report = plate_orbit.build(
        images, [f.name for f in files], rings, options, skip, args.uneven
    )
    scale = None
    if args.plate_mm:
        scale = {
            "method": "plate diameter",
            "metres_per_unit": args.plate_mm / 2000,
            "meaning": f"Size from a plate stated to be {args.plate_mm:g} mm across.",
        }
    summary = {
        "format": "menuar.plate-orbit.v1",
        "version": plate_orbit.VERSION,
        "options": asdict(options),
        "rings": rings,
        "skipped": [files[i].name for i in skip],
        "inputs": [{"name": f.name, "sha256": sha256(f.read_bytes()).hexdigest()} for f in files],
        "registered": len(files) - len(skip),
        "faces": int(len(mesh["faces"])),
        "scale": scale,
        "host": {"python": platform.python_version(), "machine": platform.machine()},
        **report,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    if skip:
        summary["unseen"] = plate_orbit.score_unseen(mesh, skip, rings)
    else:
        manifest = package(
            mesh,
            summary,
            args.out,
            ident=args.id,
            title=f"Food on a round plate ({plate_orbit.VERSION})",
            data_class=args.data_class,
            source=args.source,
            note=args.note,
            level=args.level,
        )
        summary["package"] = {k: manifest[k] for k in ("id", "scale", "mesh", "files")}
    summary["seconds"] = round(monotonic() - started, 1)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    found = report["calibration"]
    print(json.dumps({k: found[k] for k in found if k != "trace"}))
    print(json.dumps(summary.get("unseen") or summary["package"], indent=1), summary["seconds"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
