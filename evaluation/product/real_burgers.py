"""Outline engines on real burgers with the same cameras: how many photos does the shape need?

    python -m evaluation.product.real_burgers <clip> <photos> [<photos> ...]
    python -m evaluation.product.real_burgers table
    python -m evaluation.product.real_burgers score <set> <engine>

``score`` takes a complete run of ``evaluation.product.benchmark``, where the engine linked its own
photos, places its cameras on the same linking and scores up to 30 frames the engine never got.

For the first command, the cameras come from the level L26 linking of 120 video frames, so a difference between two rows
comes from the engine or the number of photos and not from the linking. The engine cuts the food
out by itself (box-cut-v3). Every fourth frame is unseen: it shapes and colours nothing. It is
scored against the outline that ships with uCO3D, which neither engine nor check ever used. These
frames did help to place the cameras. Nothing here measures the real shape.
"""

from __future__ import annotations

import json
import sys
import tempfile
import zipfile
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CLIPS = ROOT / ".local/menuar-data/engine-runs/uco3d-burgers/2026-12-25-final"
RESULTS = ROOT / ".local/menuar-data/engine-runs/product-benchmark/given-cameras-r2"


def cameras(clip: str):
    """Linked model of all frames, without the points that unseen frames alone would add."""
    import pycolmap

    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(CLIPS / clip / "sparse.zip") as archive:
            for name in ("cameras.bin", "images.bin", "points3D.bin", "frames.bin", "rigs.bin"):
                Path(folder, name).write_bytes(archive.read(name))
        return pycolmap.Reconstruction(folder)


ENGINES = ("outline-hull-v1", "outline-hull-v2")


def prepare(clip: str, count: int) -> tuple:
    """Views, outlines and linked points of ``count`` frames, and the unseen frames behind them."""
    import cv2

    from ai import outline_hull_v2

    photos, model = CLIPS / clip / "photos", cameras(clip)
    names = sorted(i.name for i in model.images.values() if i.has_pose)
    unseen = names[3::4]
    rest = [n for n in names if n not in unseen]
    used = {rest[int(i)] for i in np.arange(count) * len(rest) / count}
    for image in [i for i in model.images.values() if i.name not in used | set(unseen)]:
        model.deregister_frame(image.frame_id)
    given = {
        n: cv2.imread(str(CLIPS / clip / "masks" / f"{n}.png"), cv2.IMREAD_GRAYSCALE) >= 128
        for n in unseen
    }
    # the engine's own cut, made without the unseen frames
    small = cameras(clip)
    for image in [i for i in small.images.values() if i.name not in used]:
        small.deregister_frame(image.frame_id)
    store = RESULTS / "masks" / f"{clip}-{count}.npz"  # cutting is slow and gives the same result
    if store.exists():
        with np.load(store) as saved:
            masks = {n: saved[n] for n in saved.files}
    else:
        masks = outline_hull_v2.outlines_of(photos, small)
        store.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(store, **masks)
    views, outlines, cloud = outline_hull_v2.load(photos, small, masks)
    seen = [v.name for v in views]
    more, truth, _ = outline_hull_v2.load(photos, model, given)
    extra = [(v, o) for v, o in zip(more, truth, strict=True) if v.name in given]
    views += [v for v, _ in extra]
    outlines += [o for _, o in extra]
    return views, outlines, cloud, seen, unseen


def run(clip: str, engine: str, count: int, given: tuple) -> dict:
    from ai import outline_hull, outline_hull_v2
    from scripts.surface import package

    views, outlines, cloud, seen, unseen = given
    row = {
        "clip": clip,
        "engine": engine,
        "photos": len(seen),
        "food_points": len(cloud["food"]),
        "table_points": len(cloud["other"]),
    }
    module = outline_hull if engine == "outline-hull-v1" else outline_hull_v2
    start = monotonic()
    try:
        summary, mesh = module.build(views, outlines, cloud, held_out=unseen)
    except (outline_hull_v2.Failed, ValueError, IndexError, np.exceptions.AxisError) as error:
        return row | {"status": "failed", "reason": str(error)[:120]}
    if not mesh:
        return row | {"status": "failed", "reason": summary["reason"]}
    photos = CLIPS / clip / "photos"
    summary["registered"] = len(seen)
    summary["inputs"] = [
        {"name": n, "sha256": sha256((photos / n).read_bytes()).hexdigest()} for n in seen
    ]
    keep = ("photos_used", "photos_dropped", "outlines_agreement", "held_out", "point_depth")
    row |= {"status": "succeeded", "build_seconds": round(monotonic() - start, 1)}
    row |= {k: summary[k] for k in keep if k in summary}
    folder = RESULTS / "models" / f"{clip}-{engine}-{count}"
    folder.mkdir(parents=True, exist_ok=True)
    package(
        mesh,
        summary,
        folder,
        ident=f"{clip}-{count}".lower(),
        title=f"{engine}, {count} frames",
        data_class="preview",
        source=f"uCO3D hamburger/{clip}, CC BY 4.0",
        note="Outer hull: hollows are filled. Display scale only.",
        level=None,
    )
    return row


def onto(source: np.ndarray, target: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Scale, turn and shift that bring one set of points onto another (Umeyama 1991)."""
    a, b = source.mean(axis=0), target.mean(axis=0)
    u, d, vt = np.linalg.svd((target - b).T @ (source - a) / len(source))
    sign = np.diag([1, 1, np.sign(np.linalg.det(u @ vt))])
    turn = u @ sign @ vt
    scale = float((d * np.diag(sign)).sum() / ((source - a) ** 2).sum(axis=1).mean())
    return scale, turn, b - scale * turn @ a


def score(name: str, engine: str) -> dict:
    """Outline of a finished run in frames it never got, and how far its cameras are off."""
    import cv2

    from ai import geometry_check, outline_hull_v2
    from ai.textured_ar import read_glb

    folder = RESULTS.parent / name
    record = json.loads((folder / "set.json").read_bytes())
    clip = record["source"].split("/")[1].split(",")[0]
    output = folder / engine / "output"
    summary = json.loads((output / "summary.json").read_bytes())
    own, matrix = geometry_check.load_trace(output / "trace.npz")
    model = cameras(clip)
    linked = {i.name: i for i in model.images.values() if i.has_pose}
    pairs = [(c, linked.get(record["originals"][int(Path(c.name).stem)])) for c in own]
    pairs = [(c, i) for c, i in pairs if i is not None]
    if len(pairs) < 4:
        return {"reason": "too few common frames"}
    scale, turn, shift = onto(
        np.array([c.centre for c, _ in pairs]), np.array([i.projection_center() for _, i in pairs])
    )
    off = []
    for camera, image in pairs:
        both = camera.R @ turn.T @ np.asarray(image.cam_from_world().matrix())[:, :3].T
        off.append(np.degrees(np.arccos(np.clip((np.trace(both) - 1) / 2, -1, 1))))
    mesh = read_glb((output / summary["package"]["files"]["glb"]["name"]).read_bytes())
    verts = mesh["positions"].astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
    verts = scale * verts @ turn.T + shift
    unseen = sorted(set(linked) - set(record["originals"]))
    unseen = [unseen[int(i)] for i in np.linspace(0, len(unseen) - 1, min(30, len(unseen)))]
    for image in [i for n, i in linked.items() if n not in unseen]:
        model.deregister_frame(image.frame_id)
    given = {
        n: cv2.imread(str(CLIPS / clip / "masks" / f"{n}.png"), cv2.IMREAD_GRAYSCALE) >= 128
        for n in unseen
    }
    views, truth, _ = outline_hull_v2.load(CLIPS / clip / "photos", model, given)
    found = []
    for view, outline in zip(views, truth, strict=True):
        shape = geometry_check.silhouette(view, verts, mesh["faces"])
        found.append((shape & outline).sum() / max(1, (shape | outline).sum()))
    return {
        "set": name,
        "engine": engine,
        "unseen_frames": len(found),
        "outline_iou_median": round(float(np.median(found)), 4),
        "outline_iou_lowest": round(float(min(found)), 4),
        "camera_turn_error_deg_median": round(float(np.median(off)), 2),
        "camera_turn_error_deg_max": round(float(max(off)), 2),
    }


def table() -> None:
    rows = [json.loads(p.read_text("utf-8")) for p in sorted(RESULTS.glob("*.json"))]
    print("| Clip | Photos | Engine | Result | Unseen outline IoU, median (lowest) | "
          "Colour dB | Points to surface | Build s |\n|" + " --- |" * 8)  # fmt: skip
    for r in sorted(rows, key=lambda r: (r["clip"], r["photos"], r["engine"])):
        h, p = r.get("held_out") or {}, r.get("point_depth") or {}
        print(
            f"| {r['clip']} | {r['photos']} | {r['engine']} | {r.get('reason') or r['status']} | "
            f"{h.get('outline_iou_median')} ({h.get('outline_iou_lowest')}) | "
            f"{h.get('psnr_median_db')} | {p.get('median_share_of_width')} | "
            f"{r.get('build_seconds')} |"
        )


def main(argv: list[str]) -> None:
    if argv == ["table"]:
        return table()
    if argv[0] == "score":
        return print(json.dumps(score(argv[1], argv[2])))
    clip, counts = argv[0], [int(c) for c in argv[1:]]
    RESULTS.mkdir(parents=True, exist_ok=True)
    for count in counts:
        targets = {e: RESULTS / f"{clip}-{e}-{count}.json" for e in ENGINES}
        missing = {e: t for e, t in targets.items() if not t.exists()}
        given = prepare(clip, count) if missing else None
        for engine, target in missing.items():
            row = run(clip, engine, count, given)
            target.write_text(json.dumps(row, indent=1), "utf-8")
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
