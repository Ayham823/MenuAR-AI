"""Closed textured food model from linked photos and their food masks (``ai.outline_hull``).

python -m scripts.outline_hull <photos> <masks> <sparse-model> <new-folder> --id <id>
    --source "..." --note "..." [--hold-out 4] [--models <folder>]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from hashlib import sha256
from pathlib import Path
from time import monotonic

ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("photos", "masks", "model", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--id", required=True)
    parser.add_argument("--title", default="Closed model from outlines (outline-hull-v1)")
    parser.add_argument("--class", dest="data_class", default="real_reconstruction")
    parser.add_argument("--source", required=True)
    parser.add_argument("--note", required=True)
    parser.add_argument("--level")
    parser.add_argument(
        "--hold-out", type=int, default=4, help="score on every n-th photo; 0: none"
    )
    parser.add_argument("--models", type=Path, help="also copy the package into this folder")
    args = parser.parse_args(argv)

    from ai import outline_hull
    from scripts.surface import package

    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {args.out}; choose a new folder")
    clock = monotonic()
    views, outlines, cloud = outline_hull.load(args.photos, args.masks, args.model)
    held_out = [v.name for v in views[args.hold_out - 1 :: args.hold_out]] if args.hold_out else []
    summary, mesh = outline_hull.build(views, outlines, cloud, held_out=held_out)
    summary |= {
        "format": "menuar.outline-hull.v1",
        "registered": len(views),
        "held_out_photos": held_out,
        "inputs": [
            {"name": v.name, "sha256": sha256((args.photos / v.name).read_bytes()).hexdigest()}
            for v in views
        ],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    if mesh:
        manifest = package(
            mesh,
            summary,
            args.out,
            ident=args.id,
            title=args.title,
            data_class=args.data_class,
            source=args.source,
            note=args.note,
            level=args.level,
        )
        summary["package"] = {key: manifest[key] for key in ("id", "scale", "mesh", "files")}
        if args.models:
            args.models.mkdir(parents=True, exist_ok=True)
            for suffix in ("glb", "usdz", "json"):
                target = args.models / f"{args.id}.{suffix}"
                if target.exists():
                    raise SystemExit(f"{target} exists; packages are immutable")
                shutil.copyfile(args.out / target.name, target)
    summary["seconds"] = round(monotonic() - clock, 1)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    keys = ("status", "reason", "photos_used", "faces", "texture", "held_out", "point_depth")
    print(json.dumps({key: summary.get(key) for key in (*keys, "seconds")}, indent=1))
    return 0 if mesh else 2


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
