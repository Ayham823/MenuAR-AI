"""Build a textured, AR-ready surface from food photos (``colmap-surface-v2``; ``--version v1``
replays ``colmap-surface-v1`` exactly).

    python -m scripts.surface build <photos> <new-folder> [--marker-mm 50] [--models <folder>]
    python -m scripts.surface marker <file.png> [--mm 50]

``build`` runs ``ai.surface`` (CPU, one thread, deterministic) and writes into a new folder:
``summary.json`` (inputs with SHA-256, options, every metric, timings), ``depth/`` previews,
``texture.jpg`` and an AR package ``<id>.glb`` / ``<id>.usdz`` / ``<id>.json`` in the
``menuar.ar-model.v1`` format that ``scripts.phone_ar`` and ``launch_workspace --models`` load.
``--models`` also copies the package into a shared models folder (never overwriting).

Size is real only when a printed ArUco marker (``marker``) of known side length is visible in
at least two photos; otherwise the package says ``display_only``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "menuar.ar-model.v1"
JPEG_QUALITY = 90


def _sha(data: bytes) -> str:
    return sha256(data).hexdigest()


def package(
    mesh: dict,
    summary: dict,
    out: Path,
    *,
    ident: str,
    title: str,
    data_class: str,
    source: str,
    note: str,
    level: str | None,
) -> dict:
    """Write GLB, USDZ and manifest; check that both files carry the same surface."""
    import cv2
    import numpy as np

    from ai.textured_ar import glb, place, read_glb, read_usdz, usdz

    scale = summary.get("scale")
    positions, scale_info = place(mesh["positions"], scale and scale["metres_per_unit"])
    if scale:
        scale_info["meaning"] = scale.get("meaning") or (
            f"Real size from a {scale['marker_mm']} mm printed marker seen in "
            f"{max(m['views'] for m in scale['markers'])} photos "
            f"(side spread {scale['relative_spread'] * 100:.1f}%)."
        )
    ok, encoded = cv2.imencode(
        ".jpg",
        cv2.cvtColor(mesh["texture"], cv2.COLOR_RGB2BGR),
        [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY],
    )
    if not ok:
        raise RuntimeError("texture could not be encoded")
    texture = encoded.tobytes()
    orm = None
    if mesh.get("orm") is not None:
        ok, encoded = cv2.imencode(
            ".jpg",
            cv2.cvtColor(mesh["orm"], cv2.COLOR_RGB2BGR),
            [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY],
        )
        if not ok:
            raise RuntimeError("material map could not be encoded")
        orm = encoded.tobytes()
    glb_bytes = glb(positions, mesh["faces"], mesh["uvs"], texture, orm_jpeg=orm)
    usdz_bytes = usdz(positions, mesh["faces"], mesh["uvs"], texture, orm_jpeg=orm)
    a, b = read_glb(glb_bytes), read_usdz(usdz_bytes)
    parity = {
        "same_triangles": bool(np.array_equal(a["faces"], b["faces"])),
        "max_position_diff_m": float(np.abs(a["positions"] - b["positions"]).max()),
        "max_uv_diff": float(np.abs(a["uvs"] - b["uvs"]).max()),
        "same_texture_bytes": a["texture"] == b["texture"] == texture,
        "same_material_map": a["orm"] == b["orm"] == orm,
    }
    parity["ok"] = (
        parity["same_triangles"]
        and parity["same_texture_bytes"]
        and parity["same_material_map"]
        and parity["max_position_diff_m"] < 1e-5
        and parity["max_uv_diff"] < 1e-5
    )
    targets = {suffix: out / f"{ident}.{suffix}" for suffix in ("glb", "usdz", "json")}
    if any(path.exists() for path in targets.values()):
        raise SystemExit(f"package {ident} already exists; packages are immutable")
    targets["glb"].write_bytes(glb_bytes)
    targets["usdz"].write_bytes(usdz_bytes)
    (out / "texture.jpg").write_bytes(texture)
    if orm:
        (out / "orm.jpg").write_bytes(orm)
    manifest = {
        "schema": SCHEMA,
        "id": ident,
        "title": title,
        "class": data_class,
        "representation": "textured_mesh",
        "level": level,
        "source": source,
        "note": note,
        "scale": scale_info,
        "input": {
            "name": "summary.json",
            "sha256": _sha(json.dumps(summary["inputs"], sort_keys=True).encode()),
            "photos": len(summary["inputs"]),
            "registered": summary["registered"],
        },
        "mesh": {
            "triangles": int(len(mesh["faces"])),
            "vertices": int(len(positions)),
            "texture_px": int(mesh["texture"].shape[0]),
            "texture_coverage": summary["texture"]["coverage"],
            "material_maps": ["occlusion", "roughness"] if orm else [],
            "parity": parity,
        },
        "files": {
            suffix: {"name": targets[suffix].name, "sha256": _sha(data), "bytes": len(data)}
            for suffix, data in (("glb", glb_bytes), ("usdz", usdz_bytes))
        },
    }
    targets["json"].write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return manifest


def build(args) -> int:
    from ai import surface

    photos, out = args.photos.resolve(), args.out.resolve()
    if not surface.image_files(photos):
        raise SystemExit(f"no photos in {photos}")
    if out.exists() and any(out.iterdir()) and not args.resume:
        raise SystemExit(f"refusing to write into non-empty {out}; choose a new folder")
    options = surface.Options.preset(args.version, camera_mode=args.camera_mode)
    summary, mesh = surface.run(photos, out, options, marker_mm=args.marker_mm, resume=args.resume)
    if mesh is not None:
        manifest = package(
            mesh,
            summary,
            out,
            ident=args.id,
            title=args.title or f"Textured surface ({options.version})",
            data_class=args.data_class,
            source=args.source,
            note=args.note,
            level=args.level,
        )
        summary["package"] = {k: manifest[k] for k in ("id", "scale", "mesh", "files")}
        if args.models:
            args.models.mkdir(parents=True, exist_ok=True)
            for suffix in ("glb", "usdz", "json"):
                target = args.models / f"{args.id}.{suffix}"
                if target.exists():
                    raise SystemExit(f"{target} exists; packages are immutable")
                shutil.copyfile(out / f"{args.id}.{suffix}", target)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    short = {
        k: summary.get(k)
        for k in ("status", "reason", "registered", "faces", "texture", "scale", "timings")
    }
    print(json.dumps(short, indent=1))
    return 0 if mesh is not None else 2


def marker(args) -> int:
    """Print-ready ArUco marker (DICT_4X4_50, id 0) at 300 dpi with a white quiet zone."""
    import cv2
    import numpy as np

    dpi = 300
    side = round(args.mm / 25.4 * dpi)
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    image = cv2.aruco.generateImageMarker(dictionary, args.id, side)
    quiet = side // 4
    page = np.full((side + 2 * quiet + 60, side + 2 * quiet), 255, np.uint8)
    page[quiet : quiet + side, quiet : quiet + side] = image
    cv2.putText(
        page,
        f"MenuAR marker id {args.id}: print at 100% so the black square is {args.mm:g} mm",
        (quiet, side + quiet + 45),
        cv2.FONT_HERSHEY_SIMPLEX,
        side / 900,
        0,
        2,
    )
    ok, png = cv2.imencode(".png", page)
    args.file.write_bytes(png.tobytes())
    print(f"{args.file}: {args.mm:g} mm marker at {dpi} dpi ({side} px); measure it after printing")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="photos -> textured GLB/USDZ package")
    b.add_argument("photos", type=Path)
    b.add_argument("out", type=Path)
    b.add_argument(
        "--version",
        default="v2",
        choices=["v1", "v2"],
        help="v2 (default): closed holes, textured walls, occlusion/roughness; v1: as recorded",
    )
    b.add_argument("--camera-mode", default="SINGLE", choices=["SINGLE", "PER_FOLDER"])
    b.add_argument("--marker-mm", type=float, help="printed ArUco side length for real size")
    b.add_argument("--id", default="surface-result")
    b.add_argument("--title", help="default: Textured surface (<version>)")
    b.add_argument("--class", dest="data_class", default="preview")
    b.add_argument("--source", default="Local photos")
    b.add_argument("--note", default="CPU surface reconstruction; check scale status before use.")
    b.add_argument("--level")
    b.add_argument("--models", type=Path, help="also copy the package into this models folder")
    b.add_argument("--resume", action="store_true", help="reuse poses/depths saved in <out>/work")
    b.set_defaults(func=build)
    m = sub.add_parser("marker", help="write a printable ArUco marker for real-size capture")
    m.add_argument("file", type=Path)
    m.add_argument("--mm", type=float, default=50)
    m.add_argument("--id", type=int, default=0)
    m.set_defaults(func=marker)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    raise SystemExit(main())
