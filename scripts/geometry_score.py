"""Measure a 3D food model: accuracy, completeness, dimensions, volume and processing time.

    python -m scripts.geometry_score depth <reference> <masks> <new.json> --focal 616 \\
        (--run <photos> <run-folder> | --aligned <score.npz>) [--summary <summary.json>]
        [--lift-mm 0]
    python -m scripts.geometry_score mesh <model> <reference> <new.json> [--up y]
        [--model-unit 1] [--reference-unit 1] [--move <4x4.json>] [--summary <summary.json>]
    python -m scripts.geometry_score check <new.json> [--model <model>] [--unit 1] [--up y]

Models are ``.glb``, ``.obj`` or ``.npz`` (``verts`` and ``faces``). See ``geometry_score.py.md``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

import numpy as np

UP = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def read_obj(text: str):
    """Vertices and triangles; polygons are split into fans, other lines are ignored."""
    verts, faces = [], []
    for line in text.splitlines():
        part = line.split()
        if not part:
            continue
        if part[0] == "v":
            verts.append([float(x) for x in part[1:4]])
        elif part[0] == "f":
            at = [int(x.split("/")[0]) for x in part[1:]]
            at = [i - 1 if i > 0 else len(verts) + i for i in at]
            faces += [[at[0], at[k], at[k + 1]] for k in range(1, len(at) - 1)]
    return np.array(verts, float).reshape(-1, 3), np.array(faces, int).reshape(-1, 3)


def read_model(path: Path, unit: float = 1.0):
    """``(verts in metres, faces)``."""
    kind = path.suffix.lower()
    if kind == ".obj":
        verts, faces = read_obj(path.read_text("utf-8", errors="replace"))
    elif kind == ".npz":
        with np.load(path) as saved:
            verts, faces = saved["verts"], saved["faces"]
    elif kind == ".glb":
        from ai.textured_ar import read_glb

        mesh = read_glb(path.read_bytes())
        document = mesh["document"]
        placed = {"matrix", "translation", "rotation", "scale"}
        if (
            len(document["meshes"]) != 1
            or len(document["meshes"][0]["primitives"]) != 1
            or any(placed & set(node) for node in document.get("nodes", []))
        ):
            raise SystemExit(f"{path.name}: only GLB files written by this project are supported")
        verts, faces = mesh["positions"], mesh["faces"]
    else:
        raise SystemExit(f"{path.name}: use .glb, .obj or .npz")
    verts, faces = np.asarray(verts, float) * unit, np.asarray(faces, np.int64)
    if not len(faces) or faces.min() < 0 or faces.max() >= len(verts):
        raise SystemExit(f"{path.name}: no usable triangles")
    if not np.isfinite(verts).all():
        raise SystemExit(f"{path.name}: some positions are not numbers")
    return verts, faces


def digest(path: Path) -> dict:
    return {"name": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}


def display_only(path: Path) -> bool:
    """True when the model's own manifest says that its size is not real."""
    manifest = path.with_suffix(".json")
    if path.suffix.lower() != ".glb" or not manifest.is_file():
        return False
    scale = json.loads(manifest.read_text("utf-8")).get("scale")
    return isinstance(scale, dict) and scale.get("status") == "display_only"


def _depth(args) -> dict:
    from ai import depth_reference
    from ai.geometry_score import score_depth
    from scripts.depth_score import align_run, load_reference

    ref = load_reference(args.reference, args.masks, args.focal, args.unit)
    inputs = [args.reference / "rgb.png", args.reference / "depth_raw.png"]
    inputs += [args.masks / "sheet.png", args.masks / "food.png"]
    if args.aligned:
        inputs.append(args.aligned)
        with np.load(args.aligned) as z:
            verts, faces, move = z["verts"], z["faces"], (float(z["s"]), z["R"], z["t"])
        result = {"alignment": f"saved in {args.aligned.name}"}
    else:
        photos, run = args.run
        inputs.append(run / "summary.json")
        aligned = args.out.with_suffix(".npz")
        if aligned.exists():
            raise SystemExit(f"{aligned} exists; choose a new file")
        # A repeated run rewrites its summary and times, so work on a copy.
        with TemporaryDirectory() as folder:
            copy = Path(folder) / "run"
            shutil.copytree(run, copy)
            _, verts, faces, move, report = align_run(ref, photos, copy)
        result = {"alignment": report}
        if move is None:
            return result | {"reason": "too few shared points on the sheet"}
        np.savez_compressed(aligned, verts=verts, faces=faces, s=move[0], R=move[1], t=move[2])
    if args.lift_mm:
        s, R, t = move
        move = (s, R, t + depth_reference.sheet_plane(ref)[0] * args.lift_mm / 1000)
        result["known_error_put_in"] = {"lift_mm": args.lift_mm}
    result["overhead_focal_px"] = args.focal
    result["sheet_noise_mm"] = round(depth_reference.sheet_plane(ref)[2] * 1000, 2)
    result |= score_depth(ref, verts, faces, move)
    return result | {"inputs": [digest(p) for p in inputs]}


def _mesh(args) -> dict:
    from ai.geometry_score import score_mesh

    verts, faces = read_model(args.model, args.model_unit)
    inputs = [args.model, args.reference]
    if args.move:
        move = np.array(json.loads(args.move.read_text("utf-8")), float)
        if move.shape != (4, 4) or not np.allclose(move[3], (0, 0, 0, 1)):
            raise SystemExit("--move needs a 4x4 matrix with 0 0 0 1 in its last row")
        if np.linalg.det(move[:3, :3]) <= 0:
            raise SystemExit("--move must not mirror or flatten the model")
        verts = verts @ move[:3, :3].T + move[:3, 3]
        inputs.append(args.move)
    reference = read_model(args.reference, args.reference_unit)
    result = score_mesh((verts, faces), reference, UP[args.up])
    if display_only(args.model) or display_only(args.reference):
        result["warning"] = "a model has display size only, so lengths and volume are not real"
    return result | {"inputs": [digest(p) for p in inputs]}


def _check(args) -> dict:
    from ai.geometry_score import dome, known_errors

    model = read_model(args.model, args.unit) if args.model else dome()
    result = known_errors(*model, UP[args.up])
    return result | {"model": digest(args.model) if args.model else "authored dome"}


def main(argv: list[str] | None = None) -> int:
    from ai.geometry_score import processing_time

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    kinds = parser.add_subparsers(dest="kind", required=True)
    depth = kinds.add_parser("depth", help="compare with an overhead depth image")
    depth.add_argument("reference", type=Path, help="folder with rgb.png and depth_raw.png")
    depth.add_argument("masks", type=Path, help="folder with sheet.png and food.png")
    depth.add_argument("out", type=Path, help="new JSON file")
    source = depth.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", type=Path, nargs=2, metavar=("PHOTOS", "RUN"))
    source.add_argument("--aligned", type=Path, help=".npz saved by scripts.depth_score")
    depth.add_argument("--focal", type=float, required=True, help="overhead focal length in px")
    depth.add_argument("--unit", type=float, default=1e-4, help="metres per depth step")
    depth.add_argument(
        "--lift-mm", type=float, default=0, help="put in a known height error to test the score"
    )
    mesh = kinds.add_parser("mesh", help="compare with a known mesh in the same position")
    mesh.add_argument("model", type=Path)
    mesh.add_argument("reference", type=Path)
    mesh.add_argument("out", type=Path, help="new JSON file")
    mesh.add_argument("--model-unit", type=float, default=1.0, help="metres per model unit")
    mesh.add_argument("--reference-unit", type=float, default=1.0)
    mesh.add_argument("--move", type=Path, help="JSON 4x4 matrix, model to reference, in metres")
    mesh.add_argument("--up", choices=UP, default="y")
    for part in (depth, mesh):
        part.add_argument("--summary", type=Path, help="summary.json that holds the run's times")
    check = kinds.add_parser("check", help="put known errors into a known model")
    check.add_argument("out", type=Path, help="new JSON file")
    check.add_argument("--model", type=Path, help="default: an authored closed dome")
    check.add_argument("--unit", type=float, default=1.0, help="metres per model unit")
    check.add_argument("--up", choices=UP, default="y")
    args = parser.parse_args(argv)
    if args.out.exists():
        raise SystemExit(f"{args.out} exists; choose a new file")
    times = None
    if args.kind != "check":
        # Read first, so that a wrong path fails before the long part.
        source = args.summary or (args.run[1] / "summary.json" if vars(args).get("run") else None)
        times = (
            processing_time(json.loads(source.read_text("utf-8")))
            if source
            else {"total_s": None, "reason": "no summary.json was given"}
        )
    clock = monotonic()
    result = {"depth": _depth, "mesh": _mesh, "check": _check}[args.kind](args)
    if times:
        result["processing_time"] = times
    result["scoring_s"] = round(monotonic() - clock, 2)
    args.out.write_text(json.dumps(result, indent=1), "utf-8")
    print(json.dumps(result, indent=1))
    if args.kind == "check":
        return 0 if result["ok"] else 1
    return 0 if "reason" not in result else 2


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    raise SystemExit(main())
