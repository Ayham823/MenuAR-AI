"""What one photo shows of the food: outline, place, size on the sheet, look (``food-view-v2``).

Measurements only. Nothing here rates a view or proposes one; what the values mean for the next
photo is decided by the research provider.

Two ways to the outline, always named in ``method``:

``sheet``  the printed sheet is in view. Its white paper gives the neutral colour of this light, and
           the area inside the marker frame limits the search. Food is what differs from paper
           and plate there.
``cut``    no sheet: ``ai.food_cut`` cuts the food out of one photo. Often only a part of the food
           is found, so the confidence is low.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

VERSION = "food-view-v2"
LONG_EDGE = 640
INNER_MM = (143.0, 110.0)  # half width and half height of the area without markers
CHROMA = 13.0  # CIELAB distance from the paper colour
COLOUR = 0.4  # chroma over lightness: shadows on white measured 0.25 to 0.27, food 0.8 to 1.2
PALE = 0.7  # of the paper's lightness: brighter than this is no shadow
DARK = 0.25  # of the paper's lightness: darker than a shadow on the plate
CLEAR = 0.5  # share of the outline that must have paper or plate beside it
SURE_MARKERS = 4  # with fewer the search area is only a hint
SMALL = 0.06  # parts below this share of the largest one are crumbs
EDGE_SHARE = 0.02  # of the short side of the photo that the food must touch to count as cut off
CUT_CONFIDENCE = 0.3


@dataclass
class View:
    mask: np.ndarray | None  # bool, in the size of the photo that was given
    method: str
    confidence: float | None
    reason: str | None = None


def _small(bgr):
    import cv2

    scale = LONG_EDGE / max(bgr.shape[:2])
    if scale >= 1:
        return bgr, 1.0
    return cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA), scale


def _lab(bgr):
    import cv2

    return cv2.cvtColor(bgr.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


def _round(size: int):
    import cv2

    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def search_area(shape, markers: dict, scale: float):
    """Photo pixels (small copy) in which the food can lie. None when the sheet cannot tell."""
    import cv2

    from capture import sheet

    ids = [m for m in markers if m in sheet.CENTRES]
    if len(ids) < 2:
        return None
    x, y = INNER_MM
    rim = np.array([[-x, -y], [x, -y], [x, y], [-x, y]], float)
    # many points a side, so that a corner behind the camera does not fold the area over
    flat = np.concatenate([np.linspace(rim[i], rim[(i + 1) % 4], 12) for i in range(4)])
    plane = np.concatenate([sheet.corners(m) for m in ids])
    H, _ = cv2.findHomography(plane, np.concatenate([markers[m] for m in ids]), 0)
    if H is None:
        return None
    depth = flat @ H[2, :2] + H[2, 2]
    sign = np.sign(np.median(plane @ H[2, :2] + H[2, 2]))
    flat = flat[depth * sign > 0.1 * abs(H[2, 2])]
    if len(flat) < 3:
        return None
    spots = cv2.perspectiveTransform(flat[None], H)[0]
    spots = np.clip(spots * scale, -4000, 4000).astype(np.int32)
    area = np.zeros(shape, np.uint8)
    cv2.fillConvexPoly(area, cv2.convexHull(spots), 1)
    for m in ids:  # the markers themselves are never food
        quad = np.asarray(markers[m], float)
        wide = quad.mean(0) + (quad - quad.mean(0)) * 1.15
        cv2.fillConvexPoly(area, np.round(wide * scale).astype(np.int32), 0)
    return area > 0


def paper(lab, markers: dict, scale: float) -> np.ndarray | None:
    """Median colour of the white paper right around the markers."""
    import cv2

    from capture import sheet

    ring = np.zeros(lab.shape[:2], np.uint8)
    for m, quad in markers.items():
        if m in sheet.CENTRES:
            quad = np.asarray(quad, float)
            out = quad.mean(0) + (quad - quad.mean(0)) * 1.3
            cv2.fillConvexPoly(ring, np.round(out * scale).astype(np.int32), 1)
    for m, quad in markers.items():
        quad = np.asarray(quad, float)
        out = quad.mean(0) + (quad - quad.mean(0)) * 1.1
        cv2.fillConvexPoly(ring, np.round(out * scale).astype(np.int32), 0)
    values = lab[ring > 0]
    return np.median(values, axis=0) if len(values) >= 40 else None


def _filled(mask):
    import cv2

    outline = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
    return cv2.drawContours(np.zeros(mask.shape, np.uint8), outline, -1, 1, -1) > 0


def _differs(lab, white):
    """Pixels that are neither white nor a shadow on white."""
    off = np.linalg.norm(lab[..., 1:] - white[1:], axis=-1)
    light = np.maximum(lab[..., 0], 1.0)
    colour = np.linalg.norm(lab[..., 1:], axis=-1) / light
    # a shadow is dark with little colour for its darkness, food keeps its colour
    return ((off > CHROMA) & ((colour > COLOUR) | (light > PALE * white[0]))) | (
        light < DARK * white[0]
    )


def _surrounded(part, white_around) -> float:
    """Share of the outline inside the photo that has paper or plate beside it."""
    import cv2

    part = part.astype(np.uint8)
    beside = (cv2.dilate(part, _round(15)) > 0) & ~(cv2.dilate(part, _round(7)) > 0)
    return float((beside & white_around).sum() / max(1, beside.sum()))


def _on_white(lab, white, area, sure: bool):
    """``(mask, confidence)`` of the food on a plate or paper, or None."""
    import cv2

    other = _differs(lab, white)
    if sure:  # wood or cloth behind the sheet can touch the food in the photo
        other &= cv2.dilate(area.astype(np.uint8), _round(25)) > 0
    other = other.astype(np.uint8)
    other = cv2.morphologyEx(other, cv2.MORPH_OPEN, _round(5))
    # the empty border keeps the closing from pulling food near the edge onto the edge
    wide = cv2.copyMakeBorder(other, 9, 9, 9, 9, cv2.BORDER_CONSTANT, value=0)
    other = cv2.morphologyEx(wide, cv2.MORPH_CLOSE, _round(9))[9:-9, 9:-9] > 0
    count, labels, stats, _ = cv2.connectedComponentsWithStats(other.astype(np.uint8))
    sizes = stats[:, cv2.CC_STAT_AREA]
    found = []
    for i in range(1, count):
        part = labels == i
        if sizes[i] < 0.005 * part.size or (
            area is not None and (part & area).sum() < sizes[i] / 2
        ):
            continue
        whole = _filled(part)
        clear = _surrounded(whole, ~other)
        if clear >= CLEAR:
            found.append((whole.sum() * clear, clear, whole))
    if not found:
        return None
    _, clear, food = max(found, key=lambda f: f[0])
    near = cv2.dilate(food.astype(np.uint8), _round(41)) > 0
    for i in range(1, count):  # pieces that lie beside the main one
        part = labels == i
        if sizes[i] < SMALL * food.sum() or (part & food).any() or not (part & near).any():
            continue
        if (part & area).sum() < sizes[i] / 2:
            continue
        whole = _filled(part)
        if _surrounded(whole, ~other) >= CLEAR:
            food = food | whole
    return food, clear


def find(bgr, markers: dict | None = None) -> View:
    """The outline of the food. ``markers`` are pixel corners in ``bgr`` (``capture.sheet``)."""
    import cv2

    small, scale = _small(bgr)
    full = bgr.shape[1], bgr.shape[0]

    def grown(mask):
        if scale == 1:
            return mask
        return cv2.resize(mask.astype(np.uint8), full, interpolation=cv2.INTER_NEAREST) > 0

    area = search_area(small.shape[:2], markers, scale) if markers else None
    if area is not None:
        lab = _lab(cv2.GaussianBlur(small, (0, 0), 1.0))
        white = paper(lab, markers, scale)
        sure = sum(m != 0 for m in markers) >= SURE_MARKERS
        got = None if white is None else _on_white(lab, white, area, sure)
        if got:
            return View(grown(got[0]), "sheet", round(got[1], 3))
        return View(None, "sheet", None, "food_not_found")
    from ai import food_cut

    food = food_cut.cut(small[:, :, ::-1].copy()) > 0
    if food.sum() < 0.005 * food.size:
        return View(None, "cut", None, "food_not_found")
    return View(grown(food), "cut", CUT_CONFIDENCE)


def cut_off(mask) -> dict:
    """Where the food runs out of the photo. ``share`` is of the short side of the photo."""
    short = min(mask.shape)
    ends = {
        "top": mask[:2].any(0),
        "right": mask[:, -2:].any(1),
        "bottom": mask[-2:].any(0),
        "left": mask[:, :2].any(1),
    }
    touched = {side: round(float(line.sum() / short), 4) for side, line in ends.items()}
    sides = [side for side, share in touched.items() if share >= EDGE_SHARE]
    return {"clipped": bool(sides), "sides": sides, "share": round(sum(touched.values()), 4)}


def png(mask) -> bytes:
    """The outline as stored: one channel, 0 and 255."""
    import cv2

    return cv2.imencode(".png", mask.astype(np.uint8) * 255)[1].tobytes()


def middle(mask) -> tuple[float, float]:
    """Pixel in the middle of the outline."""
    rows, cols = np.nonzero(mask)
    return float(cols.mean()), float(rows.mean())


def look(bgr, mask) -> tuple[dict, dict]:
    """``(shape, texture)``: plain numbers of the outline and of the pixels inside it."""
    import cv2

    small, scale = _small(bgr)
    inside = cv2.resize(mask.astype(np.uint8), small.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    outline = max(
        cv2.findContours(inside, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea
    )
    area, around = cv2.contourArea(outline), cv2.arcLength(outline, True)
    hull = cv2.contourArea(cv2.convexHull(outline))
    (_, _), sides, _ = cv2.minAreaRect(outline)
    shape = {
        "areaShare": float(inside.mean()),
        "solidity": float(area / max(hull, 1)),
        "roundness": float(4 * np.pi * area / max(around, 1) ** 2),
        "aspect": float(max(sides) / max(min(sides), 1)),
    }
    pixels = inside > 0
    lab = _lab(small)[pixels]
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    texture = {
        "lightness": float(lab[:, 0].mean()),
        "lightnessSpread": float(lab[:, 0].std()),
        "a": float(lab[:, 1].mean()),
        "b": float(lab[:, 2].mean()),
        "detail": float(cv2.Laplacian(grey, cv2.CV_64F)[pixels].var()),
        "highlightShare": float((grey[pixels] >= 250).mean()),
    }
    return tuple({k: round(v, 4) for k, v in part.items()} for part in (shape, texture))


@dataclass
class Seen:
    """One photo for ``solid``: outline, sheet-to-camera pose in millimetres, lens."""

    mask: np.ndarray
    R: np.ndarray
    t: np.ndarray
    K: np.ndarray
    dist: np.ndarray


def _hull(photos: list[Seen], x, y, heights, misses: int) -> np.ndarray:
    """Points of the grid (height, y, x) that the outlines leave, largest connected part only."""
    import cv2
    from scipy import ndimage

    flat = np.stack(np.meshgrid(x, y), -1).reshape(-1, 2)
    layers = []
    for z in heights:
        points = np.c_[flat, np.full(len(flat), z)]
        against, known = np.zeros(len(points), int), np.zeros(len(points), int)
        for p in photos:
            ahead = (points @ p.R.T + p.t)[:, 2] > 1
            uv = cv2.projectPoints(points, cv2.Rodrigues(p.R)[0], p.t, p.K, p.dist)[0]
            uv = np.nan_to_num(uv.reshape(-1, 2), nan=-9e6, posinf=9e6, neginf=-9e6)
            col, row = np.round(np.clip(uv, -9e6, 9e6)).astype(int).T
            h, w = p.mask.shape
            seen = ahead & (col >= 0) & (row >= 0) & (col < w) & (row < h)
            out = np.zeros(len(points), bool)
            out[seen] = ~p.mask[row[seen], col[seen]]
            against += out
            known += seen
        layers.append((against <= misses) & (known >= max(3, 0.6 * len(photos))))
    field = np.array(layers).reshape(len(heights), len(y), len(x))
    labels, _ = ndimage.label(field)
    sizes = np.bincount(labels.ravel())
    sizes[0] = 0
    return labels == sizes.argmax() if sizes.any() else field & False


def solid(
    photos: list[Seen],
    step: float = 2.0,
    tall: float = 120.0,
    misses: int = 1,
    points: bool = False,
) -> dict:
    """Upper limits of the food's place and size on the sheet, from several outlines.

    A point stays when at most ``misses`` photos show it outside the food. Parts beyond the edge of a
    photo say nothing. This is a visual hull: it is never smaller than the food as far as the
    outlines are right, and from high cameras it ends in a peak, so ``height`` is an upper limit.

    ``centre_mm`` and ``reach_mm`` are the smallest circle around the food seen from above. There is
    only one, while a triangular slice has several smallest rectangles whose middles lie apart.

    With ``points`` the result also holds ``points_mm``: the skin of the hull as an (n, 3) float32
    array in the frame of the sheet. It is the largest shape the outlines allow, no measured surface.
    """
    import cv2

    if len(photos) < 3:
        return {"knowledge": "unknown", "reason": "too_few_photos"}
    x = y = np.arange(-150, 150 + step, step)
    heights = np.arange(0, tall + step, step)
    field = _hull(photos, x, y, heights, misses)
    if not field.any():
        return {"knowledge": "unknown", "reason": "outlines_do_not_meet"}
    shadow = field.any(0)
    spots = np.argwhere(shadow)[:, ::-1].astype(np.float32)
    (cx, cy), reach = cv2.minEnclosingCircle(spots)
    _, sides, _ = cv2.minAreaRect(spots)
    length, width = sorted((float(v + 1) * step for v in sides), reverse=True)
    top = float(heights[np.flatnonzero(field.any((1, 2))).max()])
    skin = {}
    if points:
        from scipy.ndimage import binary_erosion

        level, row, col = np.nonzero(field & ~binary_erosion(field))
        skin["points_mm"] = np.c_[x[col], y[row], heights[level]].astype(np.float32)
    return skin | {
        "knowledge": "estimated",
        "photos": len(photos),
        "length_mm": round(length, 1),
        "width_mm": round(width, 1),
        "height_mm_at_most": round(top, 1),
        "centre_mm": [round(float(x[0] + cx * step), 1), round(float(y[0] + cy * step), 1), 0.0],
        "reach_mm": round(float((reach + 1) * step), 1),  # one step more: a grid loses thin tips
        "area_mm2": round(float(shadow.sum() * step**2)),
    }
