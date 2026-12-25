"""Closed food model from outlines: linked photos and a food mask for each one (``outline-hull-v1``).

Plane-sweep depth fails on a smooth bun. The outline does not: a point is food only if it falls
inside the food outline of the photos that look at it. The result is the outer hull, so real
hollows are filled in. Colour comes from the photos (``ai.surface.bake``). Photos named in
``held_out`` shape and colour nothing; they score the result. Their masks still help to label the
linked points as food or not.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from ai import surface
from ai.surface import View

VERSION = "outline-hull-v1"


@dataclass(frozen=True)
class Options:
    voxels: int = 160  # along the longest side
    misses: int = 3  # outlines that may miss a point (mask errors)
    in_frame: float = 0.5  # share of the photos that must have a point in frame
    margin: float = 0.35  # room around the linked food points, as a share of their size
    faces: int = 30_000
    texture_size: int = 2048
    texture_views: int = 40
    seed: int = 0


def load(photos: Path, masks: Path, model: Path) -> tuple[list[View], list[np.ndarray], dict]:
    """Undistorted photos and masks with their cameras, and the points on and off the food."""
    import cv2
    import pycolmap

    found = pycolmap.Reconstruction(str(model))
    views, outlines, by_image = [], [], {}
    images = sorted((found.images[i] for i in found.reg_image_ids()), key=lambda i: i.name)
    for image in images:
        camera = found.cameras[image.camera_id]
        if camera.model.name != "SIMPLE_RADIAL":
            raise ValueError("cameras must be SIMPLE_RADIAL")
        focal, cx, cy, radial = camera.params
        K = np.array([[focal, 0, cx - 0.5], [0, focal, cy - 0.5], [0, 0, 1.0]])
        photo = cv2.imread(str(photos / image.name), cv2.IMREAD_COLOR)
        mask = cv2.imread(str(masks / f"{image.name}.png"), cv2.IMREAD_GRAYSCALE)
        if photo is None or mask is None or photo.shape[:2] != mask.shape:
            raise ValueError(f"photo and mask do not match: {image.name}")
        by_image[image.image_id] = mask >= 128
        bend = np.array([radial, 0, 0, 0])
        photo = cv2.undistort(cv2.cvtColor(photo, cv2.COLOR_BGR2RGB), K, bend)
        outlines.append(cv2.undistort(mask, K, bend) >= 128)
        pose = np.asarray(image.cam_from_world().matrix())
        views.append(View(image.name, photo, K, pose[:, :3], pose[:, 3]))
    food, other = [], []
    for point in found.points3D.values():
        hits = []
        for element in point.track.elements:
            mask = by_image[element.image_id]
            x, y = found.images[element.image_id].points2D[element.point2D_idx].xy
            row, col = min(int(y), mask.shape[0] - 1), min(int(x), mask.shape[1] - 1)
            hits.append(mask[row, col])
        (food if np.mean(hits) >= 0.6 else other).append(point.xyz)
    return views, outlines, {"food": np.array(food), "other": np.array(other).reshape(-1, 3)}


def table_up(views: list[View], cloud: dict, seed: int) -> tuple[np.ndarray, float]:
    """Normal of the plane under the food, from the points around it; share of points on it."""
    centre = np.median(cloud["food"], axis=0)
    radius = np.percentile(np.linalg.norm(cloud["food"] - centre, axis=1), 90)
    near = cloud["other"][np.linalg.norm(cloud["other"] - centre, axis=1) < 4 * radius]
    if len(near) < 30:
        raise ValueError("too few points around the food to find the table")
    up, _, share = surface.fit_plane(near, 0.08 * radius, seed)
    towards = np.mean([v.centre for v in views], axis=0) - centre
    return (up if up @ towards > 0 else -up), share


def carve(views, outlines, low, high, options: Options) -> tuple[np.ndarray, np.ndarray, float]:
    """Signed distance to the hull on a grid: how far inside its worst allowed outline."""
    import cv2

    size = float((high - low).max() / options.voxels)
    dims = np.ceil((high - low) / size).astype(int) + 1
    grid = np.stack(np.meshgrid(*[np.arange(d) for d in dims], indexing="ij"), -1)
    points = (grid.reshape(-1, 3) * size + low).astype(np.float32)
    worst = np.full((options.misses + 1, len(points)), np.inf, np.float32)
    every, framed = np.arange(len(points)), np.zeros(len(points), np.int32)
    for view, food in zip(views, outlines, strict=True):
        inside = cv2.distanceTransform(food.astype(np.uint8), cv2.DIST_L2, 5)
        outside = cv2.distanceTransform((~food).astype(np.uint8), cv2.DIST_L2, 5)
        uv, z = view.project(points)
        h, w = food.shape
        ok = (z > 0) & (uv[:, 0] >= 0) & (uv[:, 0] <= w - 1) & (uv[:, 1] >= 0) & (uv[:, 1] <= h - 1)
        framed += ok
        at = np.where(ok[:, None], uv, 0).astype(np.float32)
        lines = [part.reshape(-1, 1024) for part in _padded(at)]
        signed = cv2.remap(inside - outside, *lines, cv2.INTER_LINEAR).reshape(-1)[: len(points)]
        signed = np.where(ok, signed * z / view.K[0, 0], np.inf).astype(np.float32)
        last = worst.argmax(axis=0)  # keep the smallest values, the largest of them decides
        worst[last, every] = np.minimum(worst[last, every], signed)
    value = worst.max(axis=0)
    known = np.isfinite(value) & (framed >= options.in_frame * len(views))
    return np.where(known, value, -size).reshape(dims), low, size


def _padded(uv: np.ndarray) -> list[np.ndarray]:
    room = -len(uv) % 1024
    return [np.pad(uv[:, axis], (0, room)).copy() for axis in (0, 1)]


def spread(views: list[View], centre: np.ndarray, count: int) -> list[int]:
    """Indices of ``count`` views that look from the most different directions."""
    rays = np.array([v.centre for v in views]) - centre
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    chosen, angle = [0], np.arccos(np.clip(rays @ rays[0], -1, 1))
    while len(chosen) < min(count, len(views)):
        chosen.append(int(angle.argmax()))
        angle = np.minimum(angle, np.arccos(np.clip(rays @ rays[chosen[-1]], -1, 1)))
    return sorted(chosen)


def build(views, outlines, cloud, options: Options = Options(), held_out=()) -> tuple[dict, dict]:
    """``(summary, mesh)``. The mesh is placed with the table at height 0 and Y up."""
    import cv2
    from skimage.measure import marching_cubes

    cv2.setRNGSeed(options.seed)
    used = [i for i in range(len(views)) if views[i].name not in set(held_out)]
    unseen = [i for i in range(len(views)) if i not in used]
    up, share = table_up(views, cloud, options.seed)
    axes = surface.frame(up)
    turned = [View(v.name, v.image, v.K, v.R @ axes.T, v.t) for v in views]
    food = cloud["food"] @ axes.T
    low, high = np.percentile(food, 1, axis=0), np.percentile(food, 99, axis=0)
    floor = float(low[1])
    room = options.margin * (high - low).max()
    low, high = low - room, high + room
    low[1] = floor
    field, origin, size = carve(
        [turned[i] for i in used], [outlines[i] for i in used], low, high, options
    )
    field = np.pad(field, 1, constant_values=-size)  # closed underneath, at the table
    if not (field > 0).any():
        return {"version": VERSION, "status": "failed", "reason": "outlines_do_not_agree"}, {}
    verts, faces, _, _ = marching_cubes(field, 0.0, allow_degenerate=False)
    verts, faces = (verts - 1) * size + origin, faces.astype(np.int64)
    verts, faces = surface.keep_main(verts, faces, 0.05)
    # signed distance grows inwards here, so the faces must be turned to look outwards
    corner = verts[faces]
    if np.einsum("ij,ij->", corner[:, 0], np.cross(corner[:, 1], corner[:, 2])) < 0:
        faces = faces[:, ::-1]
    verts = surface.taubin(verts, faces, iterations=8)
    verts, faces = surface.simplify(verts, faces, options.faces)
    vmap, faces, uvs = surface.unwrap(verts, faces)
    verts = verts[vmap]
    middle = verts.mean(axis=0)
    colour = [used[i] for i in spread([turned[i] for i in used], middle, options.texture_views)]
    cut = [_food_only(turned[i], outlines[i]) for i in colour]
    texture, coverage = surface.bake(cut, verts, faces, uvs, options.texture_size)
    summary = {
        "version": VERSION,
        "status": "succeeded",
        "options": asdict(options),
        "photos_used": len(used),
        "photos_held_out": len(unseen),
        "table_point_share": round(share, 3),
        "faces": int(len(faces)),
        "extent_units": [round(float(e), 4) for e in np.ptp(verts, axis=0)],
        "texture": coverage,
        "held_out": score(
            [turned[i] for i in unseen],
            [outlines[i] for i in unseen],
            verts,
            faces,
            uvs,
            texture,
        ),
        "point_depth": inside_by(verts, food),
    }
    placed = verts - [middle[0], floor, middle[2]]
    return summary, {"positions": placed, "faces": faces, "uvs": uvs, "texture": texture}


def _food_only(view: View, food: np.ndarray) -> View:
    """The photo with the background replaced by the nearest food colour, against edge bleeding."""
    image = surface.push_pull(view.image.astype(np.float32), food)
    return View(view.name, np.clip(image, 0, 255).astype(np.uint8), view.K, view.R, view.t)


def score(views, outlines, verts, faces, uvs, texture) -> dict:
    """Outline overlap and colour difference on photos that shaped and coloured nothing."""
    overlap, colour, matched = [], [], []
    for view, food in zip(views, outlines, strict=True):
        image, drawn = surface.render_view(view, verts, faces, uvs, texture)
        drawn = drawn.astype(bool)
        overlap.append(float((drawn & food).sum() / max(1, (drawn | food).sum())))
        both = drawn & food
        if both.any():
            colour.append(surface.psnr(view.image, image, both))
            gain = np.median(view.image[both] + 1.0, axis=0) / np.median(image[both] + 1.0, axis=0)
            matched.append(surface.psnr(view.image, np.clip(image * gain, 0, 255), both))
    if not overlap:
        return {}
    return {
        "photos": len(overlap),
        "outline_iou_median": round(float(np.median(overlap)), 4),
        "outline_iou_lowest": round(float(min(overlap)), 4),
        "psnr_median_db": round(float(np.median(colour)), 2) if colour else None,
        # one brightness factor per colour and photo: phones change exposure while filming
        "psnr_exposure_matched_median_db": round(float(np.median(matched)), 2) if matched else None,
    }


def inside_by(verts: np.ndarray, food: np.ndarray) -> dict:
    """How far the linked food points lie from the surface, as a share of the model's width.

    The points are independent of the outlines. A hull can only be too large, so this is mostly
    the depth of hollows it filled in."""
    from scipy.spatial import cKDTree

    width = float(np.ptp(verts[:, [0, 2]], axis=0).max())
    away = cKDTree(verts).query(food)[0] / width
    return {
        "median_share_of_width": round(float(np.median(away)), 4),
        "p90_share_of_width": round(float(np.percentile(away, 90)), 4),
    }
