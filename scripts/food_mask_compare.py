"""Paired v1 / v2 food-mask comparison on one fixed photo set (CPU, no training).

    uv run --locked --no-sync python -m scripts.food_mask_compare <jpeg-folder> <new-output-folder> \
        [--reference evaluation/real_food/food-mask-v2/reference-polygons.json]

Configurations, all with the v1 engine preset (SIMPLE_RADIAL, SINGLE camera, CPU profile) pinned
to one thread, because the two-thread mapper is not repeatable (10-14 registered views observed):
  v1          full images (baseline)
  food_pre    COLMAP feature masks = food only, applied before matching
  plate_pre   COLMAP feature masks = food + plate, applied before matching
  food_post   v1 reconstruction, then keep points whose observations fall mostly on food
  plate_post  v1 reconstruction, then keep points whose observations fall mostly on food or plate
"""

import argparse
import base64
import json
import os
import platform
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

from ai.food_mask import METHODS, label_points, lookup

CONFIGS = ("v1", "food_pre", "plate_pre", "food_post", "plate_post")
CELL = 32  # px grid on the 1600 px prepared input for coverage


def engine(images: Path, out: Path, masks: Path | None) -> tuple[dict, float]:
    command = [sys.executable, "-m", "scripts.engines", "sfm", str(images), str(out)]
    command += ["--camera-mode", "SINGLE", "--cpu-profile", "--threads", "1"]
    if masks:
        command += ["--mask-dir", str(masks)]
    env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    started = monotonic()
    with (out.parent / f"{out.name}.log").open("wb") as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, env=env).returncode
    seconds = monotonic() - started
    if code not in (0, 2):
        raise SystemExit(f"engine failed; see {out}.log")
    return json.loads((out / "summary.json").read_text("utf-8")), seconds


def best(summary: dict) -> dict | None:
    if not summary["models"]:
        return None
    return max(summary["models"], key=lambda m: (m["registered"], m["points"]))


def load_masks(directory: Path, names: list[str]) -> dict[str, np.ndarray]:
    from PIL import Image

    return {n: np.asarray(Image.open(directory / f"{n}.png")) > 127 for n in names}


def observations(rec, keep: set[int]) -> dict[str, list]:
    seen = {}
    for image in rec.images.values():
        if not image.has_pose:
            continue
        seen[image.name] = [
            p.xy for p in image.points2D if p.has_point3D() and p.point3D_id in keep
        ]
    return seen


def coverage(points: list, food: np.ndarray) -> float:
    """Share of food grid cells (>=50 % food) that hold at least one tracked detection."""
    h, w = food.shape
    rows, cols = h // CELL, w // CELL
    share = food[: rows * CELL, : cols * CELL].reshape(rows, CELL, cols, CELL).mean(axis=(1, 3))
    cells = share >= 0.5
    hit = np.zeros_like(cells)
    for x, y in points:
        r, c = int(y) // CELL, int(x) // CELL
        if 0 <= r < rows and 0 <= c < cols:
            hit[r, c] = True
    return round(float((hit & cells).sum()) / max(int(cells.sum()), 1), 4)


def rasterize(polygons: list, size: tuple[int, int]) -> np.ndarray:
    from PIL import Image, ImageDraw

    canvas = Image.new("L", size, 0)
    for polygon in polygons:
        ImageDraw.Draw(canvas).polygon([tuple(p) for p in polygon], fill=255)
    return np.asarray(canvas) > 127


def evaluate(rec, keep: set[int], food, plate, reference) -> dict:
    labels = label_points(rec, food, plate)
    kept = [labels[p] for p in keep]
    counts = {k: kept.count(k) for k in ("food", "plate", "background")}
    total = max(len(kept), 1)
    seen = observations(rec, keep)
    result = {
        "registered": sum(1 for i in rec.images.values() if i.has_pose),
        "registered_names": sorted(i.name for i in rec.images.values() if i.has_pose),
        "points": len(keep),
        "auto_labels": counts,
        "auto_food_share": round(counts["food"] / total, 4),
        "auto_background_share": round(counts["background"] / total, 4),
        "auto_non_food_share": round((counts["plate"] + counts["background"]) / total, 4),
        "food_coverage_auto_all_views": round(
            float(np.mean([coverage(seen.get(n, []), food[n]) for n in food])), 4
        ),
    }
    if reference:
        views = {}
        for name, ref in reference.items():
            points = seen.get(name, [])
            inside = sum(lookup(ref["food"], xy) for xy in points)
            on_plate = sum(
                lookup(ref["plate"], xy) and not lookup(ref["food"], xy) for xy in points
            )
            views[name] = {
                "registered": name in seen,
                "detections": len(points),
                "on_food": inside,
                "on_plate_only": on_plate,
                "off_plate": len(points) - inside - on_plate,
                "food_coverage": coverage(points, ref["food"]),
            }
        n = sum(v["detections"] for v in views.values())
        result["reference"] = {
            "views": views,
            "non_food_detection_share": round(
                sum(v["detections"] - v["on_food"] for v in views.values()) / max(n, 1), 4
            ),
            "off_plate_detection_share": round(
                sum(v["off_plate"] for v in views.values()) / max(n, 1), 4
            ),
            "mean_food_coverage": round(
                float(np.mean([v["food_coverage"] for v in views.values()])), 4
            ),
        }
    return result


def mask_quality(food, plate, reference) -> dict:
    def iou(a, b):
        return round(float((a & b).sum()) / max(int((a | b).sum()), 1), 4)

    def recall(a, b):  # share of reference kept
        return round(float((a & b).sum()) / max(int(b.sum()), 1), 4)

    return {
        name: {
            "food_iou": iou(food[name], ref["food"]),
            "food_recall": recall(food[name], ref["food"]),
            "food_precision": recall(ref["food"], food[name]),
            "plate_iou": iou(plate[name], ref["plate"]),
            "plate_recall": recall(plate[name], ref["plate"]),
        }
        for name, ref in reference.items()
    }


COLOURS = {"food": (255, 60, 30), "plate": (40, 120, 255), "background": (255, 230, 0)}


def draw_detections(out: Path, config: str, rec, food, plate) -> None:
    """Every kept detection on every registered view, coloured by its 3D point label."""
    from PIL import Image, ImageDraw

    labels = label_points(rec, food, plate)
    target = out / "figures" / config
    target.mkdir(parents=True)
    for image in rec.images.values():
        if not image.has_pose:
            continue
        with Image.open(out / "input" / image.name) as source:
            canvas = source.convert("RGB")
        draw = ImageDraw.Draw(canvas)
        for point in image.points2D:
            if point.has_point3D() and point.point3D_id in labels:
                x, y = point.xy
                colour = COLOURS[labels[point.point3D_id]]
                draw.ellipse((x - 4, y - 4, x + 4, y + 4), fill=colour)
        canvas.thumbnail((800, 800))
        canvas.save(target / image.name, quality=85)


def contact_sheet(out: Path, view: str) -> Path:
    """Original, both masks and each configuration's detections for one view, in one image."""
    from PIL import Image, ImageDraw

    def tile(path, caption):
        if path is None or not path.exists():
            image = Image.new("RGB", (800, 450), (30, 30, 30))
            caption += " (view not registered)"
        else:
            image = Image.open(path).convert("RGB")
            image.thumbnail((800, 800))
        ImageDraw.Draw(image).rectangle((0, 0, 800, 34), fill=(0, 0, 0))
        ImageDraw.Draw(image).text((10, 10), caption, fill=(255, 255, 255))
        return image

    def overlay(kind):
        base = Image.open(out / "input" / view).convert("RGB")
        mask = Image.open(out / "masks" / kind / f"{view}.png").convert("L")
        dark = Image.eval(base, lambda v: v // 4)
        result = Image.composite(base, dark, mask)
        result.thumbnail((800, 800))
        return result

    tiles = [tile(out / "input" / view, f"{view} prepared input")]
    for kind in ("food", "plate"):
        image = overlay(kind)
        ImageDraw.Draw(image).rectangle((0, 0, 800, 34), fill=(0, 0, 0))
        ImageDraw.Draw(image).text((10, 10), f"auto mask: {kind}", fill=(255, 255, 255))
        tiles.append(image)
    for config in CONFIGS:
        tiles.append(tile(out / "figures" / config / view, f"{config} detections"))
    tiles.append(Image.new("RGB", tiles[0].size, (255, 255, 255)))
    legend = ImageDraw.Draw(tiles[-1])
    for row, (name, colour) in enumerate(COLOURS.items()):
        legend.rectangle((20, 40 + row * 40, 50, 70 + row * 40), fill=colour)
        legend.text((60, 50 + row * 40), f"point labelled {name}", fill=(0, 0, 0))
    width, height = tiles[0].size
    sheet = Image.new("RGB", (width * 3, height * 3), (255, 255, 255))
    for index, image in enumerate(tiles[:9]):
        sheet.paste(image, ((index % 3) * width, (index // 3) * height))
    path = out / f"contact-{Path(view).stem}.jpg"
    sheet.save(path, quality=85)
    return path


def run_repeat(out, runs, repeat, food, plate, reference, report) -> dict:
    """One engine pass per pre-mask config plus the post filters of that v1 pass."""
    import pycolmap

    from scripts.phone_ar import package

    summaries, results = {}, {}
    for config, masks in (("v1", None), ("food_pre", "food"), ("plate_pre", "plate")):
        mask_dir = out / "masks" / masks if masks else None
        target = runs / config / f"r{repeat}"
        target.parent.mkdir(exist_ok=True)
        summaries[config] = engine(out / "input", target, mask_dir)
    for config in CONFIGS:
        source = "v1" if config.endswith("_post") else config
        summary, seconds = summaries[source]
        chosen = best(summary)
        entry = {"repeat": repeat, "engine": summary["engine"], "options": summary["options"]}
        entry["engine_seconds"] = round(seconds, 2)
        entry["models"] = [
            {k: m[k] for k in ("registered", "points", "mean_reprojection_px")}
            for m in summary["models"]
        ]
        if chosen is None:
            results[config] = entry | {"status": "failed", "reason": "no_model"}
            continue
        source_dir = runs / source / f"r{repeat}"
        rec = pycolmap.Reconstruction(str(source_dir / "sparse" / str(chosen["id"])))
        if config.endswith("_post"):
            filter_started = monotonic()
            allowed = {"food"} if config == "food_post" else {"food", "plate"}
            labels = label_points(rec, food, plate)
            for pid, label in labels.items():
                if label not in allowed:
                    rec.delete_point3D(pid)
            target = runs / config / f"r{repeat}"
            target.mkdir(parents=True)
            ply = target / "model.ply"
            rec.export_PLY(str(ply))
            entry["filter_seconds"] = round(monotonic() - filter_started, 2)
        else:
            ply = source_dir / chosen["ply"]
        mask_seconds = report["mask"]["seconds_all_images"] if config != "v1" else 0
        entry["total_seconds"] = round(seconds + entry.get("filter_seconds", 0) + mask_seconds, 2)
        entry["mean_reprojection_px"] = round(chosen["mean_reprojection_px"], 5)
        entry.update(evaluate(rec, set(rec.points3D), food, plate, reference))
        entry["ply"] = str(ply.relative_to(out))
        entry["ply_sha256"] = sha256(ply.read_bytes()).hexdigest()
        if entry["points"] < 4:
            results[config] = entry | {"status": "failed", "reason": "insufficient_points"}
            continue
        entry["status"] = "succeeded"
        if repeat == 0:
            draw_detections(out, config, rec, food, plate)
            package(
                ply,
                out / "models" / config,
                ident=f"food-mask-{config.replace('_', '-')}",
                title=f"{report['subject']['title']} {config}",
                data_class="preview",
                representation="sparse_points",
                source=report["subject"]["source"],
                note="Sparse CPU preview. Unknown physical scale and no measured geometry accuracy.",
                level="colmap-sparse-v1" if config == "v1" else "colmap-sparse-v2-foodmask",
            )
        results[config] = entry
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("photos", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--repeats", type=int, default=1, help="engine repeats per config")
    parser.add_argument(
        "--masks-only", action="store_true", help="stop after masks and their reference scores"
    )
    parser.add_argument("--method", choices=METHODS, default="hsv-edge-hull-v1", help="mask method")
    parser.add_argument("--title", default="Bread", help="short subject name for packages")
    parser.add_argument(
        "--source", default="Nutrition5k dish_1550710715 camera A (CC BY 4.0)", help="data source"
    )
    args = parser.parse_args(argv)
    from PIL import Image

    from ai import food_mask
    from backend.level_generation import prepare

    out = args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {out}")
    out.mkdir(parents=True, exist_ok=True)
    photos = sorted(p for p in args.photos.iterdir() if p.suffix.lower() in {".jpg", ".jpeg"})
    raw = [base64.b64encode(p.read_bytes()).decode() for p in photos]
    report = {
        "format": "menuar.food-mask-compare.v1",
        "host": {"python": platform.python_version(), "machine": platform.machine()},
        "sources": [{"file": p.name, "sha256": sha256(p.read_bytes()).hexdigest()} for p in photos],
        "photos": prepare(raw, out),
        "subject": {"title": args.title, "source": args.source},
        "mask": {
            "method": args.method,
            "parameters": food_mask.parameters(args.method),
        },
        "configs": {},
    }
    names = [p["name"] for p in report["photos"]]
    for kind in ("food", "plate"):
        (out / "masks" / kind).mkdir(parents=True)
    started = monotonic()
    for name in names:
        with Image.open(out / "input" / name) as image:
            masks = food_mask.segment(image, args.method)
        food_mask.save_png(masks.food, out / "masks" / "food" / f"{name}.png")
        food_mask.save_png(masks.plate, out / "masks" / "plate" / f"{name}.png")
    report["mask"]["seconds_all_images"] = round(monotonic() - started, 2)
    report["mask"]["sha256"] = {
        f"{kind}/{p.name}": sha256(p.read_bytes()).hexdigest()
        for kind in ("food", "plate")
        for p in sorted((out / "masks" / kind).glob("*.png"))
    }
    food = load_masks(out / "masks" / "food", names)
    plate = load_masks(out / "masks" / "plate", names)
    reference = None
    if args.reference:
        spec = json.loads(args.reference.read_text("utf-8"))
        size = Image.open(out / "input" / names[0]).size
        reference = {
            view["image"]: {
                "food": rasterize(view["food"], size),
                "plate": rasterize(view["food"] + view["plate"], size),
            }
            for view in spec["views"]
        }
        report["reference"] = {
            "file": str(args.reference),
            "sha256": sha256(args.reference.read_bytes()).hexdigest(),
            "annotator": spec["annotator"],
            "mask_quality": mask_quality(food, plate, reference),
        }

    if args.masks_only:
        (out / "comparison.json").write_text(json.dumps(report, indent=1), "utf-8")
        print(json.dumps(report.get("reference", {}).get("mask_quality", {}), indent=1))
        return 0
    runs = out / "runs"
    runs.mkdir()
    for config in CONFIGS:
        report["configs"][config] = {"repeats": []}
    for repeat in range(args.repeats):
        for config, entry in run_repeat(out, runs, repeat, food, plate, reference, report).items():
            report["configs"][config]["repeats"].append(entry)
    for config, value in report["configs"].items():
        ok = [r for r in value["repeats"] if r["status"] == "succeeded"]
        value["summary"] = {
            "succeeded": f"{len(ok)}/{len(value['repeats'])}",
            "registered": [r.get("registered", 0) for r in value["repeats"]],
            "points": [r.get("points", 0) for r in value["repeats"]],
            "total_seconds": [r.get("total_seconds") for r in value["repeats"]],
            "ref_non_food_share": [
                r.get("reference", {}).get("non_food_detection_share") for r in value["repeats"]
            ],
            "ref_off_plate_share": [
                r.get("reference", {}).get("off_plate_detection_share") for r in value["repeats"]
            ],
            "ref_food_coverage": [
                r.get("reference", {}).get("mean_food_coverage") for r in value["repeats"]
            ],
        }
    if reference:
        report["contact_sheets"] = [contact_sheet(out, view).name for view in reference]
    (out / "comparison.json").write_text(json.dumps(report, indent=1), "utf-8")
    for config, value in report["configs"].items():
        print(config, json.dumps(value["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
