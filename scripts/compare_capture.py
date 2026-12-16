"""Compare CPU matchers on one privately authorized JPEG or PNG pair."""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path
from random import Random
from time import perf_counter

MAX_BYTES = 8 * 1024**2
MAX_EDGE = 768
RESIDUAL_PX = 1.5
SIGNATURES = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")
METHODS = ("sift", "orb", "p03_gradient")
# Opt-in detectors for low-texture views; not in the default set, so saved levels stay comparable.
EXTRA_METHODS = ("rootsift_dense", "affine_sift")


def read_frame(path, cv, np):
    with path.open("rb") as stream:
        content = stream.read(MAX_BYTES + 1)
    if not content.startswith(SIGNATURES) or not 0 < len(content) <= MAX_BYTES:
        raise ValueError("Expected a bounded JPEG or PNG")
    full = cv.imdecode(np.frombuffer(content, dtype=np.uint8), cv.IMREAD_GRAYSCALE)
    if full is None:
        raise ValueError("Image decoding failed")
    height, width = full.shape
    scale = min(1, MAX_EDGE / max(width, height))
    shape = round(width * scale), round(height * scale)
    if min(shape) < 24:
        raise ValueError("Grayscale frame is too narrow")
    gray = cv.resize(full, shape, interpolation=cv.INTER_AREA)
    return gray, {
        "sha256": sha256(content).hexdigest(),
        "source_width": width,
        "source_height": height,
        "width": shape[0],
        "height": shape[1],
    }


def _roi(image, bounds, np):
    height, width = image.shape
    if bounds is None:
        return None
    x0, y0, x1, y1 = bounds
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("Crop bounds must be ordered normalized coordinates")
    mask = np.zeros_like(image)
    mask[round(y0 * height) : round(y1 * height), round(x0 * width) : round(x1 * width)] = 255
    return mask


def _rootsift(described, np):
    keypoints, descriptors = described
    if descriptors is None:
        return keypoints, None
    descriptors = descriptors / np.maximum(np.abs(descriptors).sum(1, keepdims=True), 1e-7)
    return keypoints, np.sqrt(descriptors).astype(np.float32)


def _native(detector, distance, frames, masks, cv, transform=None):
    described = [
        detector.detectAndCompute(frame, mask) for frame, mask in zip(frames, masks, strict=True)
    ]
    if transform is not None:
        described = [transform(item) for item in described]
    (ak, a), (bk, b) = described
    if a is None or b is None or min(len(a), len(b)) < 2:
        return (), (len(ak), len(bk))
    matcher = cv.BFMatcher(distance)
    both = [
        {
            pair[0].queryIdx: pair[0].trainIdx
            for pair in matcher.knnMatch(left, right, k=2)
            if len(pair) == 2 and pair[0].distance < 0.75 * pair[1].distance
        }
        for left, right in ((a, b), (b, a))
    ]
    matches = tuple((ak[i].pt, bk[j].pt) for i, j in sorted(both[0].items()) if both[1].get(j) == i)
    return matches, (len(ak), len(bk))


def _existing(frames, masks):
    import torch

    from ai.incremental import describe, match_descriptors

    torch.set_num_threads(2)

    def restricted(frame, mask):
        raster = torch.from_numpy(frame).float() / 255
        features, descriptors = describe(raster)
        if mask is None:
            return features, descriptors
        keep = [i for i, (x, y) in enumerate(features) if mask[int(y), int(x)]]
        return tuple(features[i] for i in keep), descriptors[:, keep]

    descriptions = [restricted(frame, mask) for frame, mask in zip(frames, masks, strict=True)]
    return match_descriptors(*descriptions), tuple(
        len(descriptor[0]) for descriptor in descriptions
    )


def _residual(f, left, right, np):
    a = np.column_stack((left, np.ones(len(left))))
    b = np.column_stack((right, np.ones(len(right))))
    u, v = a @ f.T, b @ f
    return np.abs((b * u).sum(1)) / np.sqrt(
        np.maximum((u[:, :2] ** 2).sum(1) + (v[:, :2] ** 2).sum(1), 1e-14)
    )


def verify(matches, frames, cv, np):
    if len(matches) < 12:
        return {"status": "insufficient_matches"}
    points = np.asarray(matches, dtype=np.float64)
    indexes = list(range(len(points)))
    Random(13).shuffle(indexes)
    reserved = len(indexes) // 3
    fit, held = points[indexes[reserved:]], points[indexes[:reserved]]
    cv.setRNGSeed(13)
    try:
        f, _ = cv.findFundamentalMat(fit[:, 0], fit[:, 1], cv.USAC_MAGSAC, RESIDUAL_PX, 0.999, 6000)
    except cv.error:  # degenerate support, e.g. all matches on one plane or line
        f = None
    if f is None or f.shape != (3, 3) or not np.isfinite(f).all():
        return {"status": "no_consistent_epipolar_model", "check_matches": reserved}
    check_errors = _residual(f, held[:, 0], held[:, 1], np)
    supported = points[_residual(f, points[:, 0], points[:, 1], np) <= RESIDUAL_PX]
    check_count = int((check_errors <= RESIDUAL_PX).sum())
    spread = []
    for side, frame in enumerate(frames):
        h, w = frame.shape
        cells = {(int(x * 4 / w), int(y * 4 / h)) for x, y in supported[:, side]}
        spread.append(len(cells))
    homography_support = 0
    if len(supported) >= 4:
        _, inliers = cv.findHomography(supported[:, 0], supported[:, 1], cv.RANSAC, 2.0)
        if inliers is not None:
            homography_support = int(inliers.sum())
    reliable = (
        len(supported) >= 18
        and check_count >= 8
        and check_count / reserved >= 0.60
        and min(spread) >= 4
        and homography_support / len(supported) < 0.85
    )
    return {
        "status": "overlap_supported" if reliable else "overlap_inconclusive",
        "epipolar_inliers": len(supported),
        "check_matches": reserved,
        "check_inliers": check_count,
        "spatial_cells": spread,
        "homography_inliers": homography_support,
        "median_check_error_px": float(np.median(check_errors)),
    }


def foreground(path, shape, cv, np):
    """Binary mask from a derived foreground image (non-black pixels), resized to shape."""
    image, _ = read_frame(path, cv, np)
    mask = (image > 8).astype(np.uint8) * 255
    if mask.shape != shape:
        mask = cv.resize(mask, (shape[1], shape[0]), interpolation=cv.INTER_NEAREST)
    return mask


def compare(paths, bounds=None, mask_paths=None, methods=METHODS):
    os.environ["OPENCV_IO_MAX_IMAGE_PIXELS"] = "16000000"
    import cv2 as cv
    import numpy as np

    cv.setNumThreads(2)
    frames, sources = zip(*(read_frame(path, cv, np) for path in paths), strict=True)
    if sources[0]["sha256"] == sources[1]["sha256"]:
        raise ValueError("Choose two distinct images")
    if mask_paths is not None:
        masks = tuple(
            foreground(path, frame.shape, cv, np)
            for path, frame in zip(mask_paths, frames, strict=True)
        )
    else:
        masks = tuple(
            _roi(frame, area, np)
            for frame, area in zip(frames, bounds or (None, None), strict=True)
        )
    available = {
        "sift": lambda: _native(cv.SIFT_create(1500), cv.NORM_L2, frames, masks, cv),
        "orb": lambda: _native(cv.ORB_create(1500), cv.NORM_HAMMING, frames, masks, cv),
        "p03_gradient": lambda: _existing(frames, masks),
        "rootsift_dense": lambda: _native(
            cv.SIFT_create(4000, contrastThreshold=0.02),
            cv.NORM_L2,
            frames,
            masks,
            cv,
            lambda item: _rootsift(item, np),
        ),
        # ASIFT with tilts up to 2 (5 simulated tilts x rotations), 500 SIFT features each.
        "affine_sift": lambda: _native(
            cv.AffineFeature_create(cv.SIFT_create(500), 2, 0, 2**0.5, 72),
            cv.NORM_L2,
            frames,
            masks,
            cv,
        ),
    }
    results = []
    for name in methods:
        started = perf_counter()
        try:
            matches, corners = available[name]()
        except ImportError as error:
            results.append({"method": name, "status": "unavailable", "reason": str(error)})
            continue
        metrics = verify(matches, frames, cv, np)
        results.append(
            {
                "method": name,
                "corners": corners,
                "tentative_matches": len(matches),
                "elapsed_s": round(perf_counter() - started, 4),
                **metrics,
            }
        )
    return {
        "schema": "menuar.capture-comparison.v1",
        "opencv": cv.__version__,
        "numpy": np.__version__,
        "input_frames": sources,
        "manual_rois": bounds,
        "foreground_masks": None if mask_paths is None else [str(Path(p).name) for p in mask_paths],
        "calibration": "unverified",
        "physical_scale": "unknown",
        "methods": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photos", type=Path, nargs=2)
    parser.add_argument("--roi", type=float, nargs=8, metavar=("X0", "Y0", "X1", "Y1") * 2)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.photos, (args.roi[:4], args.roi[4:]) if args.roi else None)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    print(args.out)


if __name__ == "__main__":
    main()
