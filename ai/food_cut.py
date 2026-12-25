"""Find the food in one photo on any plate, tray or cloth, with no learned weights.

``cut`` proposes boxes whose colours differ from the ring around them, separates each box with a
small GrabCut, picks the mask that looks most like food lying on a support, and then cleans its
edge on a larger crop. OpenCV and NumPy, on the CPU. ``scripts.food_mask_tune`` chose the numbers in
``PARAMETERS`` on CC BY 4.0 photos only; see ``evaluation/real_food/FOOD-MASK-V3.md``.
"""

import cv2
import numpy as np

SEED = 34
PARAMETERS = {
    "work_long_edge": 320,
    "lightness_weight": 0.6,
    "chroma_gain": 2.0,
    "palette": 28,
    "palette_blend": 8,
    "box_scales": [0.12, 0.16, 0.21, 0.28, 0.37, 0.48, 0.62, 0.8],
    "box_aspects": [0.6, 0.8, 1.0, 1.3, 1.7, 2.2],
    "proposals": 28,
    "proposal_overlap_max": 0.5,
    "first_cut_px": 150,
    "choice": {
        "edge_share": 2.102,
        "edge_contrast": 0.055,
        "support_spread": -0.056,
        "rim_differs_from_core": -0.011,
        "off_centre": -1.038,
        "solid": 2.372,
        "touches_border": -0.566,
        "tiny": -1.423,
        "colourful": 0.122,
        "cold": -0.176,
    },
    "refine_passes": 2,
    "refine_band": 0.26,
    "refine_px": 320,
    "trim_hue_distance": 0.22,
    "trim_core_ratio": 0.6,
    "trim_shadow_hue_degrees": 6,
    "trim_support_chroma_min": 30,
    "agreement": 4.0,
    "seed_food": 0.8,
    "seed_other": 0.1,
}


def _ellipse(radius: float) -> np.ndarray:
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(1, int(radius)) + 1,) * 2)


def _weighted_lab(bgr: np.ndarray) -> np.ndarray:
    """CIELAB with less lightness and more colour, so a shadow looks less like an edge."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[..., 0] *= PARAMETERS["lightness_weight"]
    lab[..., 1:] = np.clip((lab[..., 1:] - 128) * PARAMETERS["chroma_gain"] + 128, 0, 255)
    return lab.astype(np.uint8)


def _kmeans(values: np.ndarray, count: int, tries: int) -> tuple[np.ndarray, np.ndarray]:
    cv2.setRNGSeed(SEED)
    stop = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 0.01)
    count = min(count, len(values))
    _, labels, centres = cv2.kmeans(
        values.astype(np.float32), count, None, stop, tries, cv2.KMEANS_PP_CENTERS
    )
    return labels.ravel(), centres


def _grabcut(image: np.ndarray, state: np.ndarray, rounds: int) -> np.ndarray | None:
    """Foreground of a GrabCut started from ``state``, or None when one side is empty."""
    known = np.isin(state, (cv2.GC_FGD, cv2.GC_PR_FGD))
    if known.all() or not known.any():
        return None
    cv2.setRNGSeed(SEED)
    models = np.zeros((1, 65)), np.zeros((1, 65))
    try:
        cv2.grabCut(image, state, None, *models, rounds, cv2.GC_INIT_WITH_MASK)
    except cv2.error:
        return None
    return np.isin(state, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)


def _tidy(mask: np.ndarray, share: float) -> np.ndarray:
    """Keep the parts of at least ``share`` of the largest one and fill their holes."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count < 2:
        return mask
    sizes = stats[:, cv2.CC_STAT_AREA]
    keep = [i for i in range(1, count) if sizes[i] > share * sizes[1:].max()]
    kept = np.isin(labels, keep).astype(np.uint8)
    outlines, _ = cv2.findContours(kept, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return cv2.drawContours(np.zeros_like(kept), outlines, -1, 1, -1)


def _box_sum(table, x0, y0, x1, y1):
    return table[y1, x1] - table[y0, x1] - table[y1, x0] + table[y0, x0]


def propose(lab: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Boxes whose colours differ from an even ring around them, best first."""
    p = PARAMETERS
    height, width = lab.shape[:2]
    labels, centres = _kmeans(lab.reshape(-1, 3), p["palette"], 1)
    colours = len(centres)
    gap = np.linalg.norm(centres[:, None] - centres[None], axis=2)
    alike = np.exp(-((gap / p["palette_blend"]) ** 2))
    alike /= alike.sum(1, keepdims=True)
    table = np.zeros((height + 1, width + 1, colours), np.float32)
    one_hot = np.eye(colours, dtype=np.float32)[labels].reshape(height, width, colours)
    table[1:, 1:] = one_hot.cumsum(0).cumsum(1)

    boxes = []
    for scale in p["box_scales"]:
        for aspect in p["box_aspects"]:
            side = scale * min(height, width)
            w, h = int(side * aspect**0.5), int(side / aspect**0.5)
            if min(w, h) < 12 or w > 0.92 * width or h > 0.92 * height:
                continue
            step = max(3, int(min(w, h) * 0.16))
            xs, ys = np.meshgrid(np.arange(0, width - w, step), np.arange(0, height - h, step))
            xs, ys = xs.ravel(), ys.ravel()
            boxes.append(np.stack([xs, ys, xs + w, ys + h], 1))
    if not boxes:
        return []
    boxes = np.concatenate(boxes)
    x0, y0, x1, y1 = boxes.T
    w, h = x1 - x0, y1 - y0
    margin = np.maximum(3, (0.16 * np.sqrt(w * h)).astype(int))
    inset = (0.12 * np.minimum(w, h)).astype(int)
    inside = _box_sum(table, x0, y0, x1, y1)
    core = _box_sum(table, x0 + inset, y0 + inset, x1 - inset, y1 - inset)
    around = _box_sum(
        table,
        np.maximum(x0 - margin, 0),
        np.maximum(y0 - margin, 0),
        np.minimum(x1 + margin, width),
        np.minimum(y1 + margin, height),
    )
    ring = around - inside
    ring = (ring / np.maximum(ring.sum(1, keepdims=True), 1)) @ alike
    core = (core / core.sum(1, keepdims=True)) @ alike
    contrast = 1 - np.minimum(ring, core).sum(1)
    even = (ring**2).sum(1) / alike.max(1).mean()
    off_x, off_y = (x0 + x1) / 2 / width - 0.5, (y0 + y1) / 2 / height - 0.5
    central = np.exp(-(off_x**2 + off_y**2) / (2 * 0.2**2))
    score = contrast * (0.35 + even) * (0.25 + central)

    area = (w * h).astype(float)
    chosen = []
    while len(chosen) < p["proposals"]:
        i = int(score.argmax())
        if score[i] <= 0.02:
            break
        chosen.append(tuple(int(v) for v in boxes[i]))
        across = np.clip(np.minimum(x1, x1[i]) - np.maximum(x0, x0[i]), 0, None)
        down = np.clip(np.minimum(y1, y1[i]) - np.maximum(y0, y0[i]), 0, None)
        shared = across * down
        score[shared / (area + area[i] - shared) > p["proposal_overlap_max"]] = 0
    return chosen


def _first_cut(colours: np.ndarray, box) -> np.ndarray | None:
    height, width = colours.shape[:2]
    x0, y0, x1, y1 = box
    pad = 0.28 * ((x1 - x0) * (y1 - y0)) ** 0.5 + 4
    left, top = int(max(0, x0 - pad)), int(max(0, y0 - pad))
    right, bottom = int(min(width, x1 + pad)), int(min(height, y1 + pad))
    crop = colours[top:bottom, left:right]
    k = min(1.0, PARAMETERS["first_cut_px"] / max(crop.shape[:2]))
    if k < 1:
        crop = cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    slack = 0.04 * min(x1 - x0, y1 - y0)
    state = np.full(crop.shape[:2], cv2.GC_BGD, np.uint8)
    a, b = max(0, int((x0 - slack - left) * k)), max(0, int((y0 - slack - top) * k))
    c, d = int((x1 + slack - left) * k), int((y1 + slack - top) * k)
    state[b:d, a:c] = cv2.GC_PR_FGD
    found = _grabcut(crop, state, 3)
    if found is None:
        return None
    found = _tidy(cv2.morphologyEx(found, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)), 0.2)
    if found.sum() < 60:
        return None
    mask = np.zeros((height, width), np.uint8)
    size = (right - left, bottom - top)
    mask[top:bottom, left:right] = cv2.resize(found, size, interpolation=cv2.INTER_NEAREST)
    return mask


def describe(lab: np.ndarray, mask: np.ndarray) -> dict | None:
    """What the choice looks at: the edge, the support around it and the mask itself."""
    height, width = mask.shape
    lab = lab.astype(np.float32)
    area = float(mask.sum())
    r = max(2, round(0.05 * area**0.5))
    small = np.ones((3, 3), np.uint8)
    grown, shrunk = cv2.dilate(mask, small), cv2.erode(mask, small)
    outside = (cv2.dilate(grown, _ellipse(r)) - grown) > 0
    rim = (shrunk - cv2.erode(shrunk, _ellipse(r))) > 0
    core = cv2.erode(mask, _ellipse(2 * r)) > 0
    if outside.sum() < 10 or rim.sum() < 10:
        return None

    window = (2 * r + 5,) * 2

    def local(part):
        weight = part.astype(np.float32)
        share = cv2.blur(weight, window)
        return cv2.blur(lab * weight[..., None], window) / (share[..., None] + 1e-4), share

    (inner, near), (outer, far) = local(rim), local(outside)
    edge = ((mask - shrunk) > 0) & (near > 0.02) & (far > 0.02)
    if edge.sum() < 10:
        return None
    step = np.linalg.norm(inner - outer, axis=2)[edge]
    support = np.median(lab[outside], 0)
    middle = np.median(lab[core] if core.sum() > 10 else lab[rim], 0)
    ys, xs = np.nonzero(mask)
    outlines, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    hull = cv2.contourArea(cv2.convexHull(np.stack([xs, ys], 1).astype(np.int32)))
    border = mask[0].sum() + mask[-1].sum() + mask[:, 0].sum() + mask[:, -1].sum()
    a, b = lab[mask > 0][:, 1] - 128, lab[mask > 0][:, 2] - 128
    return {
        "edge_share": float((step > 14).mean()),
        "edge_contrast": min(float(np.median(step)), 60.0),
        "support_spread": min(
            float(np.median(np.linalg.norm(lab[outside] - support, axis=1))), 25.0
        ),
        "rim_differs_from_core": min(float(np.linalg.norm(middle - np.median(lab[rim], 0))), 60.0),
        "off_centre": float(np.hypot(xs.mean() / width - 0.5, ys.mean() / height - 0.5)),
        "solid": area / (hull + 1),
        "touches_border": float(border) / (sum(cv2.arcLength(o, True) for o in outlines) + 1),
        "tiny": max(0.0, float(np.log(0.02 * height * width / area))),
        "colourful": min(float(np.median(np.hypot(a, b))), 20.0),
        "cold": max(0.0, -float(np.median(b + 0.5 * a))),
    }


def _score(facts: dict) -> float:
    return sum(weight * facts[name] for name, weight in PARAMETERS["choice"].items())


def prepare(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The small photo in CIELAB, and with the colour weights that the cut uses."""
    k = PARAMETERS["work_long_edge"] / max(bgr.shape[:2])
    way = cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR
    smooth = cv2.bilateralFilter(cv2.resize(bgr, None, fx=k, fy=k, interpolation=way), 7, 30, 5)
    return cv2.cvtColor(smooth, cv2.COLOR_BGR2LAB), _weighted_lab(smooth)


def candidates(bgr: np.ndarray) -> list[tuple[float, np.ndarray]]:
    """Small masks with their scores, best first."""
    lab, colours = prepare(bgr)
    found = []
    for box in propose(lab):
        mask = _first_cut(colours, box)
        facts = None if mask is None else describe(lab, mask)
        if facts:
            found.append((_score(facts), mask))
    return sorted(found, key=lambda item: -item[0])


def _crop(bgr, mask, pad, size):
    """The photo and mask around the food, reduced to ``size``, and where they came from."""
    height, width = mask.shape
    ys, xs = np.nonzero(mask)
    m = pad * float(mask.sum()) ** 0.5
    left, top = int(max(0, xs.min() - m)), int(max(0, ys.min() - m))
    right, bottom = int(min(width, xs.max() + 1 + m)), int(min(height, ys.max() + 1 + m))
    crop = bgr[top:bottom, left:right]
    k = min(1.0, size / max(crop.shape[:2]))
    crop = cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    part = mask[top:bottom, left:right].astype(np.float32)
    part = cv2.resize(part, crop.shape[1::-1], interpolation=cv2.INTER_AREA) > 0.5
    return cv2.bilateralFilter(crop, 7, 25, 5), part.astype(np.uint8), (left, top, right, bottom)


def _place(part, where, shape):
    left, top, right, bottom = where
    full = np.zeros(shape, np.uint8)
    size = (right - left, bottom - top)
    full[top:bottom, left:right] = cv2.resize(part.astype(np.float32), size) > 0.5
    return full


def refine(bgr: np.ndarray, mask: np.ndarray, seeds=None) -> np.ndarray:
    """Cut again near the edge; the middle stays food and the far surroundings stay out.

    ``seeds`` is an optional pair of N x 2 pixel positions: known food and known not-food.
    """
    p = PARAMETERS
    crop, part, where = _crop(bgr, mask, 0.45, p["refine_px"])
    r = float(part.sum()) ** 0.5
    band = _ellipse(p["refine_band"] * r)
    state = np.full(part.shape, cv2.GC_BGD, np.uint8)
    state[cv2.dilate(part, band) > 0] = cv2.GC_PR_BGD
    state[part > 0] = cv2.GC_PR_FGD
    state[cv2.erode(part, band, borderValue=0) > 0] = cv2.GC_FGD
    if seeds is not None:
        left, top, right, _ = where
        k = crop.shape[1] / (right - left)
        for points, value in ((seeds[1], cv2.GC_BGD), (seeds[0], cv2.GC_FGD)):
            for x, y in (np.asarray(points, float).reshape(-1, 2) - (left, top)) * k:
                if 0 <= x < part.shape[1] and 0 <= y < part.shape[0]:
                    cv2.circle(state, (int(x), int(y)), max(1, int(0.012 * r)), value, -1)
    found = _grabcut(_weighted_lab(crop), state, 4)
    if found is None:
        return mask
    found = _tidy(cv2.morphologyEx(found, cv2.MORPH_OPEN, _ellipse(0.015 * r)), 0.12)
    return _place(found, where, mask.shape) if found.sum() >= 0.3 * part.sum() else mask


def trim(bgr: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Remove, from the edge inward, what has the hue of the support, lit or in shadow."""
    p = PARAMETERS
    crop, part, where = _crop(bgr, mask, 0.5, 360)
    r = float(part.sum()) ** 0.5
    ring = (cv2.dilate(part, _ellipse(0.12 * r)) > 0) & (part == 0)
    core = cv2.erode(part, _ellipse(0.16 * r)) > 0
    if ring.sum() < 40 or core.sum() < 40:
        return mask
    x = crop.astype(np.float32) + 6
    hue = np.stack([np.log(x[..., 2] / x[..., 1]), np.log(x[..., 0] / x[..., 1])], 2)
    light = x.max(2)
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.float32)
    a, b = lab[..., 1] - 128, lab[..., 2] - 128
    angle, chroma = np.degrees(np.arctan2(b, a)), np.hypot(a, b)

    def main_colours(where_, share):
        values = np.concatenate([hue[where_] * 3, np.log(light[where_])[:, None]], 1)
        labels, centres = _kmeans(values, 4, 2)
        for i in range(len(centres)):
            if (labels == i).mean() >= share:
                member = np.zeros(part.shape, bool)
                member[where_] = labels == i
                yield centres[i, :2] / 3, float(np.exp(centres[i, 2])), member

    to_food = np.full(part.shape, np.inf)
    for centre, _, _ in main_colours(core, 0.12):
        to_food = np.minimum(to_food, np.linalg.norm(hue - centre, axis=2))
    support = np.zeros(part.shape, bool)
    for centre, level, member in main_colours(ring, 0.12):
        away = np.linalg.norm(hue - centre, axis=2)
        lit = light / level
        same = (away < p["trim_hue_distance"]) & (away < p["trim_core_ratio"] * to_food)
        support |= same & (lit > 0.4) & (lit < 1.35)
        if np.median(chroma[member]) > p["trim_support_chroma_min"]:
            turn = np.abs(
                (angle - np.degrees(np.arctan2(np.median(b[member]), np.median(a[member]))) + 180)
                % 360
                - 180
            )
            shade = (turn < p["trim_shadow_hue_degrees"]) & (lit > 0.4) & (lit < 1.1)
            support |= shade & (chroma > 0.8 * p["trim_support_chroma_min"])
    grey = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    slope = np.hypot(cv2.Sobel(grey, cv2.CV_32F, 1, 0), cv2.Sobel(grey, cv2.CV_32F, 0, 1)) / 8
    walk = ((part == 0) | (support & (slope < 14))).astype(np.uint8)
    walk = cv2.morphologyEx(walk, cv2.MORPH_OPEN, _ellipse(0.02 * r)) | (part == 0)
    _, labels = cv2.connectedComponents(walk.astype(np.uint8))
    outside = np.isin(labels, np.setdiff1d(np.unique(labels[part == 0]), [0]))
    kept = (part & ~outside).astype(np.uint8)
    kept = _tidy(cv2.morphologyEx(kept, cv2.MORPH_OPEN, _ellipse(0.03 * r)), 0.12)
    return _place(kept, where, mask.shape) if kept.sum() >= 0.35 * part.sum() else mask


def _finish(bgr, small, seeds=None):
    mask = cv2.resize(small, bgr.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    for _ in range(PARAMETERS["refine_passes"]):
        mask = refine(bgr, mask, seeds)
    return trim(bgr, mask) > 0


def _bgr(rgb):
    return cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2BGR)


def cut(rgb: np.ndarray) -> np.ndarray:
    """Full-resolution boolean food mask of an RGB photo; empty when nothing stands out."""
    bgr = _bgr(rgb)
    found = candidates(bgr)
    return _finish(bgr, found[0][1]) if found else np.zeros(bgr.shape[:2], bool)


def vote(inside: dict, owners: dict, minimum: int = 2) -> dict[int, float]:
    """Share of photos that see each 3D point inside their mask, for points seen often enough."""
    hits, seen = {}, {}
    for name, flags in inside.items():
        for point, flag in zip(owners[name].tolist(), flags.tolist(), strict=True):
            hits[point] = hits.get(point, 0) + flag
            seen[point] = seen.get(point, 0) + 1
    return {point: hits[point] / count for point, count in seen.items() if count >= minimum}


def agree(options: dict, tracks: dict, rounds: int = 4) -> tuple[dict, dict]:
    """Pick one candidate per photo so that all photos call the same 3D points food.

    ``options`` maps a photo to its (score, small mask) list, ``tracks`` to its 3D point ids and
    their positions as fractions of the photo. Returns the chosen index and each point's vote.
    """
    owners = {name: ids for name, (ids, _) in tracks.items()}
    within = {}
    for name, found in options.items():
        flags = []
        for _, mask in found:
            height, width = mask.shape
            x = np.clip((tracks[name][1][:, 0] * width).astype(int), 0, width - 1)
            y = np.clip((tracks[name][1][:, 1] * height).astype(int), 0, height - 1)
            flags.append(mask[y, x] > 0)
        within[name] = flags
    chosen = {name: 0 for name, found in options.items() if found}
    votes = {}
    for _ in range(rounds):
        votes = vote({n: within[n][i] for n, i in chosen.items()}, owners)
        after = {}
        for name in chosen:
            belief = np.array([votes.get(p, 0.5) for p in owners[name].tolist()]) - 0.5
            best = options[name][0][0]
            gains = [
                PARAMETERS["agreement"]
                * float((belief * np.where(flags, 1, -1)).sum() / (np.abs(belief).sum() + 1e-6))
                + score
                - best
                for (score, _), flags in zip(options[name], within[name], strict=True)
            ]
            after[name] = int(np.argmax(gains))
        if after == chosen:
            break
        chosen = after
    return chosen, votes


def cut_session(read, tracks: dict) -> dict[str, np.ndarray]:
    """Food masks for linked photos of one dish.

    ``read(name)`` returns an RGB photo. ``tracks`` maps each photo to the ids of the 3D points it
    sees and their pixel positions, for example from a sparse COLMAP model.
    """
    options, places = {}, {}
    for name, (ids, xy) in tracks.items():
        bgr = _bgr(read(name))
        options[name] = candidates(bgr)
        places[name] = (np.asarray(ids), np.asarray(xy, float).reshape(-1, 2) / bgr.shape[1::-1])
    chosen, votes = agree(options, places)
    masks = {}
    for name, (ids, xy) in tracks.items():
        bgr = _bgr(read(name))
        if name not in chosen:
            masks[name] = np.zeros(bgr.shape[:2], bool)
            continue
        share = np.array([votes.get(p, 0.5) for p in np.asarray(ids).tolist()])
        xy = np.asarray(xy, float).reshape(-1, 2)
        seeds = xy[share >= PARAMETERS["seed_food"]], xy[share <= PARAMETERS["seed_other"]]
        masks[name] = _finish(bgr, options[name][chosen[name]][1], seeds)
    return masks


def model_tracks(model) -> dict:
    """``tracks`` for ``cut_session`` from a pycolmap reconstruction."""
    tracks = {}
    for image in model.images.values():
        points = [p for p in image.points2D if p.has_point3D()] if image.has_pose else []
        if points:
            ids = np.array([p.point3D_id for p in points])
            tracks[image.name] = ids, np.array([p.xy for p in points])
    return tracks
