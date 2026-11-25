"""Estimate lengths on a photographed metric reference plane and evaluate held-out measurements."""
import argparse
import json
import math
from pathlib import Path
import re

import numpy as np


METHOD = "planar-reference-v1"
DIMENSIONS = ("width", "depth", "height", "plate_diameter")
SAMPLES = 256
SEED = 42


def numbers(value, shape):
    raw = np.asarray(value)
    if raw.shape != shape or raw.dtype.kind not in "iuf" or not np.isfinite(raw).all():
        raise ValueError("Invalid numeric shape or value.")
    return raw.astype(float)


def transform(corners, size, endpoints):
    """Solve an image-to-metric homography after centering and scaling image points."""
    edges = np.roll(corners, -1, axis=0) - corners
    following = np.roll(edges, -1, axis=0)
    turns = edges[:, 0] * following[:, 1] - edges[:, 1] * following[:, 0]
    if not (np.all(turns > 0) or np.all(turns < 0)):
        raise ValueError("Reference corners must trace a convex rectangle in order.")
    center = corners.mean(axis=0)
    scale = np.max(np.abs(corners - center))
    matrix, targets = [], []
    for (x, y), (u, v) in zip((corners - center) / scale, ((0, 0), (1, 0), (1, 1), (0, 1))):
        matrix.extend(([x, y, 1, 0, 0, 0, -u*x, -u*y], [0, 0, 0, x, y, 1, -v*x, -v*y]))
        targets.extend((u, v))
    if np.linalg.cond(matrix) > 1e6:
        raise ValueError("The reference geometry is ill-conditioned.")
    homography = np.append(np.linalg.solve(matrix, targets), 1).reshape(3, 3)
    points = np.vstack((corners, endpoints))
    mapped = np.column_stack(((points - center) / scale, np.ones(len(points)))) @ homography.T
    if np.any(mapped[:, 2] <= 1e-6):
        raise ValueError("The requested measurement reaches the projected plane horizon.")
    metric = mapped[4:, :2] / mapped[4:, 2:] * size
    length = float(np.linalg.norm(metric[1] - metric[0]))
    if length <= 0 or not math.isfinite(length):
        raise ValueError("Two distinct endpoints are required.")
    return length


def abstain(reason):
    return {"status": "abstained", "reason": reason, "estimate_cm": None}


def measure(view, dimension, points):
    if view.get("coplanar_confirmed") is not True:
        return abstain("Confirm both endpoints share the marker plane, or capture a new view.")
    plane = "vertical" if dimension == "height" else "horizontal"
    if view.get("plane") != plane:
        return abstain(f"Capture a {plane} reference in the measurement plane.")
    if not view.get("reference"):
        return abstain("Capture a rectangular marker with measured side lengths.")
    ref = view["reference"]
    if not isinstance(ref, dict):
        raise ValueError("The metric reference must be a rectangle annotation.")
    size = numbers(ref["size_cm"], (2,))
    size_error = float(numbers(ref["tolerance_cm"], ()))
    pixel_error = float(numbers(view["pixel_tolerance"], ()))
    image_size = numbers(view["image_size_px"], (2,))
    if pixel_error <= 0 or size_error < 0 or np.any(size <= size_error) or np.any(image_size <= 1):
        raise ValueError("Invalid image, reference size or measurement tolerance.")
    corners = numbers(ref["corners_px"], (4, 2))
    endpoints = numbers(points, (2, 2))
    all_points = np.vstack((corners, endpoints))
    if np.any(all_points < 0) or np.any(all_points > image_size - 1):
        raise ValueError("Image landmarks must lie within the oriented image.")
    if np.min(np.linalg.norm(np.roll(corners, -1, axis=0) - corners, axis=1)) < 8 * pixel_error:
        return abstain("Capture a larger reference relative to landmark uncertainty.")
    try:
        nominal = transform(corners, size, endpoints)
    except (ValueError, np.linalg.LinAlgError) as exc:
        return abstain(str(exc))
    rng = np.random.default_rng(SEED)
    varied = []
    for _ in range(SAMPLES):
        coordinates = all_points + rng.uniform(-pixel_error, pixel_error, all_points.shape)
        lengths = size + rng.uniform(-size_error, size_error, 2)
        try:
            varied.append(transform(coordinates[:4], lengths, coordinates[4:]))
        except (ValueError, np.linalg.LinAlgError):
            continue
    if len(varied) < SAMPLES * .95:
        return abstain("Small annotation changes make the reference geometry unstable.")
    low, high = np.quantile(varied, [.025, .975]).tolist()
    if max(abs(nominal - low), abs(high - nominal)) / nominal > .20:
        return abstain("Annotation sensitivity exceeds 20% of the estimated length.")
    return {"status": "estimated", "estimate_cm": nominal, "sensitivity_95_cm": [low, high]}


def predict(capture):
    predictions = {}
    for view in capture.get("views", []):
        if not isinstance(view, dict) or not isinstance(view.get("endpoints_px"), dict):
            raise ValueError("Each view requires a map of named endpoint pairs.")
        for dimension, endpoints in view["endpoints_px"].items():
            if dimension not in DIMENSIONS or dimension in predictions:
                raise ValueError("Supply each supported dimension at most once per capture.")
            predictions[dimension] = measure(view, dimension, endpoints)
    for dimension in DIMENSIONS:
        predictions.setdefault(dimension, abstain("A calibrated view and endpoint pair are required."))
    return predictions


def report(dataset, evaluate=False):
    if not isinstance(dataset, dict) or dataset.get("schema") != METHOD or not isinstance(dataset.get("captures"), list):
        raise ValueError("Expected a planar-reference-v1 capture set.")
    results, seen = [], set()
    stats = {}
    for capture in dataset["captures"]:
        if not isinstance(capture, dict) or not isinstance(capture.get("views"), list):
            raise ValueError("A capture must contain a list of views.")
        capture_id = capture["capture_id"]
        if not isinstance(capture_id, str) or not capture_id or capture_id in seen:
            raise ValueError("Supply unique nonempty capture identifiers.")
        seen.add(capture_id)
        result = predict(capture)
        results.append({"capture_id": capture_id, "dimensions": result})
        if not evaluate:
            continue
        kind = capture["data_kind"]
        if kind not in ("synthetic", "measured-food"):
            raise ValueError("Label evaluation data as synthetic or measured-food.")
        if kind == "measured-food":
            for field in ("object_id", "rights_record", "measurement_method"):
                if not isinstance(capture.get(field), str) or not capture[field].strip():
                    raise ValueError("Measured-food evaluation requires object, rights and measurement provenance.")
            if any(not re.fullmatch("[a-f0-9]{64}", str(view.get("image_sha256", ""))) for view in capture["views"]):
                raise ValueError("Measured-food views require the SHA-256 of the oriented image used for landmarks.")
        group = stats.setdefault(kind, {})
        if not isinstance(capture.get("ground_truth_cm"), dict):
            raise ValueError("Evaluation requires a ground_truth_cm map.")
        for dimension, actual in capture["ground_truth_cm"].items():
            if dimension not in DIMENSIONS or type(actual) not in (float, int) or not math.isfinite(actual) or actual <= 0:
                raise ValueError("Ground truth must be positive, finite and use a supported dimension.")
            item = group.setdefault(dimension, {"reference_count": 0, "errors": [], "percent_errors": []})
            item["reference_count"] += 1
            estimate = result[dimension]["estimate_cm"]
            if estimate is not None:
                error = abs(estimate - actual)
                item["errors"].append(error)
                item["percent_errors"].append(100 * error / actual)
    output = {"method": METHOD, "sensitivity_samples": SAMPLES, "seed": SEED, "captures": results}
    if evaluate:
        metrics = {}
        for kind, group in stats.items():
            metrics[kind] = {}
            for dimension, item in group.items():
                count = len(item["errors"])
                total = item["reference_count"]
                metrics[kind][dimension] = {
                    "ground_truth_count": total, "estimated_count": count, "abstained_count": total - count,
                    "coverage": count / total, "mae_cm": sum(item["errors"]) / count if count else None,
                    "mean_absolute_percentage_error": sum(item["percent_errors"]) / count if count else None,
                }
        output["metrics_by_data_kind"] = metrics
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["estimate", "evaluate"])
    parser.add_argument("captures", type=Path)
    args = parser.parse_args()
    try:
        dataset = json.loads(args.captures.read_text(encoding="utf-8"))
        output = report(dataset, args.action == "evaluate")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(1, f"Invalid capture set: {exc}\n")
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
