"""Closed food model from outlines, also when no 3D point lies on the food (``outline-hull-v2``).

    python -m ai.outline_hull_v2 <photos> <new folder> --id <id>

``outline-hull-v1`` finds the food from linked points on it. A smooth bun has none, so v1 stops.
Here the cameras still come from the surroundings, but the food is where the rays through the
outlines meet. What changed against v1:

1. Place and size of the food come from the outlines alone.
2. An outline that the others contradict is dropped before the shape is made.
3. Outlines that may miss a point depend on the photo count (v1 always allows three, far too
   loose for 12 photos).
4. The table plane comes from linked points around the food. Without enough of them the plane of
   the camera orbit is used and reported as estimated.
5. Below the food an outline hull ends in a false cone. It is cut where its slope is the slope
   of the viewing rays. That height is an estimate and is reported as one.

Still a hull: hollows are filled in and size is unknown. Nothing learned or generated is used.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path
from time import monotonic

import numpy as np

from ai import food_cut, surface
from ai import outline_hull as first
from ai.surface import View

VERSION = "outline-hull-v2"


@dataclass(frozen=True)
class Options:
    voxels: int = 176  # along the longest side
    min_views: int = 6
    shared_points: int = 50  # per photo; below it the model is marked photos_weakly_linked
    ordered_from: int = 48  # from here on the photos count as video frames in order
    outlines: int = 40  # linked photos that are cut out and shape the model
    min_agreement: float = 0.6  # an outline below this overlap with the common shape is dropped
    min_overall: float = 0.7  # median overlap that the finished shape must reach
    max_side_gap: float = 120.0  # degrees around the food without a photo
    plane_points: int = 30
    plane_share: float = 0.35
    plane_depth: float = 0.12  # wrinkles of the cloth, as a share of the food's radius
    table_points: int = 15
    table_spread: float = 0.5  # of the points around the food, as a share of its radius
    looks: int = 4  # rounds in which outlines are repaired with the help of the other photos
    look_misses: float = 0.25  # photos that may miss a part which still counts as common
    look_lent: float = 0.6  # food colours taken from the other photos, the rest from the same one
    look_overlap: float = 0.5  # an outline that fits the others worse is dropped, not repaired
    table_views: int = 16  # photos that tell table from food by colour
    table_like: float = 0.55  # share of table-coloured pixels that makes a slice part of the table
    table_cut: float = 0.2  # at most this share of the height is removed
    low_angle: float = 35.0  # degrees above the table; without such photos the top gets pointed
    fin: float = 0.08  # thinner parts are removed, as a share of the food's radius
    faces: int = 30_000
    texture_size: int = 2048
    texture_views: int = 40
    seed: int = 0


class Failed(Exception):
    """The photos do not support a model; the message is the reason code."""


def allowed_misses(count: int) -> int:
    """Outlines that may miss a point: none for few photos, three from 40 on."""
    return 0 if count < 8 else 1 if count < 20 else 2 if count < 40 else 3


# ---------------------------------------------------------------- photos, outlines, cameras


def link_ordered(photos: Path, work: Path) -> dict:
    """Link many photos taken in order, such as video frames: each one with the next six.

    Settings of ``scripts.orbit_video``, which linked four of five real burger clips completely.
    """
    import pycolmap

    from scripts import orbit_video

    work.mkdir(parents=True)
    names = [p.name for p in surface.image_files(photos)]
    listed = work / "pairs.txt"
    pairs = orbit_video.pairs(len(names))
    listed.write_text("".join(f"{names[i]} {names[j]}\n" for i, j in pairs), "utf-8")
    threads = min(4, os.cpu_count() or 1)
    pycolmap.set_random_seed(42)
    extraction = pycolmap.FeatureExtractionOptions()
    extraction.max_image_size, extraction.num_threads = orbit_video.FEATURE_SIZE, threads
    extraction.use_gpu = False
    extraction.sift.max_num_features = orbit_video.FEATURES
    extraction.sift.max_num_orientations = 1
    reader = pycolmap.ImageReaderOptions()
    reader.camera_model = "SIMPLE_RADIAL"
    pycolmap.extract_features(
        work / "database.db",
        photos,
        camera_mode=pycolmap.CameraMode.SINGLE,
        reader_options=reader,
        extraction_options=extraction,
        device=pycolmap.Device.cpu,
    )
    pairing = pycolmap.ImportedPairingOptions()
    pairing.match_list_path = str(listed)
    pycolmap.match_image_pairs(
        work / "database.db",
        matching_options=pycolmap.FeatureMatchingOptions(num_threads=threads, use_gpu=False),
        pairing_options=pairing,
        device=pycolmap.Device.cpu,
    )
    maps = pycolmap.incremental_mapping(
        work / "database.db",
        photos,
        work / "sparse",
        options=pycolmap.IncrementalPipelineOptions(
            num_threads=threads, ba_use_gpu=False, random_seed=42, min_model_size=5
        ),
    )
    models = facts(maps)
    best = max(models, key=lambda m: (m["registered"], m["points"]), default=None)
    return {"models": models, "best": best and best["id"]}


def facts(maps) -> list[dict]:
    return [
        {
            "id": key,
            "registered": model.num_reg_images(),
            "points": model.num_points3D(),
            "mean_reprojection_px": round(model.compute_mean_reprojection_error(), 5),
        }
        for key, model in maps.items()
    ]


def hold(model) -> int:
    """How firmly the photos hang together: points that three or more photos share, per photo.

    The value that nine in ten photos exceed. Correct cameras of real burgers had 61 and more. Sets
    with photos turned the wrong way had 38 and less, even with every photo linked.
    """
    shared = [
        sum(
            model.points3D[point.point3D_id].track.length() >= 3
            for point in model.images[i].points2D
            if point.has_point3D()
        )
        for i in model.reg_image_ids()
    ]
    return int(np.percentile(shared, 10)) if shared else 0


def thin_out(model, count: int) -> None:
    """Keep ``count`` linked photos that stand as far apart as possible; cutting costs time."""
    images = sorted((model.images[i] for i in model.reg_image_ids()), key=lambda i: i.name)
    if len(images) <= count:
        return
    centres = np.array([i.projection_center() for i in images])
    kept, away = [0], np.linalg.norm(centres - centres[0], axis=1)
    while len(kept) < count:
        kept.append(int(away.argmax()))
        away = np.minimum(away, np.linalg.norm(centres - centres[kept[-1]], axis=1))
    for image in [image for k, image in enumerate(images) if k not in kept]:
        model.deregister_frame(image.frame_id)


def link_more(photos: Path, work: Path) -> dict:
    """Map the found matches again with lower limits, for smooth food on a plain cloth.

    The usual limits (30 matches that fit) reject nearly every photo of such a scene. Weaker links
    can be wrong, so the outlines have to agree afterwards, and the summary names the step.
    """
    import pycolmap

    options = pycolmap.IncrementalPipelineOptions(
        num_threads=surface.Options().threads,
        ba_use_gpu=False,
        random_seed=surface.Options().seed,
        min_model_size=3,
        min_num_matches=10,
        max_runtime_seconds=180,
    )
    options.mapper.abs_pose_min_num_inliers = 15
    options.mapper.abs_pose_min_inlier_ratio = 0.15
    options.mapper.init_min_num_inliers = 50
    maps = pycolmap.incremental_mapping(
        work / "database.db", photos, work / "relaxed", options=options
    )
    models = facts(maps)
    return max(models, key=lambda m: (m["registered"], m["points"]), default=None)


def outlines_of(photos: Path, model) -> dict[str, np.ndarray]:
    """Food mask of every linked photo, chosen so that the photos agree on the linked points."""
    import cv2

    def read(name):
        return cv2.imread(str(photos / name), cv2.IMREAD_COLOR)

    tracks = food_cut.model_tracks(model)
    names = sorted(tracks)
    with ThreadPoolExecutor(4) as pool:
        found = list(pool.map(lambda n: food_cut.candidates(read(n)), names))
        options = dict(zip(names, found, strict=True))
        places = {}
        for name in names:
            ids, xy = tracks[name]
            height, width = read(name).shape[:2]
            places[name] = np.asarray(ids), np.asarray(xy, float) / (width, height)
        chosen, votes = food_cut.agree(options, places)

        def finish(name):
            bgr = read(name)
            if name not in chosen:
                return np.zeros(bgr.shape[:2], bool)
            ids, xy = tracks[name]
            share = np.array([votes.get(p, 0.5) for p in ids.tolist()])
            seeds = (
                xy[share >= food_cut.PARAMETERS["seed_food"]],
                xy[share <= food_cut.PARAMETERS["seed_other"]],
            )
            return food_cut._finish(bgr, options[name][chosen[name]][1], seeds)

        return dict(zip(names, pool.map(finish, names), strict=True))


def load(photos: Path, model, masks: dict) -> tuple[list[View], list[np.ndarray], dict]:
    """Undistorted photos and outlines with cameras; linked points on and off the food."""
    import cv2

    views, outlines, by_image = [], [], {}
    for image in sorted((model.images[i] for i in model.reg_image_ids()), key=lambda i: i.name):
        focal, cx, cy, radial = model.cameras[image.camera_id].params
        K = np.array([[focal, 0, cx - 0.5], [0, focal, cy - 0.5], [0, 0, 1.0]])
        photo = cv2.cvtColor(cv2.imread(str(photos / image.name)), cv2.COLOR_BGR2RGB)
        mask = masks.get(image.name)
        if mask is None:
            mask = np.zeros(photo.shape[:2], bool)
        by_image[image.image_id] = mask
        bend = np.array([radial, 0, 0, 0])
        outlines.append(cv2.undistort(mask.astype(np.uint8) * 255, K, bend) >= 128)
        pose = np.asarray(image.cam_from_world().matrix())
        views.append(View(image.name, cv2.undistort(photo, K, bend), K, pose[:, :3], pose[:, 3]))
    food, other = [], []
    for point in model.points3D.values():
        hits = []
        for element in point.track.elements:
            mask = by_image[element.image_id]
            x, y = model.images[element.image_id].points2D[element.point2D_idx].xy
            hits.append(mask[min(int(y), mask.shape[0] - 1), min(int(x), mask.shape[1] - 1)])
        (food if np.mean(hits) >= 0.6 else other).append(point.xyz)
    clouds = {"food": np.array(food).reshape(-1, 3), "other": np.array(other).reshape(-1, 3)}
    return views, outlines, clouds


# ---------------------------------------------------------------- where the food is


def aim(views, outlines) -> tuple[np.ndarray, float]:
    """Middle and radius of the food: where the rays through the outlines' middles meet."""
    rays, starts, reach = [], [], []
    for view, food in zip(views, outlines, strict=True):
        rows, cols = np.nonzero(food)
        middle = [(cols.min() + cols.max()) / 2, (rows.min() + rows.max()) / 2, 1]
        ray = view.R.T @ np.linalg.solve(view.K, middle)
        rays.append(ray / np.linalg.norm(ray))
        starts.append(view.centre)
        reach.append(np.hypot(np.ptp(cols), np.ptp(rows)) / 2 / view.K[0, 0])
    rays, starts = np.array(rays), np.array(starts)
    across = np.eye(3) - rays[:, :, None] * rays[:, None, :]
    pulled = np.einsum("nij,nj->ni", across, starts)
    weight = np.ones(len(rays))
    for _ in range(15):  # nearly the geometric median: one wrong outline does not move it
        A = np.einsum("n,nij->ij", weight, across)
        if np.linalg.cond(A) > 1e5:
            raise Failed("views_too_similar")
        middle = np.linalg.solve(A, weight @ pulled)
        away = np.linalg.norm(middle - starts, axis=1)
        miss = np.linalg.norm(np.einsum("nij,nj->ni", across, middle - starts), axis=1)
        weight = 1 / np.maximum(miss, 1e-3 * away)
    depth = np.einsum("ij,ij->i", middle - starts, rays)
    if np.median(depth) <= 0:
        raise Failed("outlines_do_not_agree")
    return middle, float(np.median(np.abs(depth) * reach))


def drawn(view, shape: tuple, points: np.ndarray, step: float) -> np.ndarray:
    """What a cloud of solid cells covers in a photo."""
    import cv2

    uv, z = view.project(points)
    h, w = shape
    col, row = np.rint(uv[z > 0]).astype(int).T
    ok = (col >= 0) & (row >= 0) & (col < w) & (row < h)
    canvas = np.zeros(shape, np.uint8)
    canvas[row[ok], col[ok]] = 1
    gap = int(np.ceil(1.8 * view.K[0, 0] * step / np.median(z))) | 1
    return cv2.morphologyEx(canvas, cv2.MORPH_CLOSE, np.ones((gap, gap), np.uint8)) > 0


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max(1, (a | b).sum()))


def overlaps(views, outlines, points: np.ndarray, step: float) -> list[float]:
    """Overlap of a cloud of solid cells with each outline."""
    return [
        overlap(drawn(view, food.shape, points, step), food)
        for view, food in zip(views, outlines, strict=True)
    ]


def coarse(
    views, outlines, middle, radius, limit: int, voxels: int = 64
) -> tuple[np.ndarray, float]:
    """Cells that all outlines but ``limit`` allow and that most photos show at all."""
    side = np.linspace(-1.5 * radius, 1.5 * radius, voxels)
    grid = np.stack(np.meshgrid(side, side, side, indexing="ij"), -1).reshape(-1, 3) + middle
    missed, shown = np.zeros(len(grid), int), np.zeros(len(grid), int)
    for view, food in zip(views, outlines, strict=True):
        uv, z = view.project(grid)
        h, w = food.shape
        uv = np.nan_to_num(uv, nan=-1, posinf=-1, neginf=-1)
        col, row = np.rint(uv).astype(int).T
        ok = (z > 0) & (col >= 0) & (row >= 0) & (col < w) & (row < h)
        inside = ~ok & (z > 0)  # out of frame says nothing
        inside[ok] = food[row[ok], col[ok]]
        missed += ~inside
        shown += ok
    return grid[(missed <= limit) & (shown >= 0.6 * len(views))], float(side[1] - side[0])


def trusted(views, outlines, options: Options) -> tuple[list[int], np.ndarray, float, float]:
    """Photos whose outlines fit together, the food's middle and radius, and their agreement.

    A cell must be missed by few outlines, or the common shape bulges and good outlines seem wrong;
    but then two wrong outlines can carve it away. So a strict and a loose limit are both tried,
    each time without the worst outline, and the one that explains more photos wins.
    """
    usable = [i for i, food in enumerate(outlines) if 0.002 < food.mean() < 0.8]
    if len(usable) < options.min_views:
        raise Failed("too_few_usable_outlines")
    least = max(options.min_views, (len(usable) + 1) // 2)
    best, reason = None, "outlines_do_not_agree"
    for loose in (False, True):
        use = usable
        while len(use) >= least:
            seen, cut = [views[i] for i in use], [outlines[i] for i in use]
            try:
                middle, radius = aim(seen, cut)
            except Failed as stop:
                reason = str(stop)
                break
            limit = max(allowed_misses(len(use)), len(use) // 6 if loose else 0)
            solid, step = coarse(seen, cut, middle, radius, limit)
            if len(solid) < 50:
                break
            fit = np.array(overlaps(seen, cut, solid, step))
            if fit.min() >= options.min_agreement:
                if best is None or fit.sum() > best[0]:
                    best = fit.sum(), use, middle, radius, float(np.median(fit))
                break
            worst = int(fit.argmin())
            use = use[:worst] + use[worst + 1 :]
    if best is None:
        raise Failed(reason)
    return best[1:]


def open_part(view, food: np.ndarray, common: np.ndarray) -> dict | None:
    """One photo around the food, reduced, with what is surely food and surely not."""
    import cv2

    both = (common | food).astype(np.uint8)
    if not both.any():
        return None
    bgr = cv2.cvtColor(view.image, cv2.COLOR_RGB2BGR)
    crop, part, where = food_cut._crop(bgr, both, 0.45, food_cut.PARAMETERS["refine_px"])
    left, top, right, bottom = where
    agreed = (common & food)[top:bottom, left:right].astype(np.float32)
    agreed = cv2.resize(agreed, part.shape[::-1], interpolation=cv2.INTER_AREA) > 0.5
    size = float(part.sum()) ** 0.5

    def inside(share):
        kernel = food_cut._ellipse(share * size)
        return cv2.erode(agreed.astype(np.uint8), kernel, borderValue=0) > 0

    far = cv2.dilate(part, food_cut._ellipse(0.06 * size)) == 0
    found = {"colours": food_cut._weighted_lab(crop), "part": part > 0, "where": where}
    found |= {"size": size, "core": inside(0.03), "sure": inside(0.06), "far": far}
    return found if found["core"].any() and far.any() else None


def cut_again(place: dict, food: np.ndarray, others: np.ndarray, share: float, seed: int):
    """Cut one photo again with fixed colours: of its own food, of the food elsewhere, of its table.

    The colours are fixed before the cut. A GrabCut that learns them on the way would learn a piece
    of table once the open part holds one, and the food would grow with every round.
    """
    import cv2

    colours, rng, side = place["colours"], np.random.default_rng(seed), 64

    def some(values, count):
        return values[rng.integers(0, len(values), count)]

    lent = int(share * side**2)
    strip = [some(colours[place["core"]], side**2 - lent), some(others, lent)]
    strip = np.concatenate([*strip, some(colours[place["far"]], side**2)]).reshape(-1, side, 3)
    state = np.full(strip.shape[:2], cv2.GC_BGD, np.uint8)
    state[:side] = cv2.GC_FGD
    table, dish = np.zeros((1, 65)), np.zeros((1, 65))
    cv2.setRNGSeed(seed)
    cv2.grabCut(strip.astype(np.uint8), state, None, table, dish, 0, cv2.GC_INIT_WITH_MASK)
    state = np.full(colours.shape[:2], cv2.GC_PR_BGD, np.uint8)
    state[place["far"]] = cv2.GC_BGD
    state[place["part"]] = cv2.GC_PR_FGD
    state[place["sure"]] = cv2.GC_FGD
    cv2.grabCut(colours, state, None, table, dish, 1, cv2.GC_EVAL_FREEZE_MODEL)
    found = np.isin(state, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    if not found.any():
        return food
    found = cv2.morphologyEx(found, cv2.MORPH_OPEN, food_cut._ellipse(0.015 * place["size"]))
    return food_cut._place(food_cut._tidy(found, 0.12), place["where"], food.shape) > 0


def second_look(views, outlines, options: Options) -> tuple[list[np.ndarray], int]:
    """Repair outlines that miss a part of the food which most other photos show.

    A single photo cannot tell a glare on the bun from the table. The shape that three quarters of
    the photos allow can, so each photo is cut again around it. A new outline that fits this shape
    worse than the old one is not used, and one that contradicts the shape is left for ``trusted``.
    Returns the outlines and how many changed.
    """
    use, middle, radius, _ = trusted(views, outlines, options)
    now = list(outlines)
    for _ in range(options.looks):
        seen, cut = [views[i] for i in use], [now[i] for i in use]
        limit = max(allowed_misses(len(use)), int(options.look_misses * len(use)))
        solid, step = coarse(seen, cut, middle, radius, limit, 96)
        if len(solid) < 50:
            break
        with ThreadPoolExecutor(4) as pool:
            shapes = list(pool.map(lambda v, f: drawn(v, f.shape, solid, step), views, now))
            # an outline that fits badly may come from a wrong camera: it must stay visible as such
            places = list(
                pool.map(
                    lambda v, f, c: (
                        open_part(v, f, c) if overlap(f, c) >= options.look_overlap else None
                    ),
                    views,
                    now,
                    shapes,
                )
            )
            rng = np.random.default_rng(options.seed)
            cores = [p["colours"][p["core"]] for p in places if p]
            if not cores:
                break
            others = np.concatenate([c[rng.integers(0, len(c), 400)] for c in cores])

            def again(place, food, common):
                if place is None:
                    return food
                new = cut_again(place, food, others, options.look_lent, options.seed)
                return new if overlap(new, common) >= overlap(food, common) - 0.02 else food

            new = list(pool.map(again, places, now, shapes))
        moved = sum(overlap(a, b) < 0.97 for a, b in zip(now, new, strict=True))
        now = new
        if moved < 0.05 * len(views):
            break
        use = [i for i, food in enumerate(now) if 0.002 < food.mean() < 0.8]
    return now, sum(overlap(a, b) < 0.97 for a, b in zip(outlines, now, strict=True))


# ---------------------------------------------------------------- table


def level(views) -> np.ndarray | None:
    """Up, when the phone was held level: square to the horizontal axes of the photos.

    On four real clips two sets of 24 frames differ by at most 0.4 degrees, while a plane through
    the points of a wrinkled cloth tilts by up to 11.
    """
    across = np.array([v.R[0] for v in views])
    down = np.array([v.R[1] for v in views])
    size, axes = np.linalg.eigh(across.T @ across / len(views))
    if size[1] < 0.1 or size[0] > 0.1:  # all from one side, or the phone was turned in between
        return None
    return -axes[:, 0] * np.sign((down @ axes[:, 0]).sum())


def support(views, other, middle, radius, options: Options) -> dict:
    """Up direction and, where linked points lie around the food, the height of the table."""
    towards = np.mean([v.centre for v in views], axis=0) - middle
    held = level(views)
    if held is not None:
        away = (other - middle) / radius
        height = away @ held
        beside = np.linalg.norm(away - height[:, None] * held, axis=1)
        # nearer points are often food that an outline missed
        height = height[(beside > 1.0) & (beside < 2.4) & (np.abs(height) < 1)]
        found = {"up": held, "table": None, "method": "level_photos", "points": len(height)}
        if len(height) >= options.table_points:
            low, quarter, high = np.percentile(height, [15, 25, 65])
            if high - low < options.table_spread and quarter < 0:
                found["table"] = float(middle @ held + quarter * radius)
                found["method"] = "level_photos_and_points"
        return found
    near = other[np.linalg.norm(other - middle, axis=1) < 5 * radius]
    if len(near) >= options.plane_points:
        up, point, share = surface.fit_plane(near, options.plane_depth * radius, options.seed)
        up = up if up @ towards > 0 else -up
        below = float((middle - point) @ up) / radius
        slope = up @ towards / np.linalg.norm(towards)
        if share >= options.plane_share and 0 < below < 2 and slope > 0.15:
            return {
                "up": up,
                "table": float(point @ up),
                "method": "linked_points",
                "points": len(near),
                "share": round(share, 3),
            }
    orbit = surface.up_direction(views, np.vstack([other, middle]), middle, options.seed)
    if orbit["method"] != "camera_orbit":
        raise Failed("insufficient_table_points")
    return {"up": orbit["up"], "table": None, "method": "camera_orbit", "points": len(near)}


def without_fins(field: np.ndarray, size: float, thick: float) -> tuple[np.ndarray, float]:
    """Remove parts thinner than ``thick``: splinters that few photos leave above the food."""
    from scipy.ndimage import distance_transform_edt

    solid, half = field > 0, thick / size / 2
    core = distance_transform_edt(np.pad(solid, 1))[1:-1, 1:-1, 1:-1] > half
    if half < 1.5 or not core.any():
        return field, 0.0
    fin = solid & (distance_transform_edt(~core) > half + 1)
    return np.where(fin, -0.5 * size, field), float(fin.sum() / solid.sum())


def side_gap(centres, middle) -> float:
    """Widest angle around the vertical axis, in degrees, without a photo."""
    away = np.array(centres) - middle
    away = away[np.hypot(away[:, 0], away[:, 2]) > 0.17 * np.linalg.norm(away, axis=1)]
    if len(away) < 2:
        return 360.0
    turn = np.sort(np.degrees(np.arctan2(away[:, 2], away[:, 0])) % 360)
    return float(np.diff(np.append(turn, turn[0] + 360)).max())


def foot(field: np.ndarray, size: float, elevation: float) -> int:
    """Index of the slice where the food stands.

    Under the food the hull is a cone whose radius grows like the viewing rays, ``1/tan`` of the
    camera elevation. Real food rarely widens that fast from the table up.
    """
    area = (field > 0).sum(axis=(0, 2)) * size**2
    filled = np.flatnonzero(area)
    if not len(filled):
        raise Failed("outlines_do_not_agree")
    low, high = filled[0], filled[-1]
    across = np.sqrt(area / np.pi)
    step = max(2, (high - low) // 24)
    cone = 1 / np.tan(np.radians(np.clip(elevation, 10, 75)))
    at = low
    while at + step < low + 0.5 * (high - low):
        if (across[at + step] - across[at]) / (step * size) < 0.85 * cone:
            break
        at += 1
    return int(at)


def table_layers(field, origin, size: float, views, options: Options) -> int:
    """Lowest slices whose side has the colours of the table and not those of the food.

    The hull may hold a slab of the table when its height is a little too low. Every slice is looked
    up in the photos that face it. Nothing is cut if the upper part resembles the table as well.
    """
    import cv2

    inside = field > 0
    levels = np.flatnonzero(inside.any(axis=(0, 2)))
    if len(levels) < 12:
        return 0
    low, tall = int(levels[0]), len(levels)
    points, normals, layers = [], [], []
    for layer in levels[: tall // 2]:
        flat = inside[:, layer].astype(np.uint8)
        depth = cv2.GaussianBlur(cv2.distanceTransform(flat, cv2.DIST_L2, 3), (0, 0), 2)
        x, z = np.nonzero(flat & ~cv2.erode(flat, np.ones((3, 3), np.uint8), borderValue=0))
        slope = np.stack(np.gradient(depth), -1)[x, z]
        out = np.zeros((len(x), 3))
        out[:, [0, 2]] = -slope / np.maximum(np.linalg.norm(slope, axis=1), 1e-9)[:, None]
        points.append(np.stack([x, np.full(len(x), layer), z], -1) * size + origin)
        normals.append(out)
        layers.append(np.full(len(x), layer - low))
    points, normals, layers = map(np.concatenate, (points, normals, layers))
    index = np.argwhere(inside)
    cells = index * size + origin
    upper = cells[index[:, 1] > low + tall // 3]  # this part tells the colours of the food
    rng = np.random.default_rng(options.seed)

    def some(values, count):
        return values[rng.integers(0, len(values), count)]

    photos, food = [], []
    for k in first.spread(views, cells.mean(axis=0), options.table_views):
        view = views[k]
        shape = drawn(view, view.image.shape[:2], cells, size).astype(np.uint8)
        if not shape.any():
            continue
        lab = food_cut._weighted_lab(cv2.cvtColor(view.image, cv2.COLOR_RGB2BGR))
        reach = float(shape.sum()) ** 0.5
        near = cv2.dilate(shape, food_cut._ellipse(0.08 * reach)) > 0
        around = (cv2.dilate(shape, food_cut._ellipse(0.3 * reach)) > 0) & ~near
        core = drawn(view, shape.shape, upper, size).astype(np.uint8)
        core = cv2.erode(core, food_cut._ellipse(0.12 * reach), borderValue=0) > 0
        if around.any() and core.any():
            table = food_cut._kmeans(some(lab[around], 2000), 4, 2)[1]
            photos.append((view, lab, table))
            food.append(some(lab[core], 400))
    if not photos:
        return 0
    dish = food_cut._kmeans(np.concatenate(food), 10, 2)[1]

    def away(colours, centres):
        return np.linalg.norm(colours[:, None].astype(np.float32) - centres[None], axis=2).min(1)

    votes, seen = np.zeros(tall), np.zeros(tall)
    for view, lab, table in photos:
        ray = view.centre - points
        facing = np.einsum("ij,ij->i", ray, normals) > 0.3 * np.linalg.norm(ray, axis=1)
        uv, z = view.project(points[facing])
        col, row = np.rint(np.nan_to_num(uv, nan=-1, posinf=-1, neginf=-1)).astype(int).T
        ok = (z > 0) & (col >= 0) & (row >= 0) & (col < lab.shape[1]) & (row < lab.shape[0])
        colours, at = lab[row[ok], col[ok]], layers[facing][ok]
        votes += np.bincount(at, away(colours, table) < away(colours, dish), tall)
        seen += np.bincount(at, minlength=tall)
    half = tall // 2
    share = votes[:half] / np.maximum(seen[:half], 1)
    if np.median(share[tall // 4 :]) > options.table_like / 2:
        return 0  # food and table look alike
    share = np.convolve(np.pad(share, 1, mode="edge"), np.ones(3) / 3, "valid")
    clear = np.flatnonzero(share < options.table_like)
    return min(int(clear[0]) if len(clear) else half, int(options.table_cut * tall))


# ---------------------------------------------------------------- model


def build(views, outlines, cloud, options: Options = Options(), held_out=()) -> tuple[dict, dict]:
    """``(summary, mesh)`` with the food standing on height 0 and Y up."""
    import cv2
    from skimage.measure import marching_cubes

    cv2.setRNGSeed(options.seed)
    unseen = [i for i, v in enumerate(views) if v.name in set(held_out)]
    rest = [i for i in range(len(views)) if i not in unseen]
    outlines, repaired = list(outlines), 0
    if options.looks:
        better, repaired = second_look(
            [views[i] for i in rest], [outlines[i] for i in rest], options
        )
        for i, food in zip(rest, better, strict=True):
            outlines[i] = food
    use, middle, radius, agreement = trusted(
        [views[i] for i in rest], [outlines[i] for i in rest], options
    )
    use = [rest[i] for i in use]
    table = support([views[i] for i in use], cloud["other"], middle, radius, options)
    axes = surface.frame(table["up"])
    turned = [View(v.name, v.image, v.K, v.R @ axes.T, v.t) for v in views]
    gap = side_gap([turned[i].centre for i in use], axes @ middle)
    if gap > options.max_side_gap:  # outlines from one side leave the depth of the food open
        raise Failed("insufficient_view_coverage")
    seen, cut = [turned[i] for i in use], [outlines[i] for i in use]
    centre = axes @ middle
    low, high = centre - 1.4 * radius, centre + 1.4 * radius
    if table["table"] is not None:
        low[1] = table["table"]
    carving = first.Options(
        voxels=options.voxels, misses=allowed_misses(len(use)), in_frame=0.6, seed=options.seed
    )
    field, origin, size = first.carve(seen, cut, low, high, carving)
    towards = np.array([v.centre for v in seen]) - centre
    angles = np.degrees(np.arcsin(towards[:, 1] / np.linalg.norm(towards, axis=1)))
    elevation = float(np.median(angles))
    field, fins = without_fins(field, size, options.fin * radius)
    base = foot(field, size, elevation)
    field, floor = field[:, base:], float(origin[1] + base * size)
    origin = origin + [0, base * size, 0]
    slab = table_layers(field, origin, size, seen, options)
    if slab:
        first_layer = int(np.flatnonzero((field > 0).any(axis=(0, 2)))[0]) + slab
        field, floor = field[:, first_layer:], floor + first_layer * size
        origin = origin + [0, first_layer * size, 0]
    field = np.pad(field, 1, constant_values=-size)  # closed underneath
    if (field > 0).sum() < 200:
        raise Failed("outlines_do_not_agree")
    verts, faces, _, _ = marching_cubes(field, 0.0, allow_degenerate=False)
    verts, faces = (verts - 1) * size + origin, faces.astype(np.int64)
    verts, faces = surface.keep_main(verts, faces, 0.05)
    corner = verts[faces]
    if np.einsum("ij,ij->", corner[:, 0], np.cross(corner[:, 1], corner[:, 2])) < 0:
        faces = faces[:, ::-1]
    verts = surface.taubin(verts, faces, iterations=8)
    verts, faces = surface.simplify(verts, faces, options.faces)
    vmap, faces, uvs = surface.unwrap(verts, faces)
    verts = verts[vmap]
    middle = verts.mean(axis=0)
    colour = [use[i] for i in first.spread(seen, middle, options.texture_views)]
    texture, coverage = surface.bake(
        [first._food_only(turned[i], outlines[i]) for i in colour],
        verts,
        faces,
        uvs,
        options.texture_size,
    )
    estimated = ["base_height_estimated"]
    if table["method"] == "camera_orbit":
        estimated.append("up_direction_estimated")
    if (angles < options.low_angle).sum() < 3:  # only photos from the side bound the top
        estimated.append("top_shape_estimated")
    summary = {
        "version": VERSION,
        "status": "succeeded",
        "options": asdict(options),
        "photos_used": len(use),
        "photos_dropped": [views[i].name for i in rest if i not in use],
        "outlines_repaired": repaired,
        "photos_held_out": len(unseen),
        "outlines_agreement": round(agreement, 4),
        "side_gap_degrees": round(gap, 1),
        "misses_allowed": carving.misses,
        "food_points": int(len(cloud["food"])),
        "support": {k: v for k, v in table.items() if k not in ("up", "table")},
        "camera_elevation_deg": round(elevation, 1),
        "camera_elevation_lowest_deg": round(float(angles.min()), 1),
        "fins_removed": round(fins, 4),
        "table_slab_removed": round(slab * size / (2 * radius), 4),
        "base_above_table": round((floor - table["table"]) / (2 * radius), 4)
        if table["table"] is not None
        else None,
        "estimated": estimated,
        "faces": int(len(faces)),
        "extent_units": [round(float(e), 4) for e in np.ptp(verts, axis=0)],
        "texture": coverage,
        "held_out": first.score(
            [turned[i] for i in unseen], [outlines[i] for i in unseen], verts, faces, uvs, texture
        ),
    }
    if len(cloud["food"]):
        summary["point_depth"] = first.inside_by(verts, cloud["food"] @ axes.T)
    placed = verts - [middle[0], floor, middle[2]]
    return summary, {"positions": placed, "faces": faces, "uvs": uvs, "texture": texture}


def run(photos: Path, out: Path, options: Options = Options(), hold_out: int = 0):
    """Photos to ``(summary, mesh or None)``."""
    import pycolmap

    clock = monotonic()
    files = surface.image_files(photos)
    summary = {
        "format": "menuar.outline-hull.v2",
        "version": VERSION,
        "status": "failed",
        "inputs": [{"name": p.name, "sha256": sha256(p.read_bytes()).hexdigest()} for p in files],
        "timings": {},
    }
    ordered = len(files) >= options.ordered_from
    if ordered:
        sparse = link_ordered(photos, out / "work")
    else:
        sparse = surface.sparse(photos, out / "work", surface.Options())
    summary["timings"]["sparse_s"] = round(monotonic() - clock, 1)
    best = next((m for m in sparse["models"] if m["id"] == sparse["best"]), None)
    where, linked = "sparse", best["registered"] if best else 0
    summary["linking"] = {"in_order" if ordered else "standard": linked}
    if linked < 0.8 * len(files):
        clock = monotonic()
        (out / "work/relaxed").mkdir()
        more = link_more(photos, out / "work")
        summary["linking"]["relaxed"] = more["registered"] if more else 0
        summary["timings"]["relaxed_s"] = round(monotonic() - clock, 1)
        if more and more["registered"] > linked:
            best, where = more, "relaxed"
    if best is None:
        return summary | {"reason": "no_registered_model"}, None
    summary |= {
        "registered": best["registered"],
        "sparse_points": best["points"],
        "mean_reprojection_px": best["mean_reprojection_px"],
    }
    if best["registered"] < options.min_views:
        return summary | {"reason": "insufficient_linked_views"}, None
    model = pycolmap.Reconstruction(str(out / "work" / where / str(best["id"])))
    summary["linking"]["shared_points_per_photo"] = hold(model)
    thin_out(model, options.outlines)
    clock = monotonic()
    masks = outlines_of(photos, model)
    folder = out / "masks"
    folder.mkdir()
    from ai.food_mask import save_png

    for name, mask in masks.items():
        save_png(mask, folder / f"{name}.png")
    summary["timings"]["masks_s"] = round(monotonic() - clock, 1)
    clock = monotonic()
    views, outlines, cloud = load(photos, model, masks)
    held = [v.name for v in views][hold_out - 1 :: hold_out] if hold_out else []
    summary["held_out_photos"] = held
    try:
        found, mesh = build(views, outlines, cloud, options, held)
    except Failed as stop:
        return summary | {"reason": str(stop), "food_points": len(cloud["food"])}, None
    summary["timings"]["model_s"] = round(monotonic() - clock, 1)
    if summary["linking"]["shared_points_per_photo"] < options.shared_points:
        found["estimated"].append("photos_weakly_linked")
    if found["outlines_agreement"] < options.min_overall:
        return summary | found | {"status": "failed", "reason": "outlines_do_not_agree"}, None
    return summary | found, mesh


def main(argv: list[str] | None = None) -> int:
    from scripts.surface import package

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("photos", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--id", required=True)
    parser.add_argument("--level")
    parser.add_argument("--class", dest="data_class", default="preview")
    parser.add_argument("--source", default="Local photos")
    parser.add_argument("--note", default="Outer hull: hollows are filled. Display scale only.")
    parser.add_argument("--hold-out", type=int, default=0, help="score on every n-th photo")
    parser.add_argument("--voxels", type=int, default=Options.voxels)
    args = parser.parse_args(argv)
    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty {args.out}")
    args.out.mkdir(parents=True, exist_ok=True)
    options = replace(Options(), voxels=args.voxels)
    summary, mesh = run(args.photos.resolve(), args.out.resolve(), options, args.hold_out)
    if mesh is not None:
        manifest = package(
            mesh,
            summary,
            args.out,
            ident=args.id,
            title="Closed model from outlines (outline-hull-v2)",
            data_class=args.data_class,
            source=args.source,
            note=args.note,
            level=args.level,
        )
        summary["package"] = {k: manifest[k] for k in ("id", "scale", "mesh", "files")}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1), "utf-8")
    keys = ("status", "reason", "registered", "photos_used", "outlines_agreement", "food_points")
    print(json.dumps({k: summary.get(k) for k in (*keys, "support", "held_out", "timings")}))
    return 0 if mesh is not None else 2


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    raise SystemExit(main())
