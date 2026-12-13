"""Run a paired, authored-only view-choice diagnostic through the existing P03 engine."""

import argparse
import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import dist, isfinite
from pathlib import Path
from statistics import median
from time import perf_counter

import torch

from ai.contracts.capture import ImageGrid
from ai.contracts.core import ArtifactRef
from ai.contracts.spatial import PinholeIntrinsics
from ai.incremental import FEATURE_PROFILE, describe, match_descriptors, reconstruct_sequence
from ai.layered_shape import ANCHOR, PREFIX, render
from ai.multiview import CalibratedImage
from ai.multiview_fixture import F, H, W, _png
from ai.next_view import METHOD, rank_views

SESSION = "p03-authored-layered-v1"
LIMIT_PX = 2.0


def _dump(value):
    return json.dumps(value, sort_keys=True, indent=2, allow_nan=False).encode()


def _ref(name, data):
    return ArtifactRef(name, sha256(data).hexdigest())


@dataclass(frozen=True)
class _Frame:
    image: CalibratedImage
    pixels: torch.Tensor
    depth: torch.Tensor
    site: tuple
    rotation: tuple


def _capture(name, site, rotation, intrinsics, files):
    gray, _, depth = render(site, rotation)
    path = name + ".png"
    files[path] = _png(gray)
    image = CalibratedImage(name, _ref(path, files[path]), intrinsics)
    return _Frame(image, gray, depth, site, rotation)


def _run(frames):
    # The authored depth map and extrinsics stay outside both P03 calls.
    rejected = []
    sequence = reconstruct_sequence(
        tuple(f.image for f in frames),
        tuple(f.pixels for f in frames),
        threshold_px=LIMIT_PX,
        session_id=SESSION,
        rejected=rejected,
    )
    return sequence, rejected


def _surface(pixel, depth):
    x, y = pixel
    z = float(depth[int(y), int(x)])
    if not isfinite(z):
        return None
    return ((x - W / 2) * z / F, (H / 2 - y) * z / F, -z)


def _transfer(xyz, frame):
    delta = [p - s for p, s in zip(xyz, frame.site, strict=True)]
    x, y, z = [
        sum(d * c for d, c in zip(delta, col, strict=True))
        for col in zip(*frame.rotation, strict=True)
    ]
    if z <= 0:
        return None
    return W / 2 + F * x / z, H / 2 + F * y / z


def _diagnostic(cloud, first, other, descriptors):
    """Check first-view matches against projected reference pixels, without an occlusion test."""
    tracked = {t.pixels[0] for t in cloud.tracks}
    matches = match_descriptors(descriptors, describe(other.pixels))
    errors = []
    for pixel, target in matches:
        point = _surface(pixel, first.depth)
        if point is not None and pixel in tracked:
            expected = _transfer(point, other)
            if expected is not None:
                errors.append(dist(expected, target))
    return {
        "matches_from_first": len(matches),
        "checked": len(errors),
        "within_2px": sum(d <= LIMIT_PX for d in errors),
    }


def _reference(cloud, first):
    points = []
    for t in cloud.tracks:
        actual = _surface(t.pixels[0], first.depth)
        inferred = t.point.position
        relative = abs(inferred[2] - actual[2]) / abs(actual[2]) if actual else None
        points.append(
            {
                "pixels": t.pixels,
                "inferred": inferred,
                "reference": actual,
                "depth_fraction_error": relative,
                "residual_px": t.point.reprojection_px,
            }
        )
    errors = [p["depth_fraction_error"] for p in points if p["reference"] is not None]
    return {
        "points": points,
        "checked_depths": len(errors),
        "median_absolute_relative_depth_error": median(errors) if errors else None,
        "median_observation_residual_px": median(
            e for t in cloud.tracks for e in t.point.reprojection_px
        ),
        "camera_centre_error": dist(cloud.poses[1].translation, PREFIX[1]),
        "estimated_poses": [asdict(p) for p in cloud.poses],
    }


def _trial(prefix, base, extra, descriptors, files):
    started = perf_counter()
    rows, rejected = _run((*prefix, extra))
    seconds = perf_counter() - started
    if rows[0].cloud != base:
        raise RuntimeError("paired comparison changed its baseline")
    accepted = len(rows) == 2
    if accepted == bool(rejected):
        raise RuntimeError("inconsistent incremental outcome")
    row = rows[-1]
    image = extra.image.identifier
    result = {
        "id": image,
        "site": extra.site,
        "rotation": extra.rotation,
        "registered": accepted,
        "reason": None if accepted else rejected[0]["reason"],
        "elapsed_s": seconds,
        "total": len(row.cloud.tracks),
        "new": row.new_tracks if accepted else None,
        "extended": row.extended_tracks if accepted else None,
        "diagnostic": _diagnostic(base, prefix[0], extra, descriptors),
    }
    if accepted:
        files[image + ".ply"] = row.cloud.ply()
        kept = row.cloud.tracks[: len(base.tracks)]
        differences = []
        for original, updated in zip(base.tracks, kept, strict=True):
            if updated.views[:2] != (0, 1) or updated.pixels[:2] != original.pixels:
                raise RuntimeError("original track ordering changed")
            reference = _surface(original.pixels[0], prefix[0].depth)
            if reference:
                differences.append(abs(updated.point.position[2] / reference[2] - 1))
        result["paired_depths"] = len(differences)
        result["paired_depth_error"] = median(differences) if differences else None
        result["camera_centre_error"] = dist(row.cloud.poses[-1].translation, extra.site)
        result["poses"] = [asdict(p) for p in row.cloud.poses]
        result["tracks"] = [
            {
                "views": t.views,
                "pixels": t.pixels,
                "inferred": t.point.position,
                "residual_px": t.point.reprojection_px,
            }
            for t in row.cloud.tracks
        ]
    return result


def experiment():
    """Build a reproducible in-memory result. One candidate per restart of the shared pair."""
    calibration = {"width": W, "height": H, "fx": F, "fy": F, "cx": W / 2, "cy": H / 2}
    files = {"calibration.json": _dump(calibration)}
    intrinsics = PinholeIntrinsics(
        ImageGrid(W, H), F, F, W / 2, H / 2, _ref("calibration.json", files["calibration.json"])
    )
    pair = tuple(
        _capture(f"base-{i + 1}", site, ANCHOR, intrinsics, files)
        for i, site in enumerate(PREFIX[:2])
    )
    rows, _ = _run(pair)
    base = rows[0].cloud
    files["base.ply"] = base.ply()
    evidence = tuple(f.image.source for f in pair) + (intrinsics.calibration,)
    ranked = rank_views(base, evidence)
    desc = describe(pair[0].pixels)
    results = []
    for i, choice in enumerate(ranked):
        pose = choice.candidate.pose
        frame = _capture(f"candidate-{i + 1}", pose.translation, pose.rotation, intrinsics, files)
        entry = _trial(pair, base, frame, desc, files)
        results.append(
            dict(
                entry,
                angle=choice.candidate.identifier,
                score=choice.heuristic_score,
                support=choice.visible_support,
                gap_rad=choice.angular_gap,
                weak_support=choice.weak_support,
            )
        )
    controls = []
    for i, site in enumerate((*PREFIX[2:], (0.5, 0.0, 0.0))):
        frame = _capture(f"control-{i + 1}", site, ANCHOR, intrinsics, files)
        controls.append(_trial(pair, base, frame, desc, files))
    return {
        "scope": "authored-layered-shape",
        "physical_scale": None,
        "session": SESSION,
        "pytorch": str(torch.__version__),
        "feature": FEATURE_PROFILE,
        "method": METHOD,
        "threads": torch.get_num_threads(),
        "grid": calibration,
        "baseline_sites": PREFIX[:2],
        "baseline_rotation": ANCHOR,
        "baseline": _reference(base, pair[0]),
        "candidates": results,
        "controls": controls,
        "sha256": {key: sha256(data).hexdigest() for key, data in files.items()},
    }, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    dest = parser.parse_args().output
    dest.mkdir(exist_ok=False, parents=False)
    torch.set_num_threads(1)
    summary, files = experiment()
    for name, data in files.items():
        (dest / name).write_bytes(data)
    (dest / "result.json").write_bytes(_dump(summary))
    print("Authored P03 pair", len(summary["baseline"]["points"]), "tracks")
    for row in summary["candidates"] + summary["controls"]:
        print(
            row.get("angle", row["id"]),
            row["registered"],
            row["reason"],
            row["new"],
            row["extended"],
            row["diagnostic"],
        )


if __name__ == "__main__":
    main()
