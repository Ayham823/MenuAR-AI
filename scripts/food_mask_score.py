"""Score food masks against references, each kind of reference on its own (CPU, no training).

    python -m scripts.food_mask_score run MANIFEST.json NEW.json --split check --method box-cut-v3
    python -m scripts.food_mask_score show RESULT.json [RESULT.json ...]

The manifest lists photos: ``id``, ``photo`` (path beside the manifest), ``split``, ``group`` and at
least one reference: ``box`` (drawn by a person), ``mask`` (a published mask file) or ``polygons``
(an outline, traced by whoever the report names). ``session`` groups photos of one dish and names
its sparse model for ``box-cut-session-v3``.
"""

import argparse
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw

from ai import food_mask

SESSION = "box-cut-session-v3"
ORBIT = "plate-orbit"
KINDS = ("box", "mask", "outline")
GOOD = 0.8


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max(int((a | b).sum()), 1))


def box_of(mask: np.ndarray) -> list[int]:
    ys, xs = np.nonzero(mask)
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def box_overlap(a, b) -> float:
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    areas = sum((q[2] - q[0]) * (q[3] - q[1]) for q in (a, b))
    return float(width * height / (areas - width * height))


def compare(mask: np.ndarray, item: dict, folder: Path) -> dict:
    """Overlap from 0 to 1 with every reference the photo has; an empty mask scores 0."""
    scores = {}
    if "box" in item:
        scores["box"] = box_overlap(box_of(mask), item["box"]) if mask.any() else 0.0
    references = {}
    if "mask" in item:
        references["mask"] = np.asarray(Image.open(folder / item["mask"]).convert("L")) > 127
    if "polygons" in item:
        canvas = Image.new("L", mask.shape[::-1])
        for polygon in item["polygons"]:
            ImageDraw.Draw(canvas).polygon([tuple(p) for p in polygon], fill=255)
        references["outline"] = np.asarray(canvas) > 127
    for kind, reference in references.items():
        both = float((mask & reference).sum())
        scores[kind] = overlap(mask, reference)
        scores[f"{kind}_precision"] = both / max(int(mask.sum()), 1)
        scores[f"{kind}_recall"] = both / max(int(reference.sum()), 1)
    return {name: round(value, 4) for name, value in scores.items()}


def _session_masks(items: list[dict], folder: Path) -> dict[str, np.ndarray]:
    import pycolmap

    from ai import food_cut

    session = items[0]["session"]
    root = folder / session["photos"]
    tracks = food_cut.model_tracks(pycolmap.Reconstruction(str(folder / session["model"])))
    every = max(1, len(tracks) // session.get("use", 24))
    wanted = {i["name_in_model"] for i in items}
    names = sorted(wanted & set(tracks)) + sorted(set(tracks) - wanted)[::every]
    return food_cut.cut_session(
        lambda name: np.asarray(Image.open(root / name).convert("RGB")),
        {name: tracks[name] for name in names},
    )


def _single(photo: Image.Image, method: str) -> np.ndarray:
    if method != ORBIT:
        return food_mask.segment(photo, method).food
    from ai.plate_orbit import Options, masks

    try:
        return masks(np.asarray(photo), Options())[1]
    except ValueError:  # it found no plate
        return np.zeros(photo.size[::-1], bool)


def run(manifest: Path, split: str, method: str, part=(0, 1), save: Path | None = None) -> dict:
    folder = manifest.parent
    items = [i for i in json.loads(manifest.read_text("utf-8")) if i["split"] == split]
    rows = []

    def add(item, mask, seconds):
        if save:
            save.mkdir(parents=True, exist_ok=True)
            food_mask.save_png(mask, save / f"{item['id']}.png")
        row = {"id": item["id"], "group": item["group"], "seconds": round(seconds, 2)}
        rows.append(row | compare(mask, item, folder))

    if method == SESSION:
        groups = sorted({i["group"] for i in items if "session" in i})[part[0] :: part[1]]
        for group in groups:
            members = [i for i in items if i["group"] == group]
            started = perf_counter()
            masks = _session_masks(members, folder)
            each = (perf_counter() - started) / len(masks)
            for item in members:
                # the model's photos may be smaller than the scored ones
                size = Image.open(folder / item["photo"]).size
                mask = masks.get(item["name_in_model"], np.zeros(size[::-1], bool))
                resized = Image.fromarray(mask).resize(size, Image.NEAREST)
                add(item, np.asarray(resized) > 0, each)
    else:
        for item in items[part[0] :: part[1]]:
            photo = Image.open(folder / item["photo"]).convert("RGB")
            started = perf_counter()
            mask = _single(photo, method)
            add(item, mask, perf_counter() - started)
    return {"method": method, "split": split, "photos": rows}


def summarise(results: list[dict]) -> list[dict]:
    """Mean and share of good photos for each method, group and kind of reference."""
    merged: dict = {}
    for result in results:
        for row in result["photos"]:
            for group in (row["group"], "all"):
                merged.setdefault((result["method"], result["split"], group), []).append(row)
    table = []
    for (method, split, group), rows in sorted(merged.items()):
        for kind in KINDS:
            values = [r[kind] for r in rows if kind in r]
            if values:
                table.append(
                    {
                        "method": method,
                        "split": split,
                        "group": group,
                        "reference": kind,
                        "photos": len(values),
                        "mean": round(float(np.mean(values)), 3),
                        "median": round(float(np.median(values)), 3),
                        "good": sum(v >= GOOD for v in values),
                        "failed": sum(v < 0.5 for v in values),
                        "seconds": round(float(np.median([r["seconds"] for r in rows])), 2),
                    }
                )
    return table


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    score = commands.add_parser("run")
    score.add_argument("manifest", type=Path)
    score.add_argument("output", type=Path)
    score.add_argument("--split", required=True)
    score.add_argument("--method", choices=(*food_mask.METHODS, ORBIT, SESSION), required=True)
    score.add_argument("--part", default="0/1", help="for example 1/3: the second of three parts")
    score.add_argument("--save-masks", type=Path)
    show = commands.add_parser("show")
    show.add_argument("results", type=Path, nargs="+")
    options = parser.parse_args(argv)
    if options.command == "show":
        results = [json.loads(p.read_text("utf-8")) for p in options.results]
        for row in summarise(results):
            print("  ".join(f"{k}={v}" for k, v in row.items()))
        return 0
    if options.output.exists():
        raise SystemExit(f"{options.output} exists; earlier results are kept.")
    index, count = (int(v) for v in options.part.split("/"))
    result = run(
        options.manifest, options.split, options.method, (index, count), options.save_masks
    )
    options.output.write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
