"""Food on a round plate: cameras from the plate rim, shape from food outlines, photo texture.

Version ``plate-orbit-v1``. Feature matching fails on smooth, nearly symmetric food such as a
burger bun (levels L12, L15, L16: no usable model). This path needs no feature match. The round
rim of the plate gives each camera's tilt, distance and position; the photo order gives the
turn around the dish.

1. Outlines: plate and food masks from colour (light neutral plate, coloured food, dark table).
2. Cameras: the rim ellipse gives the pose of the plate circle for a focal length. The turn is
   ``step_deg`` times the photo number.
3. Unknown focal length and ring offsets: chosen by silhouette coherence, the share of every
   food outline that the common visual hull explains (Hernandez, Schmitt and Cipolla, 2007).
4. Shape: voxel hull with a small vote tolerance, then marching cubes and smoothing.
5. Texture, atlas and packages: ``ai.surface`` and ``ai.textured_ar`` unchanged.

World frame: rim circle of radius 1 around the origin in the plane Y=0, Y up. A known plate
diameter therefore gives real size. A hull cannot show hollows that no outline reveals.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ai.surface import View

VERSION = "plate-orbit-v1"


@dataclass
class Options:
    step_deg: float = 30.0
    plate_min_value: int = 110
    plate_max_chroma: float = 14.0
    food_min_chroma: float = 17.0
    coarse_voxels: int = 72
    voxels: int = 224
    misses: int = 1
    low: float = -0.16
    high: float = 1.1
    reach: float = 0.95


# ---------------------------------------------------------------- 1. outlines


def masks(image: np.ndarray, options: Options) -> tuple[np.ndarray, np.ndarray]:
    """``(plate, food)`` masks of one RGB photo; the plate is light and neutral, food is not."""
    import cv2

    lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB).astype(np.float32)
    light = lab[..., 0]
    # shade on white china turns blue and food does not, so blue does not count as colour
    chroma = np.hypot(lab[..., 1] - 128, np.maximum(lab[..., 2] - 128, 0))
    bright = (image.max(axis=2) >= options.plate_min_value).astype(np.uint8)
    plate = _largest(bright & (chroma <= options.plate_max_chroma))
    # everything the plate outline encloses, plus coloured food that rises above the rim
    hull = np.zeros(plate.shape, np.uint8)
    contours, _ = cv2.findContours(plate, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if contours:
        cv2.fillConvexPoly(hull, cv2.convexHull(max(contours, key=cv2.contourArea)), 1)
    coloured = ((chroma >= options.food_min_chroma) & (light > 25)).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    coloured = cv2.morphologyEx(coloured, cv2.MORPH_OPEN, kernel)
    food = _largest(cv2.morphologyEx(coloured, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)))
    contours, _ = cv2.findContours(food, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    filled = np.zeros(food.shape, np.uint8)
    cv2.drawContours(filled, contours, -1, 1, -1)
    return (plate | (hull & ~filled & bright)).astype(bool), filled.astype(bool)


def _largest(mask: np.ndarray) -> np.ndarray:
    import cv2

    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    if count < 2:
        return mask.astype(np.uint8)
    return (labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)


def rim_ellipse(plate: np.ndarray, food: np.ndarray, seed: int = 0) -> tuple[np.ndarray, dict]:
    """Conic matrix of the plate rim from the outer outline, ignoring parts hidden by food."""
    import cv2

    contours, _ = cv2.findContours(
        (plate | food).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    points = max(contours, key=cv2.contourArea).reshape(-1, 2).astype(np.float64)
    near = cv2.dilate(food.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    points = points[~near[points[:, 1].astype(int), points[:, 0].astype(int)]]
    if len(points) < 40:
        raise ValueError("The plate rim is not visible.")
    # Seen from a low angle, the front of the outline is the underside of the plate, just outside
    # the rim. The far half is always the rim itself, so it counts four times as much.
    left, right = points[np.argmin(points[:, 0])], points[np.argmax(points[:, 0])]
    slope = (right[1] - left[1]) / max(right[0] - left[0], 1e-9)
    far = points[:, 1] <= left[1] + slope * (points[:, 0] - left[0]) + 2
    weight = np.where(far, 4.0, 1.0)
    rng = np.random.default_rng(seed)
    best, best_score = None, -1.0
    for _ in range(600):
        conic = _fit(points[rng.choice(len(points), 8, replace=False)])
        if conic is None:
            continue
        inliers = _distance(conic, points) < 1.5
        score = float(weight[inliers].sum())
        if score > best_score:
            best, best_score = inliers, score
    if best is None or best.sum() < 40:
        raise ValueError("No ellipse fits the plate rim.")
    for _ in range(3):
        conic = _fit(points[best])
        if conic is None:
            raise ValueError("No ellipse fits the plate rim.")
        best = _distance(conic, points) < 1.5
    residual = float(np.sqrt((_distance(conic, points[best]) ** 2).mean()))
    return conic, {
        "inliers": round(float(best.mean()), 3),
        "far_inliers": round(float(best[far].mean()), 3),
        "rms_px": round(residual, 3),
    }


def _fit(points: np.ndarray) -> np.ndarray | None:
    centre = points.mean(axis=0)
    spread = points.std() + 1e-9
    x, y = ((points - centre) / spread).T
    rows = np.stack([x * x, x * y, y * y, x, y, np.ones_like(x)], 1)
    a, b, c, d, e, f = np.linalg.svd(rows)[2][-1]
    if 4 * a * c - b * b <= 1e-9:
        return None
    normal = np.array([[a, b / 2, d / 2], [b / 2, c, e / 2], [d / 2, e / 2, f]])
    T = np.array([[1 / spread, 0, -centre[0] / spread], [0, 1 / spread, -centre[1] / spread]])
    T = np.vstack([T, [0, 0, 1]])
    conic = T.T @ normal @ T
    return conic / np.linalg.norm(conic)


def _distance(conic: np.ndarray, points: np.ndarray) -> np.ndarray:
    """First-order (Sampson) pixel distance to a conic."""
    p = np.concatenate([points, np.ones((len(points), 1))], 1)
    side = p @ conic
    return np.abs((side * p).sum(1)) / np.maximum(2 * np.linalg.norm(side[:, :2], axis=1), 1e-12)


# ---------------------------------------------------------------- 2. cameras


def circle_pose(conic: np.ndarray, K: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """``(up normal, centre)`` in camera axes of the radius-1 circle that images as ``conic``.

    Two poses fit any ellipse. The camera looks down on a table, so the normal that points up in
    the photo and towards the camera is used.
    """
    Q = K.T @ conic @ K
    values, vectors = np.linalg.eigh(Q)
    if (values > 0).sum() == 1:
        values, vectors = -values[::-1], vectors[:, ::-1]
    order = np.argsort(-values)
    l1, l2, l3 = values[order]  # l1 >= l2 > 0 > l3
    v1, v3 = vectors[:, order[0]], vectors[:, order[2]]
    g, h = np.sqrt(max(l1 - l2, 0) / (l1 - l3)), np.sqrt((l2 - l3) / (l1 - l3))
    results = []
    for sign in (1, -1):
        normal = sign * g * v1 + h * v3
        direction = np.linalg.solve(Q, normal)  # the circle centre is the pole of the plane
        direction = direction / np.linalg.norm(direction)
        direction = direction if direction[2] > 0 else -direction
        normal = -normal if normal @ direction > 0 else normal
        results.append((normal, direction * _distance_for_unit_radius(Q, normal, direction)))
    return min(results, key=lambda r: r[0][1])


def _distance_for_unit_radius(Q, normal, direction) -> float:
    u = np.cross(normal, [1.0, 0, 0] if abs(normal[0]) < 0.9 else [0, 1.0, 0])
    u /= np.linalg.norm(u)
    # (direction + r u) lies on the cone: r^2 uQu + 2 r uQd + dQd = 0
    a, b, c = u @ Q @ u, 2 * u @ Q @ direction, direction @ Q @ direction
    r = (-b + np.sqrt(max(b * b - 4 * a * c, 0))) / (2 * a)
    return 1 / max(abs(r), 1e-9)


def camera(normal: np.ndarray, centre: np.ndarray, turn_deg: float) -> tuple:
    """World-to-camera ``(R, t)``: Y is the plate normal; ``turn_deg`` rotates the plate."""
    x = np.array([1.0, 0, 0]) - normal[0] * normal  # camera x axis laid into the plate plane
    x /= np.linalg.norm(x)
    base = np.stack([x, normal, np.cross(x, normal)], 1)
    a = np.radians(turn_deg)
    spin = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    return base @ spin, centre


def cameras(conics, shape, focal: float, turns) -> list[tuple]:
    h, w = shape
    K = np.array([[focal, 0, (w - 1) / 2], [0, focal, (h - 1) / 2], [0, 0, 1]])
    return [(K, *camera(*circle_pose(c, K), turn)) for c, turn in zip(conics, turns, strict=True)]


# ---------------------------------------------------------------- 3. coherence, 4. hull


def grid(options: Options, voxels: int) -> tuple[np.ndarray, tuple, float]:
    size = 2 * options.reach / voxels
    side = np.arange(voxels + 1) * size - options.reach
    height = np.arange(int((options.high - options.low) / size) + 1) * size + options.low
    points = np.stack(np.meshgrid(side, height, side, indexing="ij"), -1).astype(np.float32)
    return points.reshape(-1, 3), points.shape[:3], size


def _pixels(points, cam, shape):
    K, R, t = cam
    p = points @ (K @ R).T.astype(np.float32) + (K @ t).astype(np.float32)
    u = np.rint(p[:, 0] / p[:, 2]).astype(np.int32)
    v = np.rint(p[:, 1] / p[:, 2]).astype(np.int32)
    inside = (u >= 0) & (u < shape[1]) & (v >= 0) & (v < shape[0]) & (p[:, 2] > 0)
    return u, v, inside


def votes(points, cams, outlines) -> np.ndarray:
    """Number of photos whose food outline does not contain each point."""
    out = np.zeros(len(points), np.uint8)
    for cam, outline in zip(cams, outlines, strict=True):
        u, v, inside = _pixels(points, cam, outline.shape)
        hit = np.zeros(len(points), bool)
        hit[inside] = outline[v[inside], u[inside]]
        out += ~hit
    return out


def coverage(points, cams, outlines, size: float) -> list[float]:
    """Intersection over union of the projected solid and each outline."""
    import cv2

    scores = []
    for cam, outline in zip(cams, outlines, strict=True):
        u, v, inside = _pixels(points, cam, outline.shape)
        drawn = np.zeros(outline.shape, np.uint8)
        drawn[v[inside], u[inside]] = 1
        width = int(np.ceil(cam[0][0, 0] * size / cam[2][2])) | 1
        drawn = cv2.morphologyEx(drawn, cv2.MORPH_CLOSE, np.ones((width + 2, width + 2), np.uint8))
        both = (drawn > 0) & outline
        scores.append(float(both.sum() / max(((drawn > 0) | outline).sum(), 1)))
    return scores


def coherence(conics, outlines, focal, turns, options: Options, lattice=None) -> float:
    points, _, size = lattice or grid(options, options.coarse_voxels)
    cams = cameras(conics, outlines[0].shape, focal, turns)
    solid = points[votes(points, cams, outlines) <= options.misses]
    return float(np.mean(coverage(solid, cams, outlines, size))) if len(solid) else 0.0


def turns_for(rings: list[int], offsets, options: Options, direction: int) -> np.ndarray:
    seen: dict[int, int] = {}
    result = []
    for ring in rings:
        k = seen.get(ring, 0)
        seen[ring] = k + 1
        result.append(direction * options.step_deg * k + offsets[ring])
    return np.array(result)


def calibrate(conics, outlines, rings: list[int], options: Options, slots=None) -> dict:
    """Focal length (in photo widths), turning direction and ring offsets by coherence."""
    width = outlines[0].shape[1]
    lattice = grid(options, options.coarse_voxels)
    count = max(rings) + 1
    if slots is None:
        slots = turns_for(rings, [0.0] * count, options, 1)
    trace = []

    def score(focal, direction, offsets):
        value = coherence(
            conics,
            outlines,
            focal * width,
            direction * np.asarray(slots) + np.array(offsets)[rings],
            options,
            lattice,
        )
        trace.append([round(focal, 4), direction, [round(o, 2) for o in offsets], round(value, 5)])
        return value

    best = max((score(f, d, [0.0] * count), f, d) for f in (1.0, 1.5, 2.2, 3.2) for d in (1, -1))
    value, focal, direction = best
    offsets = [0.0] * count
    span, turn = 1.25, 8.0
    for _ in range(4):
        for candidate in (focal / span, focal * span):
            new = score(candidate, direction, offsets)
            if new > value:
                value, focal = new, candidate
        for ring in range(1, count):
            for delta in (-turn, turn):
                trial = [o + delta * (i == ring) for i, o in enumerate(offsets)]
                new = score(focal, direction, trial)
                if new > value:
                    value, offsets = new, trial
        span, turn = 1 + (span - 1) / 2, turn / 2
    return {
        "focal_widths": focal,
        "direction": direction,
        "offsets_deg": offsets,
        "coherence": value,
        "trace": trace,
    }


def hull_mesh(cams, outlines, options: Options):
    from scipy.ndimage import gaussian_filter
    from skimage.measure import marching_cubes

    from ai.surface import keep_main, simplify, taubin

    points, dims, size = grid(options, options.voxels)
    missed = votes(points, cams, outlines).reshape(dims)
    solid = np.pad((missed <= options.misses).astype(np.float32), 1)
    solid = gaussian_filter(solid, 0.8)
    verts, faces, _, _ = marching_cubes(solid, 0.5, allow_degenerate=False)
    verts = (verts - 1) * size + np.array([-options.reach, options.low, -options.reach])
    faces = faces.astype(np.int64)
    verts, faces = keep_main(verts, faces, 0.05)
    verts = taubin(verts, faces, iterations=8)
    verts, faces = simplify(verts, faces, 60_000)
    return keep_main(verts, faces, 0.05)


def as_views(names, images, cams) -> list[View]:
    return [View(n, i, *c) for n, i, c in zip(names, images, cams, strict=True)]


# ---------------------------------------------------------------- pipeline


def observe(images, options: Options) -> tuple[list, list, list]:
    conics, outlines, reports = [], [], []
    for image in images:
        plate, food = masks(image, options)
        conic, report = rim_ellipse(plate, food)
        conics.append(conic)
        outlines.append(food)
        reports.append(report | {"food_px": int(food.sum())})
    return conics, outlines, reports


def build(
    images, names, rings, options: Options, skip: tuple = (), uneven: bool = False
) -> tuple[dict, dict]:
    """Textured mesh from photos in capture order. ``skip`` photos are used for nothing except
    their own rim ellipse, so they can score the result (see ``score_unseen``). ``uneven`` corrects
    the turn of every photo (handheld capture)."""
    from ai.surface import bake, unwrap

    conics, outlines, reports = observe(images, options)
    used = [i for i in range(len(images)) if i not in skip]
    # turns count every photo, so a skipped photo leaves a gap instead of shifting the rest
    slots = turns_for(rings, [0.0] * (max(rings) + 1), options, 1)
    found = calibrate(
        [conics[i] for i in used],
        [outlines[i] for i in used],
        [rings[i] for i in used],
        options,
        slots[used],
    )
    turns = found["direction"] * slots + np.array(found["offsets_deg"])[rings]
    focal = found["focal_widths"] * images[0].shape[1]
    if uneven:
        turns = refine_turns(conics, images, outlines, focal, turns, options)
    cams = cameras(conics, images[0].shape[:2], focal, turns)
    verts, faces = hull_mesh([cams[i] for i in used], [outlines[i] for i in used], options)
    vmap, faces, uvs = unwrap(verts, faces)
    verts = verts[vmap]
    views = as_views(names, images, cams)
    texture, coverage_report = bake([views[i] for i in used], verts, faces, uvs, 2048)
    mesh = {"positions": verts, "faces": faces, "uvs": uvs, "texture": texture, "views": views}
    mesh["outlines"] = outlines
    found["turns_deg"] = [round(float(t), 2) for t in turns]
    return mesh, {"calibration": found, "rims": reports, "texture": coverage_report}


def score_unseen(mesh: dict, unseen, rings) -> list[dict]:
    """Outline overlap and appearance at photos the model never used, next to the simplest
    alternative: showing the previous photo of the same ring instead of a 3D model."""
    from ai.surface import psnr, render_view

    rows = []
    for k in unseen:
        view, outline = mesh["views"][k], mesh["outlines"][k]
        image, drawn = render_view(
            view, *(mesh[m] for m in ("positions", "faces", "uvs", "texture"))
        )
        near = k - 1 if k and rings[k - 1] == rings[k] else k + 1
        other = mesh["outlines"][near]
        rows.append(
            {
                "photo": view.name,
                "outline_iou": round(float((drawn & outline).sum() / (drawn | outline).sum()), 4),
                "psnr_db": round(psnr(image, view.image, drawn & outline), 2),
                "previous_photo_iou": round(
                    float((other & outline).sum() / (other | outline).sum()), 4
                ),
                "previous_photo_psnr_db": round(
                    psnr(mesh["views"][near].image, view.image, other & outline), 2
                ),
            }
        )
    return rows


# ---------------------------------------------------------------- uneven turns (handheld)


def _coarse_surface(cams, outlines, options: Options):
    """Vertices and outward normals of the coarse hull."""
    from scipy.ndimage import gaussian_filter
    from skimage.measure import marching_cubes

    points, dims, size = grid(options, options.coarse_voxels)
    solid = np.pad(votes(points, cams, outlines).reshape(dims) <= options.misses, 1)
    field = gaussian_filter(solid.astype(np.float32), 1.0)
    verts, _, normals, _ = marching_cubes(field, 0.5, allow_degenerate=False)
    slope = np.stack(np.gradient(field), -1)
    normals = -slope[tuple(np.rint(verts).astype(int).T)]
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    return (verts - 1) * size + [-options.reach, options.low, -options.reach], normals


def _colours(cam, colour, verts, normals):
    """Colour under every vertex and how squarely the photo sees it (0 = not seen)."""
    K, R, t = cam
    ray = -R.T @ t - verts
    facing = (normals * ray).sum(1) / np.linalg.norm(ray, axis=1)
    u, v, inside = _pixels(verts, cam, colour.shape[:2])
    out = np.zeros((len(verts), colour.shape[2]), np.float32)
    out[inside] = colour[v[inside], u[inside]]
    return out, np.where(inside & (facing > 0.3), facing, 0.0).astype(np.float32)


def refine_turns(conics, images, outlines, focal, turns, options: Options, rounds: int = 4):
    """Correct each photo's turn: where do its colours best fit the other photos' colours on
    the common hull?

    A person who walks around a table does not stop at exactly equal angles. Outlines alone
    cannot tell: a round bun looks the same after a small turn (tried, error stayed at 3 to 4
    degrees). Only a and b of CIELAB are compared, because the light stays with the camera on a
    turntable. Only relative turns are observable, so the first photo stays fixed.
    """
    import cv2

    shape = outlines[0].shape
    turns = np.array(turns, float)
    colour = [
        cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_RGB2LAB), (0, 0), 2.0)[..., 1:].astype(
            np.float32
        )
        for im in images
    ]
    for number in range(rounds):
        cams = cameras(conics, shape, focal, turns)
        verts, normals = _coarse_surface(cams, outlines, options)
        seen = [_colours(c, i, verts, normals) for c, i in zip(cams, colour, strict=True)]
        reach = 12.0 / 2**number
        for i in range(1, len(turns)):
            weight = sum(w for k, (_, w) in enumerate(seen) if k != i)
            mean = sum(c * w[:, None] for k, (c, w) in enumerate(seen) if k != i)
            mean = mean / np.maximum(weight, 1e-6)[:, None]
            tried = turns[i] + np.linspace(-reach, reach, 9)
            errors = []
            for turn in tried:
                cam = cameras([conics[i]], shape, focal, [turn])[0]
                own, w = _colours(cam, colour[i], verts, normals)
                w = w * (weight > 0.3)
                gap = np.minimum(np.linalg.norm(own - mean, axis=1), 30)
                errors.append(float((gap * w).sum() / max(w.sum(), 1e-6)))
            turns[i] = tried[int(np.argmin(errors))]
            cam = cameras([conics[i]], shape, focal, [turns[i]])[0]
            seen[i] = _colours(cam, colour[i], verts, normals)
    return turns


def turn_recovery(images, rings, options: Options, spread_deg: float, seed: int) -> dict:
    """Start from wrong turns (normal error of ``spread_deg``) and measure what is left after
    ``refine_turns``. The photos must really have equal turns; that is the reference."""
    conics, outlines, _ = observe(images, options)
    found = calibrate(conics, outlines, rings, options)
    true = turns_for(rings, found["offsets_deg"], options, found["direction"])
    error = np.random.default_rng(seed).normal(0, spread_deg, len(images))
    error[0] = 0
    focal = found["focal_widths"] * images[0].shape[1]
    after = refine_turns(conics, images, outlines, focal, true + error, options) - true
    before, after = np.abs(error), np.abs(after - after[0])
    return {
        "spread_deg": spread_deg,
        "seed": seed,
        "before_mean_deg": round(float(before.mean()), 2),
        "before_max_deg": round(float(before.max()), 2),
        "after_mean_deg": round(float(after.mean()), 2),
        "after_max_deg": round(float(after.max()), 2),
    }
