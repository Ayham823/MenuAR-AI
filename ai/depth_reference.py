"""Score the shape of a food model against an overhead depth image.

The model is moved onto the depth image with points on the flat sheet beside the plate only, so
the food never helps its own score. Heights are then compared pixel by pixel inside the food.
The size of the model comes from the depth image and is not a result of the reconstruction.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ai.surface import View, _raster_ids, triangulate

VERSION = "depth-reference-v1"


@dataclass(frozen=True)
class Reference:
    """Overhead image (RGB), depth in metres (0 = none), camera matrix, sheet and food masks."""

    image: np.ndarray
    depth: np.ndarray
    K: np.ndarray
    sheet: np.ndarray
    food: np.ndarray


def rays(K: np.ndarray, uv: np.ndarray) -> np.ndarray:
    return np.c_[uv, np.ones(len(uv))] @ np.linalg.inv(K).T


def sheet_plane(ref: Reference) -> tuple[np.ndarray, float, float]:
    """``(normal towards the camera, offset, residual in metres)`` with ``normal @ x = offset``."""
    use = ref.sheet & (ref.depth > 0)
    v, u = np.nonzero(use)
    points = rays(ref.K, np.c_[u, v].astype(float)) * ref.depth[use][:, None]
    keep = np.ones(len(points), bool)
    for _ in range(5):
        centre = points[keep].mean(axis=0)
        normal = np.linalg.svd(points[keep] - centre, full_matrices=False)[2][2]
        error = (points - centre) @ normal
        keep = np.abs(error) <= 3 * error[keep].std() + 1e-12
    if normal[2] > 0:
        normal = -normal
    return normal, float(normal @ centre), float(error[keep].std())


def similarity(source: np.ndarray, target: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Least squares ``target = s R source + t`` (Umeyama, 1991)."""
    a, b = source.mean(axis=0), target.mean(axis=0)
    u, d, vt = np.linalg.svd((target - b).T @ (source - a) / len(source))
    sign = np.array([1, 1, np.sign(np.linalg.det(u) * np.linalg.det(vt))])
    R = (u * sign) @ vt
    s = float((d * sign).sum() / ((source - a) ** 2).sum(axis=1).mean())
    return s, R, b - s * R @ a


def robust_similarity(source, target, limit: float, seed: int = 0, rounds: int = 2000):
    """``(s, R, t, inliers)`` or None. ``limit`` is in target units."""
    if len(source) < 6:
        return None
    rng = np.random.default_rng(seed)
    best = np.zeros(len(source), bool)
    for _ in range(rounds):
        pick = rng.choice(len(source), 3, replace=False)
        area = np.linalg.norm(np.cross(*(target[pick[1:]] - target[pick[0]])))
        if area < (10 * limit) ** 2:
            continue
        s, R, t = similarity(source[pick], target[pick])
        fits = np.linalg.norm(s * source @ R.T + t - target, axis=1) < limit
        if fits.sum() > best.sum():
            best = fits
    if best.sum() < 6:
        return None
    for _ in range(5):
        s, R, t = similarity(source[best], target[best])
        best = np.linalg.norm(s * source @ R.T + t - target, axis=1) < limit
    return s, R, t, best


def shared_points(ref: Reference, views: list[View], ratio: float = 0.75, limit_px: float = 2.0):
    """Overhead features also seen in three or more views: ``(overhead pixels, model points)``."""
    import cv2

    sift = cv2.SIFT_create(4000)
    zoom = 2.0
    big = cv2.resize(ref.image, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_CUBIC)
    keys, words = sift.detectAndCompute(cv2.cvtColor(big, cv2.COLOR_RGB2GRAY), None)
    pixels = (np.array([k.pt for k in keys]) + 0.5) / zoom - 0.5
    seen: dict[int, list] = {}
    matcher = cv2.BFMatcher()
    for view in views:
        found, other = sift.detectAndCompute(cv2.cvtColor(view.image, cv2.COLOR_RGB2GRAY), None)
        pairs = [
            (a.queryIdx, a.trainIdx)
            for a, b in matcher.knnMatch(words, other, k=2)
            if a.distance < ratio * b.distance
        ]
        if len(pairs) < 8:
            continue
        here = np.array([found[j].pt for _, j in pairs])
        there = np.array([pixels[i] for i, _ in pairs])
        _, good = cv2.findFundamentalMat(there, here, cv2.FM_RANSAC, 2.0, 0.999)
        if good is None:
            continue
        for (i, _), at, ok in zip(pairs, here, good.ravel(), strict=True):
            if ok:
                seen.setdefault(i, []).append((view, at))
    uv, xyz = [], []
    for i, observations in seen.items():
        if len(observations) < 3:
            continue
        point = triangulate(observations)
        errors = [np.linalg.norm(v.project(point[None])[0][0] - at) for v, at in observations]
        if max(errors) < limit_px:
            uv.append(pixels[i])
            xyz.append(point)
    return np.array(uv).reshape(-1, 2), np.array(xyz).reshape(-1, 3)


def _inside(mask: np.ndarray, uv: np.ndarray) -> np.ndarray:
    at = np.rint(uv).astype(int)
    ok = (at >= 0).all(axis=1) & (at[:, 0] < mask.shape[1]) & (at[:, 1] < mask.shape[0])
    ok[ok] = mask[at[ok, 1], at[ok, 0]]
    return ok


def align(ref: Reference, uv: np.ndarray, xyz: np.ndarray, limit: float = 0.003):
    """Model to overhead camera from sheet points only, plus the misfit of food points."""
    normal, offset, noise = sheet_plane(ref)
    on_sheet = _inside(ref.sheet, uv)
    line = rays(ref.K, uv)
    target = line * (offset / (line @ normal))[:, None]
    fit = robust_similarity(xyz[on_sheet], target[on_sheet], limit)
    if fit is None:
        return None, {"sheet_points": int(on_sheet.sum())}
    s, R, t, inliers = fit
    moved = s * xyz @ R.T + t
    error = np.linalg.norm(moved - target, axis=1)[on_sheet][inliers]
    pixels = (moved @ ref.K.T)[:, :2] / moved[:, 2:]
    food = _inside(ref.food, uv)
    shift = np.linalg.norm(pixels - uv, axis=1)[food]
    report = {
        "sheet_points": int(on_sheet.sum()),
        "sheet_points_used": int(inliers.sum()),
        "sheet_error_mm": round(float(np.sqrt((error**2).mean()) * 1000), 2),
        "sheet_noise_mm": round(noise * 1000, 2),
        "food_points": int(food.sum()),
        "food_shift_px_median": round(float(np.median(shift)), 2) if food.any() else None,
    }
    return (s, R, t), report


def heights(ref: Reference, depth: np.ndarray) -> np.ndarray:
    """Height above the sheet in metres for every pixel; NaN where there is no depth."""
    normal, offset, _ = sheet_plane(ref)
    v, u = np.indices(depth.shape)
    points = rays(ref.K, np.c_[u.ravel(), v.ravel()].astype(float)) * depth.reshape(-1, 1)
    out = (points @ normal - offset).reshape(depth.shape)
    out[depth <= 0] = np.nan
    return out


def model_depth(ref: Reference, verts: np.ndarray, faces: np.ndarray, move) -> np.ndarray:
    """Exact depth of the front triangle at every pixel centre; 0 where the model is absent."""
    s, R, t = move
    camera = View("overhead", ref.image, ref.K, np.eye(3), np.zeros(3))
    moved = s * verts @ R.T + t
    uv, z = camera.project(moved)
    front = np.flatnonzero((z[faces] > 0).all(axis=1))
    order = front[np.argsort(-z[faces[front]].mean(axis=1))]
    ids = _raster_ids(uv[faces], order, ref.depth.shape)
    v, u = np.nonzero(ids >= 0)
    a, b, c = (moved[faces[ids[v, u], k]] for k in range(3))
    normal = np.cross(b - a, c - a)
    line = rays(ref.K, np.c_[u, v].astype(float))
    slope = (line * normal).sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        found = (a * normal).sum(axis=1) / slope
    # Triangles seen edge-on give no stable crossing, so keep the value inside the triangle.
    corners = np.stack([a[:, 2], b[:, 2], c[:, 2]])
    found = np.where(np.isfinite(found), found, corners.mean(axis=0))
    depth = np.zeros(ref.depth.shape)
    depth[v, u] = np.clip(found, corners.min(axis=0), corners.max(axis=0))
    return depth


def score(ref: Reference, depth: np.ndarray) -> dict:
    """Height errors inside the food, beside a flat slab of the food's own median height."""
    truth, model = heights(ref, ref.depth), heights(ref, depth)
    region = ref.food & np.isfinite(truth)
    both = region & np.isfinite(model)
    if both.sum() < 100:
        return {"coverage": round(float(both.sum() / max(region.sum(), 1)), 4)}
    error = (model - truth)[both] * 1000
    flat = np.abs(truth[both] - np.median(truth[region])) * 1000
    # A pixel covers more area where the surface is farther from the camera.
    area = 1 / (ref.K[0, 0] * ref.K[1, 1])
    volume = [float((h * d**2 * area)[both].sum() * 1e6) for h, d in
              ((truth, ref.depth), (model, depth))]  # fmt: skip
    varies = min(truth[both].std(), model[both].std()) > 1e-6
    return {
        "coverage": round(float(both.sum() / region.sum()), 4),
        "median_error_mm": round(float(np.median(np.abs(error))), 2),
        "p90_error_mm": round(float(np.percentile(np.abs(error), 90)), 2),
        "bias_mm": round(float(np.median(error)), 2),
        "flat_slab_median_error_mm": round(float(np.median(flat)), 2),
        "height_correlation": round(float(np.corrcoef(truth[both], model[both])[0, 1]), 3)
        if varies
        else None,
        "reference_height_mm": [
            round(float(h) * 1000, 1) for h in np.percentile(truth[region], (10, 50, 90))
        ],
        "volume_above_sheet_ml": {"reference": round(volume[0], 1), "model": round(volume[1], 1)},
    }
