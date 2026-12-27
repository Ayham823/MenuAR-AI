"""Write one food mask per photo, named ``<photo name>.png`` (white = food).

    python -m scripts.food_masks PHOTOS NEW_FOLDER [--model SPARSE_MODEL]

With a linked sparse model the photos of the dish correct each other. Photos the model did not link
are then left out.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from ai import food_cut, food_mask

PHOTOS = {".jpg", ".jpeg", ".png"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("photos", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, help="folder of a sparse COLMAP model")
    options = parser.parse_args(argv)
    names = sorted(p.name for p in options.photos.iterdir() if p.suffix.lower() in PHOTOS)
    if not names:
        raise SystemExit("No photos found.")

    def read(name):
        return np.asarray(Image.open(options.photos / name).convert("RGB"))

    options.output.mkdir(parents=True)
    if options.model:
        import pycolmap

        tracks = food_cut.model_tracks(pycolmap.Reconstruction(str(options.model)))
        masks = food_cut.cut_session(read, {n: tracks[n] for n in names if n in tracks})
    else:
        masks = {n: food_mask.segment(Image.fromarray(read(n)), "box-cut-v3").food for n in names}
    for name, mask in masks.items():
        food_mask.save_png(mask, options.output / f"{name}.png")
    summary = {
        "method": "box-cut-session-v3" if options.model else "box-cut-v3",
        "photos": len(names),
        "without_mask": sorted(set(names) - set(masks)),
        "empty": sorted(n for n, m in masks.items() if not m.any()),
        "food_fraction": {n: round(float(m.mean()), 4) for n, m in masks.items()},
        "parameters": food_cut.PARAMETERS,
    }
    (options.output / "masks.json").write_text(json.dumps(summary, indent=1) + "\n", "utf-8")
    print(f"{len(masks)} masks from {len(names)} photos, {len(summary['empty'])} empty")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
