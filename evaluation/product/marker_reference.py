"""Where the printed markers really lay in a recorded session, and reference camera poses.

    python -m evaluation.product.marker_reference <photos> <COLMAP model> <new JSON file>

The cameras come from the linked photos alone, so the sheet does not judge itself. Every marker
corner is triangulated with them. Comparing the corners with the printed layout gives the scale,
the shift between the two taped pages and how flat the paper lay. Nothing is written beside the
photos. Poses: sheet to camera in millimetres, ``x_cam = R @ x_sheet + t``, OpenCV camera axes, the
sheet frame of ``capture.sheet`` with the left page as the fixed one.
"""

from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

from capture import sheet

FORMAT = "menuar.marker-reference.v1"
MIN_VIEWS = 3
OFF_PX = 3.0  # a corner that lands further away in one photo is left out there


def triangulate(rays: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    """Point nearest to all rays, given as ``(centre, unit direction)``."""
    left, right = np.zeros((3, 3)), np.zeros(3)
    for centre, ray in rays:
        across = np.eye(3) - np.outer(ray, ray)
        left += across
        right += across @ centre
    return np.linalg.solve(left, right)


def similarity(source: np.ndarray, target: np.ndarray):
    """``scale, R, t`` with ``target = scale * R @ source + t``."""
    a, b = source - source.mean(0), target - target.mean(0)
    u, s, vt = np.linalg.svd(b.T @ a / len(a))
    flip = np.diag([1, 1, np.sign(np.linalg.det(u @ vt))])
    turn = u @ flip @ vt
    scale = float((s * np.diag(flip)).sum() / (a**2).sum(1).mean())
    return scale, turn, target.mean(0) - scale * turn @ source.mean(0)


def robust(source, target, off: float):
    """The similarity that most markers agree on. Source and target come four corners a marker."""
    best, use = None, np.ones(len(source), bool)
    rng, many = np.random.default_rng(0), len(source) // 4
    for _ in range(200):
        some = rng.choice(many, min(3, many), replace=False)
        rows = (some[:, None] * 4 + np.arange(4)).ravel()
        scale, turn, shift = similarity(source[rows], target[rows])
        far = np.linalg.norm(scale * source @ turn.T + shift - target, axis=1).reshape(-1, 4)
        good = np.repeat(far.max(1) < off, 4)
        if best is None or good.sum() > best:
            best, use = good.sum(), good
    return (*similarity(source[use], target[use]), use)


def raw_markers(gray: np.ndarray) -> dict[int, np.ndarray]:
    """All markers of the sheet read in one photo, wherever they lie."""
    from ai.surface import marker_detector

    quads, ids, _ = marker_detector(sheet.DICTIONARY).detectMarkers(gray)
    found = {}
    for marker, quad in zip([] if ids is None else ids.ravel().tolist(), quads, strict=False):
        if marker in found:
            found[marker] = None
        elif marker in sheet.CENTRES or marker == sheet.CHECK_ID:
            found[marker] = quad.reshape(4, 2).astype(float)
    return {m: q for m, q in found.items() if q is not None}


def corners_3d(model, seen: dict[str, dict]) -> tuple[dict, dict]:
    """Marker corners in the model's space, and how far they land from the detections."""
    cameras = {i.name: i for i in model.images.values() if i.has_pose}
    points, errors = {}, {}
    for marker in sorted({m for found in seen.values() for m in found}):
        quad, off_all = [], []
        for corner in range(4):
            looks = []
            for name, found in seen.items():
                if marker in found and name in cameras:
                    image = cameras[name]
                    camera, pose = model.cameras[image.camera_id], image.cam_from_world()
                    ray = np.append(camera.cam_from_img(found[marker][corner]), 1.0)
                    ray = pose.rotation.matrix().T @ ray
                    looks.append((image, camera, found[marker][corner], ray / np.linalg.norm(ray)))
            while len(looks) >= MIN_VIEWS:
                point = triangulate([(i.projection_center(), r) for i, _, _, r in looks])
                off = [
                    np.linalg.norm(c.img_from_cam(i.cam_from_world() * point) - p)
                    for i, c, p, _ in looks
                ]
                if max(off) <= OFF_PX:
                    break
                looks.pop(int(np.argmax(off)))
            if len(looks) < MIN_VIEWS:
                break
            quad.append(point)
            off_all += off
        if len(quad) == 4:
            points[marker], errors[marker] = np.array(quad), float(np.median(off_all))
    return points, errors


def reference(photos: Path, model) -> dict:
    import cv2

    files = sorted(photos.glob("*.jpg"))
    seen = {p.name: raw_markers(cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)) for p in files}
    points, errors = corners_3d(model, seen)
    pages = {
        "left": [m for m in points if m in sheet.CENTRES and sheet.CENTRES[m][0] < 0],
        "right": [m for m in points if m in sheet.CENTRES and sheet.CENTRES[m][0] > 0],
    }
    result = {
        "format": FORMAT,
        "sheet": sheet.VERSION,
        "pose": "sheet to camera, mm, x_cam = R @ x_sheet + t, OpenCV camera axes",
        "photos": len(files),
        "linked_photos": sum(i.has_pose for i in model.images.values()),
        "photos_with_six_markers": sum(
            sum(m in sheet.CENTRES for m in f) >= sheet.MIN_MARKERS for f in seen.values()
        ),
        "size_card_photos": sum(sheet.CHECK_ID in f for f in seen.values()),
        "markers_located": len(points),
        "pages": {},
    }
    fits = {}
    for page, ids in pages.items():
        if len(ids) < 3:
            continue
        flat = np.concatenate([np.c_[sheet.corners(m), np.zeros(4)] for m in ids])
        space = np.concatenate([points[m] for m in ids])
        # from the model's space to the sheet, so that distances come out in millimetres
        scale, turn, shift, use = robust(space, flat, 6.0)
        left = scale * space @ turn.T + shift - flat
        size = np.concatenate(
            [np.linalg.norm(np.roll(points[m], -1, 0) - points[m], axis=1) for m in ids]
        )
        fits[page] = scale, turn, shift
        result["pages"][page] = {
            "markers": len(ids),
            "markers_that_fit": int(use.sum() // 4),
            "mm_per_unit": round(scale, 3),
            "in_plane_error_mm_median": round(float(np.median(np.hypot(*left[:, :2].T))), 2),
            "in_plane_error_mm_max": round(float(np.hypot(*left[:, :2].T).max()), 2),
            "out_of_plane_mm_lowest": round(float(left[:, 2].min()), 2),
            "out_of_plane_mm_highest": round(float(left[:, 2].max()), 2),
            "side_mm_median": round(float(np.median(size) * scale), 3),
        }
    result["corner_error_px_median"] = (
        round(float(np.median(list(errors.values()))), 2) if errors else None
    )
    if len(fits) == 2:
        (ls, lR, lt), (rs, rR, rt) = fits["left"], fits["right"]
        # right page to the model's space, then to the left page
        turn = lR @ rR.T
        shift = ls * lR @ (-(rR.T @ rt) / rs) + lt
        middle = np.array([105.0, 0, 0])  # the middle of the right page
        moved = ls / rs * turn @ middle + shift - middle
        result["right_page_against_left"] = {
            "shift_mm": [round(float(v), 2) for v in moved],
            "turn_degrees": round(float(np.degrees(np.arctan2(turn[1, 0], turn[0, 0]))), 2),
            "tilt_degrees": round(float(np.degrees(np.arccos(np.clip(turn[2, 2], -1, 1)))), 2),
            "scale_ratio": round(ls / rs, 4),
        }
    base = fits.get("left") or fits.get("right")
    if base is None:
        return result | {"poses": {}, "reason": "too_few_markers_located"}
    scale, turn, shift = base
    result["frame_page"] = "left" if "left" in fits else "right"
    result["mm_per_unit"] = scale
    result["markers_mm"] = {
        str(m): np.round(scale * q @ turn.T + shift, 2).tolist() for m, q in points.items()
    }
    poses = {}
    for image in model.images.values():
        if not image.has_pose:
            continue
        world = image.cam_from_world()
        R = world.rotation.matrix() @ turn.T
        t = scale * np.asarray(world.translation) - R @ shift
        centre = -R.T @ t
        poses[image.name] = {
            "R": R.tolist(),
            "t_mm": t.tolist(),
            "azimuth_deg": round(float(np.degrees(np.arctan2(centre[1], centre[0])) % 360), 2),
            "elevation_deg": round(
                float(np.degrees(np.arctan2(centre[2], np.hypot(*centre[:2])))), 2
            ),
            "distance_mm": round(float(np.linalg.norm(centre)), 1),
            "markers_seen": sorted(m for m in seen[image.name] if m in sheet.CENTRES),
        }
    camera = next(iter(model.cameras.values()))
    result["camera"] = {
        "model": camera.model.name,
        "width": camera.width,
        "height": camera.height,
        "params": [float(v) for v in camera.params],
    }
    return result | {"poses": dict(sorted(poses.items()))}


def main(argv: list[str]) -> int:
    import pycolmap

    photos, model, target = map(Path, argv)
    if target.exists():
        raise SystemExit(f"refusing to replace {target}")
    found = reference(photos, pycolmap.Reconstruction(str(model)))
    found["photo_sha256"] = {
        p.name: sha256(p.read_bytes()).hexdigest() for p in sorted(photos.glob("*.jpg"))
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(found, indent=1) + "\n", "utf-8")
    brief = {k: v for k, v in found.items() if k not in ("poses", "markers_mm", "photo_sha256")}
    print(json.dumps(brief, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
