"""Does a finished model hold the food that the photos show? (``geometry-check-v3``)

    python -m ai.geometry_check <run folder> <engine>

Exit code 0: passed, 2: failed, 3: could not be decided. The result goes to
``<run folder>/<engine>/geometry-check.json``.

A written GLB proves nothing: ``colmap-surface-v2`` once returned 21,816 triangles of tablecloth
around an empty middle. This check cuts the food out of the photos on its own, builds the coarse
volume that all outlines allow, and compares the model with both. A pass means that none of the
known defects was found. It is no accuracy figure, and a person still has to look.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

FORMAT = "menuar.geometry-check.v1"
VERSION = "geometry-check-v3"
CODES = {"passed": 0, "failed": 2, "unverified": 3}
# the first reason that applies is the main one
ORDER = (
    "invalid_mesh",
    "insufficient_camera_registration",
    "insufficient_view_coverage",
    "background_only",
    "no_food_geometry",
    "insufficient_food_coverage",
    "excessive_background",
    "inconsistent_silhouettes",
    "food_masks_unavailable",
    "cameras_weakly_linked",
    "cameras_unavailable",
    "check_error",
)
OUTLINE_ENGINES = ("outline-hull", "plate-orbit")


@dataclass(frozen=True)
class Limits:
    """Chosen on the runs listed in evaluation/product/GEOMETRY-CHECK.md, not on ground truth."""

    views: int = 12  # photos that are cut out and compared
    voxels: int = 72
    min_faces: int = 200
    max_degenerate: float = 0.2
    min_views: int = 4
    min_registered: float = 0.5
    max_reprojection_px: float = 3.0
    max_side_gap: float = 120.0  # degrees around the food that no linked photo looks from
    warn_side_gap: float = 60.0
    outline_fit: float = 0.65  # an outline that overlaps the common volume less is dropped
    reference_iou: float = 0.7  # outlines must agree with each other before they judge a model
    contrast_iou: float = 0.9  # stricter for the second cutter, which only suits light plates
    absent: float = 0.15  # covering less of the food than this counts as no food
    min_outline_cover: float = 0.75
    min_surface_cover: float = 0.6
    min_low_cover: float = 0.9  # the same share in the quarter of photos that show the worst side
    table_depth: float = 0.2  # table under the model, up to this share of its height, is no food
    near: float = 0.12  # "at the food surface", as a share of the food's width
    only_background: float = 0.8
    max_background: float = 0.45
    min_iou: float = 0.5
    warn_iou: float = 0.8
    warn_floating: float = 0.05
    warn_colour_db: float = 15.0
    warn_invented: float = 0.25


@dataclass
class Camera:
    name: str
    image: np.ndarray
    K: np.ndarray
    R: np.ndarray
    t: np.ndarray

    def project(self, points):
        cam = points @ self.R.T + self.t
        with np.errstate(divide="ignore", invalid="ignore"):
            uv = (cam @ self.K.T)[:, :2] / cam[:, 2:]
        return uv, cam[:, 2]

    @property
    def centre(self):
        return -self.R.T @ self.t


def load_trace(path: Path) -> tuple[list[Camera], np.ndarray]:
    with np.load(path, allow_pickle=False) as data:
        cameras = []
        for i, name in enumerate(data["names"]):
            matrix = data[f"camera{i}"]
            cameras.append(
                Camera(
                    str(name), data[f"image{i}"], matrix[:, :3], matrix[:, 3:6], matrix[:, 6].copy()
                )
            )
        return cameras, data["display_to_world"]


def cut_out(images: list[np.ndarray]) -> list[np.ndarray]:
    from ai import food_cut

    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        return list(pool.map(food_cut.cut, images))


def plate_contrast(images: list[np.ndarray]) -> list[np.ndarray]:
    """Coloured food on a light neutral plate, where the box cutter often keeps the plate."""
    from ai import plate_orbit

    return [plate_orbit.masks(image, plate_orbit.Options())[1] > 0 for image in images]


def spread(cameras: list[Camera], count: int) -> list[int]:
    """Cameras that look from the most different places."""
    if len(cameras) <= count:
        return list(range(len(cameras)))
    centres = np.array([c.centre for c in cameras])
    chosen = [0]
    away = np.linalg.norm(centres - centres[0], axis=1)
    while len(chosen) < count:
        chosen.append(int(away.argmax()))
        away = np.minimum(away, np.linalg.norm(centres - centres[chosen[-1]], axis=1))
    return sorted(chosen)


def silhouette(camera: Camera, verts: np.ndarray, faces: np.ndarray) -> np.ndarray:
    import cv2

    uv, z = camera.project(verts)
    canvas = np.zeros(camera.image.shape[:2], np.uint8)
    corners = uv[faces[(z[faces] > 0).all(axis=1)]]
    h, w = canvas.shape
    seen = (corners.max(axis=1) >= 0).all(axis=1) & (corners.min(axis=1) <= [w, h]).all(axis=1)
    for triangle in np.round(np.clip(corners[seen], -4 * w, 4 * w) * 16).astype(np.int32):
        cv2.fillConvexPoly(canvas, triangle, 1, cv2.LINE_8, 4)
    return canvas > 0


# ---------------------------------------------------------------- the food, from the photos alone


def aim(cameras, masks) -> tuple[np.ndarray, float] | None:
    """Middle and radius of the food: where the rays through the outlines' centres meet."""
    rays, starts, widths = [], [], []
    for camera, mask in zip(cameras, masks, strict=True):
        rows, cols = np.nonzero(mask)
        middle = [(cols.min() + cols.max()) / 2, (rows.min() + rows.max()) / 2, 1]
        ray = camera.R.T @ np.linalg.solve(camera.K, middle)
        rays.append(ray / np.linalg.norm(ray))
        starts.append(camera.centre)
        widths.append(np.hypot(np.ptp(cols), np.ptp(rows)) / 2 / camera.K[0, 0])
    rays, starts = np.array(rays), np.array(starts)
    weight = np.ones(len(rays))
    for _ in range(10):  # one wrong outline must not move the middle
        across = np.eye(3) - rays[:, :, None] * rays[:, None, :]
        A = (weight[:, None, None] * across).sum(axis=0)
        if np.linalg.cond(A) > 1e6:
            return None
        middle = np.linalg.solve(
            A, (weight[:, None] * np.einsum("nij,nj->ni", across, starts)).sum(0)
        )
        miss = np.linalg.norm(np.einsum("nij,nj->ni", across, middle - starts), axis=1)
        weight = 1 / np.maximum(miss, 1e-3 * np.linalg.norm(middle - starts, axis=1))
    depth = np.einsum("ij,ij->i", middle - starts, rays)
    if np.median(depth) <= 0:
        return None
    return middle, float(np.median(np.abs(depth) * widths))


def side_gap(cameras: list[Camera], middle: np.ndarray) -> float:
    """Widest angle around the food, in degrees, that no camera stands in.

    From one side alone every outline fits a model that is stretched along the unseen direction,
    so no comparison with the photos can find that defect.
    """
    across = np.array([c.R[0] for c in cameras])
    down = np.array([c.R[1] for c in cameras])
    # photos are held level: "up" is square to their horizontal axes
    up = np.linalg.eigh(across.T @ across - 0.1 * down.T @ down)[1][:, 0]
    away = np.array([c.centre for c in cameras]) - middle
    flat = away - (away @ up)[:, None] * up
    flat = flat[np.linalg.norm(flat, axis=1) > 0.17 * np.linalg.norm(away, axis=1)]
    if len(flat) < 2:  # photos from straight above show no side at all
        return 360.0
    first = flat[0] / np.linalg.norm(flat[0])
    turn = np.sort(np.degrees(np.arctan2(flat @ np.cross(up, first), flat @ first)) % 360)
    return float(np.diff(np.append(turn, turn[0] + 360)).max())


def food_volume(cameras, masks, limits: Limits) -> dict | None:
    """Coarse volume that all outlines but one allow, and how well it explains each outline."""
    from scipy.ndimage import binary_erosion

    found = aim(cameras, masks)
    if found is None:
        return None
    middle, radius = found
    side = np.linspace(-1.5 * radius, 1.5 * radius, limits.voxels)
    grid = np.stack(np.meshgrid(side, side, side, indexing="ij"), -1).reshape(-1, 3) + middle
    missed, hits = np.zeros(len(grid), int), []
    for camera, mask in zip(cameras, masks, strict=True):
        uv, z = camera.project(grid)
        col, row = np.rint(np.nan_to_num(uv, nan=-1, posinf=-1, neginf=-1)).astype(int).T
        ok = (z > 0) & (col >= 0) & (row >= 0) & (col < mask.shape[1]) & (row < mask.shape[0])
        inside = np.zeros(len(grid), bool)
        inside[ok] = mask[row[ok], col[ok]]
        missed += ~inside
        hits.append((col, row, ok))
    solid = missed <= (1 if len(cameras) >= 8 else 0)
    if solid.sum() < 50:
        return None
    import cv2

    agreement = []
    for (col, row, ok), camera, mask in zip(hits, cameras, masks, strict=True):
        drawn = np.zeros(mask.shape, np.uint8)
        use = solid & ok
        drawn[row[use], col[use]] = 1
        gap = camera.K[0, 0] * (side[1] - side[0]) / np.linalg.norm(camera.centre - middle)
        kernel = np.ones((int(np.ceil(gap * 1.8)) | 1,) * 2, np.uint8)
        drawn = cv2.morphologyEx(drawn, cv2.MORPH_CLOSE, kernel) > 0
        agreement.append(float((drawn & mask).sum() / max(1, (drawn | mask).sum())))
    shape = (limits.voxels,) * 3
    skin = solid & ~binary_erosion(solid.reshape(shape)).reshape(-1)
    points = grid[skin]
    # only the skin that cameras can look at; the volume below the food is a guess of the outlines
    towards = np.mean([c.centre for c in cameras], axis=0) - middle
    towards /= np.linalg.norm(towards)
    height = (points - middle) @ towards
    low, high = np.percentile(height, [0, 100])
    return {
        "skin": points[height > low + 0.3 * (high - low)],
        "middle": middle,
        "width": 2 * radius,
        "agreement": float(np.median(agreement)),
        "fits": agreement,
    }


# ---------------------------------------------------------------- the model


def reference(cameras, masks, limits: Limits) -> tuple[list[int], dict | None]:
    """The food volume from the outlines that fit together, and which photos those are.

    The cutter sometimes keeps a whole plate or only half a bun. Such an outline must not decide
    about a model, so it is dropped while at least half of the photos and four stay.
    """
    share = [m.mean() for m in masks]
    masks = [m if 0.002 < part < 0.8 else None for m, part in zip(masks, share, strict=True)]
    use = [i for i, mask in enumerate(masks) if mask is not None]
    if len(use) < max(limits.min_views, len(cameras) / 2):
        return use, None
    while True:
        food = food_volume([cameras[i] for i in use], [masks[i] for i in use], limits)
        if food is None:
            return use, None
        keep = [i for i, fit in zip(use, food["fits"], strict=True) if fit >= limits.outline_fit]
        if len(keep) == len(use):
            return use, food
        if len(use) - 1 < max(limits.min_views, len(cameras) / 2):
            return use, food
        worst = use[int(np.argmin(food["fits"]))]  # one at a time: the rest then fit better
        use = [i for i in use if i != worst]


def repaired(cameras, masks) -> list[np.ndarray]:
    """The outlines after a second look, or as they were if the photos do not agree enough.

    Without it, a part that the cutter misses in a few photos is missing in the engine's model and
    in the outlines that judge it, and nobody notices.
    """
    from ai.outline_hull_v2 import Failed, Options, second_look

    try:
        return second_look(cameras, masks, Options())[0]
    except Failed:
        return masks


def mesh_facts(verts, faces, limits: Limits) -> dict:
    if (
        not len(faces)
        or not np.isfinite(verts).all()
        or faces.min() < 0
        or faces.max() >= len(verts)
    ):
        return {"triangles": int(len(faces)), "valid": False}
    corner = verts[faces].astype(np.float64)
    area = (
        np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1)
        / 2
    )
    used = verts[np.unique(faces)].astype(float)
    axes = np.linalg.svd(used - used.mean(axis=0), full_matrices=False)[2]
    extent = np.ptp(used @ axes.T, axis=0)
    degenerate = float((area <= 1e-12 * max(extent.max(), 1e-12) ** 2).mean())
    return {
        "triangles": int(len(faces)),
        "degenerate_share": round(degenerate, 4),
        "flatness": round(float(extent.min() / max(extent.max(), 1e-12)), 4),
        "valid": len(faces) >= limits.min_faces
        and degenerate <= limits.max_degenerate
        and area.sum() > 0,
    }


def parts(verts, faces, middle, reach: float) -> dict:
    """Connected parts, and the share of the area in parts whose centre lies away from the food."""
    from ai.surface import components

    _, weld = np.unique(np.round(verts / reach, 5), axis=0, return_inverse=True)
    joined = weld.ravel()[faces]
    count = int(joined.max()) + 1
    label = components(np.empty((count, 3)), joined)[joined[:, 0]]
    corner = verts[faces]
    area = np.linalg.norm(
        np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1
    )
    label = np.unique(label, return_inverse=True)[1]
    size = np.bincount(label, weights=area)
    centre = (
        np.stack(
            [np.bincount(label, weights=area * corner.mean(axis=1)[:, k]) for k in range(3)], 1
        )
        / np.maximum(size, 1e-30)[:, None]
    )
    away = np.linalg.norm(centre - middle, axis=1) > reach
    main = size.argmax()
    loose = np.arange(len(size)) != main
    return {
        "components": int((size > 0.001 * size.sum()).sum()),
        "largest_component_share": round(float(size[main] / size.sum()), 4),
        "floating_share": round(float(size[away & loose].sum() / size.sum()), 4),
    }


def table_below(camera: Camera, mask, drawn, verts, up, depth: float) -> np.ndarray:
    """Pixels of the food outline that show the table right under the model.

    The cutter sometimes takes a strip of table along with the food. An engine that leaves it out is
    right. Only pixels straight below the model count, no deeper than ``depth`` of the model's height,
    and only if they have the colours around the food and not those of the food itself.
    """
    import cv2

    from ai import food_cut

    nothing = np.zeros(mask.shape, bool)
    height = verts @ up
    base = verts - (height - height.min())[:, None] * up
    uv, z = camera.project(np.vstack([base, base - depth * np.ptp(height) * up]))
    reach = float(mask.sum()) ** 0.5
    if (z <= 0).any() or not reach:
        return nothing
    under = nothing.astype(np.uint8)
    cv2.fillConvexPoly(under, cv2.convexHull(np.rint(uv).astype(np.int32)), 1)
    near = cv2.dilate(mask.astype(np.uint8), food_cut._ellipse(0.08 * reach)) > 0
    around = (cv2.dilate(mask.astype(np.uint8), food_cut._ellipse(0.3 * reach)) > 0) & ~near
    core = (mask & drawn & (under == 0)).astype(np.uint8)
    core = cv2.erode(core, food_cut._ellipse(0.12 * reach), borderValue=0) > 0
    asked = (under > 0) & mask & ~drawn
    if min(around.sum(), core.sum()) < 50 or not asked.any():
        return nothing
    lab = food_cut._weighted_lab(cv2.cvtColor(camera.image, cv2.COLOR_RGB2BGR)).astype(np.float32)
    rng = np.random.default_rng(0)
    table, food = (rng.choice(lab[part], 2000) for part in (around, core))

    def like_table(colours):
        near_table, near_food = (
            np.linalg.norm(colours[:, None] - centres[None], axis=2).min(1) for centres in kinds
        )
        return near_table < near_food

    kinds = food_cut._kmeans(table, 4, 2)[1], food_cut._kmeans(food, 10, 2)[1]
    if like_table(food).mean() > 0.25:  # food and table look alike, so colour proves nothing
        return nothing
    nothing[asked] = like_table(lab[asked])
    return nothing


def compare(
    verts: np.ndarray,
    faces: np.ndarray,
    cameras: list[Camera],
    *,
    facts: dict | None = None,
    engine: str = "",
    limits: Limits = Limits(),
    colour: tuple | None = None,
    up: np.ndarray | None = None,
    segment: tuple[Callable, ...] = (cut_out, plate_contrast),
) -> dict:
    """Judge a mesh in the cameras' own space. ``colour`` is an optional ``(uvs, texture)``.

    ``up`` points away from the table. Without it every pixel of the food outlines counts as food.
    """
    import cv2

    facts = dict(facts or {})
    metrics: dict = {
        "input_images": facts.get("input_images"),
        "registered_cameras": facts.get("registered"),
        "sparse_points": facts.get("sparse_points"),
        "foreground_points": facts.get("foreground_points"),
        "reprojection_px": facts.get("reprojection_px"),
        "food_cutter": None,
        "food_masks_used": None,
        "outlines_agreement": None,
        "side_gap_degrees": None,
        "food_coverage": None,
        "food_coverage_low": None,
        "table_under_food": None,
        "food_surface_coverage": None,
        "background_share": None,
        "silhouette_iou_median": None,
        "silhouette_iou_lowest": None,
        "components": None,
        "floating_share": None,
        "texture_psnr_db": None,
        "invented_wall_share": facts.get("invented_wall_share"),
    }
    checks, reasons, warnings = [], [], []

    def check(ident, good, value, limit, reason=None, warning=None):
        # "failed" always means that the model is refused; a mere warning says "warning"
        bad = "warning" if warning else "failed"
        state = "unknown" if good is None else "passed" if good else bad
        checks.append({"id": ident, "status": state, "value": value, "limit": limit})
        if state == "failed" and reason:
            reasons.append(reason)
        if state == "warning":
            warnings.append(warning)

    def done(undecided=None):
        failed = bool(reasons)
        if undecided:
            reasons.append(undecided)
        status = "failed" if failed else "unverified" if undecided else "passed"
        ordered = sorted(set(reasons), key=ORDER.index)
        return {
            "format": FORMAT,
            "checker": VERSION,
            "status": status,
            "reason": ordered[0] if ordered else None,
            "reasons": ordered,
            "warnings": sorted(set(warnings)),
            "checks": checks,
            "metrics": metrics,
            "limits": asdict(limits),
        }

    mesh = mesh_facts(verts, faces, limits)
    valid = mesh.pop("valid")
    metrics.update(mesh)
    check("mesh_valid", valid, mesh["triangles"], limits.min_faces, "invalid_mesh")
    registered, given = facts.get("registered"), facts.get("input_images")
    if not engine.startswith("plate-orbit"):  # that engine assumes its cameras, it links none
        known = registered is not None and bool(given)
        check(
            "camera_registration",
            registered >= limits.min_views and registered >= limits.min_registered * given
            if known
            else None,
            registered,
            max(limits.min_views, int(np.ceil(limits.min_registered * given))) if known else None,
            "insufficient_camera_registration",
        )
        error = facts.get("reprojection_px")
        check(
            "reprojection_error",
            None if error is None else error <= limits.max_reprojection_px,
            error,
            limits.max_reprojection_px,
            "insufficient_camera_registration",
        )
    else:
        warnings.append("cameras_assumed")
    if not valid:
        return done()
    if len(cameras) < limits.min_views:
        return done("cameras_unavailable")

    everyone = cameras
    cameras = [cameras[i] for i in spread(cameras, limits.views)]
    images = [c.image for c in cameras]
    kept, food, masks, best = [], None, [], 0.0
    for number, cutter in enumerate(segment):
        cut = cutter(images)
        if not number:
            cut = repaired(cameras, cut)
        use, volume = reference(cameras, cut, limits)
        if volume is None:
            continue
        agreement, score = volume["agreement"], sum(volume["fits"])
        metrics["outlines_agreement"] = max(
            round(agreement, 4), metrics["outlines_agreement"] or 0.0
        )
        sound = agreement >= limits.reference_iou
        if number:  # the later cutters suit special scenes only, so nothing may contradict them
            sound = agreement >= limits.contrast_iou and len(use) == len(cameras)
        if sound and score > best:
            kept, food, masks, best = use, volume, cut, score
            metrics["food_cutter"] = cutter.__name__
    metrics["food_masks_used"] = len(kept)
    if food is None:  # the photos cannot judge the model, which is no fault of the model
        check("outlines_agree", None, metrics["outlines_agreement"], limits.reference_iou)
        return done("food_masks_unavailable")
    cameras, masks = [cameras[i] for i in kept], [masks[i] for i in kept]
    metrics["outlines_agreement"] = round(food["agreement"], 4)
    check("outlines_agree", True, metrics["outlines_agreement"], limits.reference_iou)
    gap = round(side_gap(everyone, food["middle"]), 1)
    metrics["side_gap_degrees"] = gap
    check(
        "all_sides_photographed",
        gap <= limits.max_side_gap,
        gap,
        limits.max_side_gap,
        "insufficient_view_coverage",
    )
    if limits.warn_side_gap < gap <= limits.max_side_gap:
        warnings.append("one_side_barely_photographed")

    cover, outside, overlap, shapes = [], [], [], []
    for camera, mask in zip(cameras, masks, strict=True):
        drawn = silhouette(camera, verts, faces)
        edge = max(3, int(0.03 * np.sqrt(mask.sum()))) | 1
        wide = cv2.dilate(mask.astype(np.uint8), np.ones((edge, edge), np.uint8)) > 0
        cover.append(float((drawn & mask).sum() / mask.sum()))
        outside.append(float((drawn & ~wide).sum() / max(1, drawn.sum())))
        overlap.append(float((drawn & mask).sum() / (drawn | mask).sum()))
        shapes.append(drawn)
    from scipy.spatial import cKDTree

    from ai.geometry_score import sample

    dense, _ = sample(verts, faces, 60_000)
    gap = cKDTree(dense).query(food["skin"])[0]
    surface = float((gap <= limits.near * food["width"]).mean())
    coverage, background = float(np.median(cover)), float(np.median(outside))
    low_cover = float(np.percentile(cover, 25))
    if up is not None and low_cover < limits.min_low_cover:
        table = [
            table_below(*seen, verts[np.unique(faces)], up, limits.table_depth)
            for seen in zip(cameras, masks, shapes, strict=True)
        ]
        shares = [t.sum() / m.sum() for t, m in zip(table, masks, strict=True)]
        metrics["table_under_food"] = round(float(np.median(shares)), 4)
        whole = [c / max(1 - s, 1e-9) for c, s in zip(cover, shares, strict=True)]
        low_cover = float(np.percentile(whole, 25))
    metrics.update(
        food_coverage=round(coverage, 4),
        food_coverage_low=round(low_cover, 4),
        food_surface_coverage=round(surface, 4),
        background_share=round(background, 4),
        silhouette_iou_median=round(float(np.median(overlap)), 4),
        silhouette_iou_lowest=round(min(overlap), 4),
        **parts(verts, faces, food["middle"], 0.75 * food["width"]),
    )
    absent = coverage < limits.absent or surface < limits.absent
    check(
        "food_present",
        not absent,
        round(min(coverage, surface), 4),
        limits.absent,
        "no_food_geometry",
    )
    if absent and background >= limits.only_background:
        reasons.append("background_only")
    enough = coverage >= limits.min_outline_cover and surface >= limits.min_surface_cover
    check(
        "food_coverage",
        enough,
        [metrics["food_coverage"], metrics["food_surface_coverage"]],
        [limits.min_outline_cover, limits.min_surface_cover],
        None if absent else "insufficient_food_coverage",
    )
    check(
        "whole_food",
        low_cover >= limits.min_low_cover,
        metrics["food_coverage_low"],
        limits.min_low_cover,
        None if absent else "insufficient_food_coverage",
    )
    check(
        "background",
        background <= limits.max_background,
        metrics["background_share"],
        limits.max_background,
        "excessive_background",
    )
    iou = metrics["silhouette_iou_median"]
    check("silhouettes", iou >= limits.min_iou, iou, limits.min_iou, "inconsistent_silhouettes")
    if limits.min_iou <= iou < limits.warn_iou:
        warnings.append("loose_silhouettes")
    floating = metrics["floating_share"]
    check(
        "floating_parts",
        floating <= limits.warn_floating,
        floating,
        limits.warn_floating,
        None,
        "floating_fragments",
    )
    if colour is not None:
        from ai.surface import psnr, render_view

        rows = []
        for k in spread(cameras, 4):
            image, drawn = render_view(cameras[k], verts, faces, *colour)
            both = drawn & masks[k]
            if both.sum() > 50:
                rows.append(psnr(cameras[k].image, image, both))
        if rows:
            metrics["texture_psnr_db"] = round(float(np.median(rows)), 2)
        value = metrics["texture_psnr_db"]
        check(
            "texture",
            None if value is None else value >= limits.warn_colour_db,
            value,
            limits.warn_colour_db,
            None,
            "texture_differs_from_photos",
        )
    invented = facts.get("invented_wall_share")
    if invented is not None and invented > limits.warn_invented:
        warnings.append("invented_side_walls")
    if engine.startswith(OUTLINE_ENGINES):
        warnings += ["hollows_filled", "silhouettes_not_independent"]
    warnings += facts.get("warnings", [])
    if "photos_weakly_linked" in warnings:
        # seen on a real burger: 20 cameras, some turned by 40 degrees, and still every outline of
        # the round bun fitted. The outlines alone cannot vouch for such cameras.
        return done("cameras_weakly_linked")
    return done()


# ---------------------------------------------------------------- one finished run


def engine_facts(summary: dict, photos: int) -> dict:
    faces, walls = (
        summary.get("faces"),
        summary.get("texture", {}).get("unobserved_side_wall_faces"),
    )
    return {
        "input_images": photos,
        "registered": summary.get("registered"),
        "sparse_points": summary.get("sparse_points"),
        "foreground_points": summary.get("food_points"),
        "reprojection_px": summary.get("mean_reprojection_px"),
        "invented_wall_share": round(walls / faces, 4) if walls is not None and faces else None,
        "warnings": summary.get("estimated", []),
    }


def check_run(folder: Path, engine: str) -> dict:
    """Check one Playground or product run. Never raises for a bad model."""
    import cv2

    from ai.textured_ar import read_glb

    started = monotonic()
    output = folder / engine / "output"
    digest = None
    try:
        summary = json.loads((output / "summary.json").read_bytes())
        data = (output / summary["package"]["files"]["glb"]["name"]).read_bytes()
        digest = sha256(data).hexdigest()
        photos = sum(1 for p in (folder / "input").iterdir() if p.suffix == ".jpg")
        try:
            mesh = read_glb(data)
            verts, faces = mesh["positions"].astype(np.float64), mesh["faces"]
        except (ValueError, KeyError, IndexError):
            verts, faces, mesh = np.zeros((0, 3)), np.zeros((0, 3), int), None
        cameras, colour, up = [], None, None
        if (output / "trace.npz").is_file():
            cameras, matrix = load_trace(output / "trace.npz")
            verts = verts @ matrix[:3, :3].T + matrix[:3, 3]
            up = matrix[:3, 1] / np.linalg.norm(matrix[:3, 1])
        if mesh is not None:
            texture = cv2.imdecode(np.frombuffer(mesh["texture"], np.uint8), cv2.IMREAD_COLOR)
            if texture is not None:
                colour = mesh["uvs"], cv2.cvtColor(texture, cv2.COLOR_BGR2RGB)
        result = compare(
            verts,
            faces,
            cameras,
            facts=engine_facts(summary, photos),
            engine=engine,
            colour=colour,
            up=up,
        )
    except Exception as error:  # a checker that breaks must never let a model through
        result = {
            "format": FORMAT,
            "checker": VERSION,
            "status": "unverified",
            "reason": "check_error",
            "reasons": ["check_error"],
            "warnings": [],
            "checks": [],
            "metrics": {},
            "error": type(error).__name__,
        }
    return result | {
        "engine": engine,
        "glb_sha256": digest,
        "seconds": round(monotonic() - started, 1),
    }


def main(argv: list[str] | None = None) -> int:
    folder, engine = (argv or sys.argv[1:])[:2]
    result = check_run(Path(folder), engine)
    target = Path(folder) / engine / "geometry-check.json"
    draft = target.with_suffix(".tmp")
    draft.write_text(json.dumps(result, indent=1), "utf-8")
    os.replace(draft, target)
    print(
        json.dumps({k: result[k] for k in ("status", "reason", "reasons", "warnings", "seconds")})
    )
    return CODES[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
