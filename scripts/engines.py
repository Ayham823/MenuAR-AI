"""Entry point of the heavy processing engines image (pycolmap, Blender, torch CPU).

Runs inside docker/engines.Dockerfile; see scripts/engines.py.md for build and run commands.
"""

import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
from hashlib import sha256
from importlib import metadata
from pathlib import Path

DATA = Path(os.environ.get("MENUAR_DATA_DIR", "/data"))
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}

RENDER_PROBE = """
import bpy, sys
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 1
scene.render.resolution_x = scene.render.resolution_y = 32
scene.render.filepath = sys.argv[-1]
bpy.ops.render.render(write_still=True)
"""


def _version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def check_torch() -> dict:
    import torch

    value = torch.arange(4.0).reshape(2, 2) @ torch.ones(2, 2)
    return {
        "version": torch.__version__,
        "cuda": torch.cuda.is_available(),
        "matmul_sum": float(value.sum()),
    }


def check_pycolmap() -> dict:
    import pycolmap

    return {"version": pycolmap.__version__, "cuda": bool(getattr(pycolmap, "has_cuda", False))}


def check_blender(render: bool) -> dict:
    from backend.blender_runtime import discover, qualify

    executable = discover()
    profile = qualify(executable)
    result = {
        "version": profile.version,
        "executable": str(executable),
        "sha256": profile.executable_sha256,
    }
    if render:
        with tempfile.TemporaryDirectory() as scratch:
            target = Path(scratch) / "probe.png"
            subprocess.run(
                [
                    str(executable),
                    "-b",
                    "--factory-startup",
                    "--python-expr",
                    RENDER_PROBE,
                    "--",
                    str(target),
                ],
                check=True,
                capture_output=True,
                timeout=300,
            )
            result["cycles_cpu_render_bytes"] = target.stat().st_size
    return result


def check_data() -> dict:
    state = {"path": str(DATA), "exists": DATA.is_dir()}
    if state["exists"]:
        state["writable"] = os.access(DATA, os.W_OK)
        state["registry"] = (DATA / "registry.json").is_file()
    return state


def check(args) -> int:
    report = {"python": platform.python_version(), "machine": platform.machine(), "engines": {}}
    probes = {"torch": check_torch, "pycolmap": check_pycolmap}
    if not args.skip_blender:
        probes["blender"] = lambda: check_blender(args.render)
    failed = False
    for name, probe in probes.items():
        try:
            report["engines"][name] = probe()
        except Exception as error:  # report every engine, then fail once
            failed = True
            report["engines"][name] = {"error": f"{type(error).__name__}: {error}"}
    report["data"] = check_data()
    report["ok"] = not failed
    print(json.dumps(report, indent=2))
    return 1 if failed else 0


def _images(folder: Path) -> list[Path]:
    return sorted(
        p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    )


def sfm(args) -> int:
    images, out = args.images.resolve(), args.out.resolve()
    files = _images(images) if images.is_dir() else []
    if not files:
        raise SystemExit(f"no images found in {images}")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {out}; choose a new folder")
    import pycolmap

    out.mkdir(parents=True, exist_ok=True)
    database = out / "database.db"
    extraction = pycolmap.FeatureExtractionOptions()
    extraction.max_image_size = args.max_image_size
    reader = pycolmap.ImageReaderOptions()
    reader.camera_model = args.camera_model
    if args.mask_dir:
        reader.mask_path = str(args.mask_dir.resolve())
    extraction_options, matching_options, mapping_options = {}, {}, {}
    if args.cpu_profile:
        threads = args.threads
        extraction.num_threads = threads
        extraction.use_gpu = False
        extraction.sift.max_num_features = 2048
        extraction_options["device"] = pycolmap.Device.cpu
        matching_options = {
            "device": pycolmap.Device.cpu,
            "matching_options": pycolmap.FeatureMatchingOptions(num_threads=threads, use_gpu=False),
        }
        mapping_options["options"] = pycolmap.IncrementalPipelineOptions(
            num_threads=threads, ba_use_gpu=False, random_seed=42, min_model_size=3
        )
    pycolmap.extract_features(
        database,
        images,
        camera_mode=getattr(pycolmap.CameraMode, args.camera_mode),
        reader_options=reader,
        extraction_options=extraction,
        **extraction_options,
    )
    pycolmap.match_exhaustive(database, **matching_options)
    maps = pycolmap.incremental_mapping(database, images, out / "sparse", **mapping_options)
    summary = {
        "format": "menuar.engines-sfm.v1",
        "engine": {
            "pycolmap": pycolmap.__version__,
            "image": os.environ.get("MENUAR_ENGINES_IMAGE"),
        },
        "options": {
            "camera_model": args.camera_model,
            "camera_mode": args.camera_mode,
            "max_image_size": args.max_image_size,
            "matcher": "exhaustive",
            "cpu_profile": args.cpu_profile,
            "sift_max_features": extraction.sift.max_num_features,
            "feature_masks": bool(args.mask_dir),
            "threads": args.threads if args.cpu_profile else None,
        },
        "inputs": [
            {"name": str(p.relative_to(images)), "sha256": sha256(p.read_bytes()).hexdigest()}
            for p in files
        ],
        "models": [],
    }
    from backend.capture_plan import ground_plane

    for key, reconstruction in maps.items():
        ply = out / f"model{key}.ply"
        reconstruction.export_PLY(ply)
        xyz = [point.xyz for point in reconstruction.points3D.values()]
        summary["models"].append(
            {
                "id": key,
                "registered": reconstruction.num_reg_images(),
                "points": reconstruction.num_points3D(),
                "mean_reprojection_px": reconstruction.compute_mean_reprojection_error(),
                "mean_track_length": reconstruction.compute_mean_track_length(),
                "ply": ply.name,
                "ply_sha256": sha256(ply.read_bytes()).hexdigest(),
                # Dominant point plane (table or plate): "up" for capture guidance.
                "ground": ground_plane(
                    xyz,
                    [
                        reconstruction.image(i).projection_center()
                        for i in reconstruction.reg_image_ids()
                    ],
                ),
                "cameras": [
                    {
                        "name": image.name,
                        "center": [round(float(v), 6) for v in image.projection_center()],
                        "direction": [round(float(v), 6) for v in image.viewing_direction()],
                        "points": image.num_points3D,
                    }
                    for image in sorted(
                        (reconstruction.image(i) for i in reconstruction.reg_image_ids()),
                        key=lambda image: image.name,
                    )
                ],
            }
        )
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("engine", "options", "models")}, indent=1))
    print(
        f"{len(files)} images, {len(summary['models'])} model(s); summary: {out / 'summary.json'}"
    )
    return 0 if summary["models"] else 2


def blender(args) -> int:
    from backend.blender_runtime import discover

    return subprocess.run([str(discover()), "-b", *args.args]).returncode


def versions(_args) -> int:
    print(json.dumps({name: _version(name) for name in ("torch", "pycolmap", "numpy")}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="engines", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    probe = commands.add_parser("check", help="verify torch, pycolmap, Blender and the /data mount")
    probe.add_argument("--render", action="store_true", help="also render a 32x32 Cycles CPU frame")
    probe.add_argument(
        "--skip-blender", action="store_true", help="for the no-blender build target"
    )
    probe.set_defaults(run=check)
    sparse = commands.add_parser("sfm", help="pycolmap sparse reconstruction of an image folder")
    sparse.add_argument("images", type=Path)
    sparse.add_argument("out", type=Path, help="new or empty output folder (never overwritten)")
    sparse.add_argument("--camera-model", default="SIMPLE_RADIAL")
    sparse.add_argument(
        "--camera-mode", default="AUTO", choices=["AUTO", "SINGLE", "PER_FOLDER", "PER_IMAGE"]
    )
    sparse.add_argument("--max-image-size", type=int, default=1200)
    sparse.add_argument("--cpu-profile", action="store_true", help="Use the CPU preset")
    sparse.add_argument(
        "--threads",
        type=int,
        default=2,
        choices=range(1, 65),
        metavar="1-64",
        help="CPU threads for --cpu-profile (default 2, the v1 recipe; 1 gives repeatable output)",
    )
    sparse.add_argument(
        "--mask-dir", type=Path, help="COLMAP feature masks named <image name>.png (black = drop)"
    )
    sparse.set_defaults(run=sfm)
    render = commands.add_parser("blender", help="run Blender in background mode with these args")
    render.add_argument("args", nargs=argparse.REMAINDER)
    render.set_defaults(run=blender)
    commands.add_parser("versions", help="print locked Python engine versions").set_defaults(
        run=versions
    )
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
