"""Score a finished ``scripts.surface`` run against an overhead depth image."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import fields
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def load_reference(folder: Path, masks: Path, focal: float, unit: float):
    import cv2

    from ai.depth_reference import Reference

    image = cv2.cvtColor(cv2.imread(str(folder / "rgb.png")), cv2.COLOR_BGR2RGB)
    depth = cv2.imread(str(folder / "depth_raw.png"), cv2.IMREAD_UNCHANGED) * unit
    h, w = depth.shape
    K = np.array([[focal, 0, (w - 1) / 2], [0, focal, (h - 1) / 2], [0, 0, 1]])
    sheet, food = (cv2.imread(str(masks / f"{n}.png"), 0) > 127 for n in ("sheet", "food"))
    return Reference(image, depth, K, sheet, food)


def align_run(ref, photos: Path, run: Path):
    """``(summary, verts, faces, move, report)``; reuses the run's poses and depths.

    This writes the run's ``summary.json`` again, with the times of the repeat."""
    from ai import depth_reference, surface

    saved = json.loads((run / "summary.json").read_text("utf-8"))
    known = {f.name for f in fields(surface.Options)}
    options = surface.Options(**{k: v for k, v in saved["options"].items() if k in known})
    summary, mesh = surface.run(photos, run, options, resume=True)
    if mesh is None:
        raise SystemExit(f"the run has no model: {summary.get('reason')}")
    move, report = depth_reference.align(ref, *depth_reference.shared_points(ref, mesh["views"]))
    return summary, surface.to_world(mesh), mesh["faces"], move, report


def main(argv: list[str] | None = None) -> int:
    from ai import depth_reference

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos", type=Path, help="photos of the run")
    parser.add_argument("run", type=Path, help="run folder; its saved poses and depths are reused")
    parser.add_argument("reference", type=Path, help="folder with rgb.png and depth_raw.png")
    parser.add_argument("masks", type=Path, help="folder with sheet.png and food.png")
    parser.add_argument("out", type=Path, help="new JSON file")
    parser.add_argument("--focal", type=float, required=True, help="overhead focal length in px")
    parser.add_argument("--unit", type=float, default=1e-4, help="metres per depth step")
    args = parser.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"{args.out} exists; choose a new file")
    ref = load_reference(args.reference, args.masks, args.focal, args.unit)
    summary, verts, faces, move, report = align_run(ref, args.photos, args.run)
    result = {"version": depth_reference.VERSION, "run": summary["version"], "alignment": report}
    if move is not None:
        depth = depth_reference.model_depth(ref, verts, faces, move)
        result["score"] = depth_reference.score(ref, depth)
        np.savez_compressed(
            args.out.with_suffix(".npz"),
            depth=depth,
            verts=verts,
            faces=faces,
            s=move[0],
            R=move[1],
            t=move[2],
        )
    args.out.write_text(json.dumps(result, indent=1), "utf-8")
    print(json.dumps(result, indent=1))
    return 0 if move is not None else 2


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
