"""Photos, food masks and linked cameras from a video filmed around a dish.

    python -m scripts.orbit_video <video> <mask-video> <new-folder> [--frames 120] [--threads 4]

Takes the sharpest frame of each equal part of the video. Each frame is matched with the next six,
and every fifth frame with every other fifth one, which closes the turn. Writes ``photos/``,
``masks/``, ``sparse/`` (the largest model) and ``linking.json``. Exit code 2: under half linked.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from time import monotonic

LONGEST = 1280  # pixels of a saved photo
FEATURE_SIZE, FEATURES = 1000, 2048
NEXT, FAR = 6, 5


def pairs(count: int) -> list[tuple[int, int]]:
    """Neighbours in time, then a sparse set of far pairs."""
    near = {(i, j) for i in range(count) for j in range(i + 1, min(count, i + NEXT + 1))}
    far = {(i, j) for i in range(0, count, FAR) for j in range(i + NEXT + 1, count, FAR)}
    return sorted(near | far)


def frames(video: Path, masks: Path, out: Path, count: int) -> int:
    """Save the sharpest frame of each part with its mask, named by its place in the video."""
    import cv2

    colour, food = cv2.VideoCapture(str(video)), cv2.VideoCapture(str(masks))
    total = int(colour.get(cv2.CAP_PROP_FRAME_COUNT))
    if total < 1:
        raise SystemExit(f"cannot read {video}")
    best, index = {}, 0
    while True:
        read, image = colour.read()
        read_mask, mask = food.read()
        if not read or not read_mask:
            break
        part = min(count - 1, index * count // total)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        sharp = cv2.Laplacian(small, cv2.CV_64F).var()
        if part not in best or sharp > best[part][0]:
            scale = min(1, LONGEST / max(image.shape[:2]))
            size = (round(image.shape[1] * scale), round(image.shape[0] * scale))
            photo = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
            best[part] = (sharp, index, photo, cv2.resize(mask, size, interpolation=0))
        index += 1
    for folder in ("photos", "masks"):
        (out / folder).mkdir(parents=True)
    for _, index, photo, mask in best.values():
        name = f"f{index:04d}.jpg"
        cv2.imwrite(str(out / "photos" / name), photo, [cv2.IMWRITE_JPEG_QUALITY, 95])
        white = (mask[..., 0] > 127).astype("uint8") * 255
        cv2.imwrite(str(out / "masks" / f"{name}.png"), white)
    return len(best)


def link(out: Path, threads: int) -> dict:
    import pycolmap as pc

    work = out / "linking"
    work.mkdir()
    database, photos = work / "database.db", out / "photos"
    pc.set_random_seed(42)
    extraction = pc.FeatureExtractionOptions()
    extraction.max_image_size, extraction.num_threads = FEATURE_SIZE, threads
    extraction.use_gpu = False
    extraction.sift.max_num_features, extraction.sift.max_num_orientations = FEATURES, 1
    reader = pc.ImageReaderOptions()
    reader.camera_model = "SIMPLE_RADIAL"
    pc.extract_features(
        database,
        photos,
        camera_mode=pc.CameraMode.SINGLE,
        reader_options=reader,
        extraction_options=extraction,
        device=pc.Device.cpu,
    )
    names = sorted(path.name for path in photos.iterdir())
    listed = work / "pairs.txt"
    listed.write_text("".join(f"{names[i]} {names[j]}\n" for i, j in pairs(len(names))), "utf-8")
    pairing = pc.ImportedPairingOptions()
    pairing.match_list_path = str(listed)
    pc.match_image_pairs(
        database,
        matching_options=pc.FeatureMatchingOptions(num_threads=threads, use_gpu=False),
        pairing_options=pairing,
        device=pc.Device.cpu,
    )
    options = pc.IncrementalPipelineOptions(
        num_threads=threads, ba_use_gpu=False, random_seed=42, min_model_size=5
    )
    models = pc.incremental_mapping(database, photos, work / "models", options=options)
    found = sorted(
        (
            {"id": k, "photos": m.num_reg_images(), "points": m.num_points3D()}
            for k, m in models.items()
        ),
        key=lambda row: (-row["photos"], -row["points"]),
    )
    result = {"photos": len(names), "models": found}
    if found:
        best = models[found[0]["id"]]
        result["reprojection_px"] = round(best.compute_mean_reprojection_error(), 3)
        shutil.copytree(work / "models" / str(found[0]["id"]), out / "sparse")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("video", "masks", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {args.out}; choose a new folder")
    clock = monotonic()
    frames(args.video, args.masks, args.out, args.frames)
    result = link(args.out, args.threads) | {"seconds": round(monotonic() - clock, 1)}
    (args.out / "linking.json").write_text(json.dumps(result, indent=1), "utf-8")
    print(json.dumps(result))
    return 0 if result["models"] and 2 * result["models"][0]["photos"] >= result["photos"] else 2


if __name__ == "__main__":
    sys.exit(main())
