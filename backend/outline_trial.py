"""Run the pinned outline engine and its preprocessing in one measured process."""

import json
import sys
from pathlib import Path

from PIL import Image

from ai import food_mask, surface
from ai.outline_hull import Options
from scripts import outline_hull


def main(argv: list[str]) -> int:
    photos, masks, work, output = map(Path, argv[:4])
    if output.exists() or masks.exists() or work.exists():
        raise ValueError("Outline trial requires fresh output directories")
    masks.mkdir()
    for photo in sorted(photos.glob("*.jpg")):
        with Image.open(photo) as image:
            mask = food_mask.segment(image, "box-cut-v3")
            food_mask.save_png(mask.food, masks / (photo.name + ".png"))

    # Keep the surrounding table features for the plane fit.
    sparse = surface.sparse(photos, work, surface.Options())
    best = next((m for m in sparse["models"] if m["id"] == sparse["best"]), None)
    if best is None or best["registered"] <= Options().misses:
        output.mkdir()
        summary = {"status": "failed", "reason": "insufficient_linked_views"}
        code = 2
    else:
        model = work / "sparse" / str(best["id"])
        try:
            code = outline_hull.main([str(photos), str(masks), str(model), str(output), *argv[4:]])
        except IndexError as error:
            import numpy as np

            if not isinstance(error, np.exceptions.AxisError):
                raise
            from ai.outline_hull import load

            _, _, cloud = load(photos, masks, model)
            if len(cloud["food"]):
                raise
            output.mkdir(exist_ok=True)
            summary = {"status": "failed", "reason": "no_food_points"}
            code = 2
        except ValueError as error:
            if str(error) != "too few points around the food to find the table":
                raise
            output.mkdir(exist_ok=True)
            summary = {"status": "failed", "reason": "insufficient_table_points"}
            code = 2
        else:
            summary = json.loads((output / "summary.json").read_bytes())
        summary["registered"] = best["registered"]
        summary["mean_reprojection_px"] = best["mean_reprojection_px"]
        summary["sparse_points"] = best["points"]
    summary["preprocessing"] = "box-cut-v3"
    (output / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
