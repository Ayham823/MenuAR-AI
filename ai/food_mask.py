"""Training-free CPU food and plate masks for food photos.

Three deterministic methods with no learned weights. The first two need only NumPy and Pillow:

- ``hsv-edge-hull-v1`` finds warm, saturated food pixels first, then grows the plate from a ring
  around the food through bright, low-saturation pixels and closes it with a convex hull. Tuned on
  dark bread; it misses green and purple food.
- ``plate-contrast-v1`` finds the plate first (the largest bright, low-saturation, edge-free region
  near the image centre), then marks as food every pixel inside the plate whose CIELAB chroma
  differs from the plate's, or that is much darker than the nearby plate. It does not depend on
  the food's colour, but pale food on a white plate stays a known failure.
- ``box-cut-v3`` (``ai.food_cut``, needs OpenCV) compares many boxes and cuts out the best one. It
  needs no white plate. It does not look for the plate, so ``Masks.plate`` equals the food.
"""

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

METHOD = "box-cut-v3"
METHODS = ("hsv-edge-hull-v1", "plate-contrast-v1", "box-cut-v3")
WORK_EDGE = 480
PLATE_CONTRAST = {
    "work_long_edge": WORK_EDGE,
    "plate_saturation_max": 120,
    "plate_value_min": 110,
    "plate_min_area_fraction": 0.02,
    "edge_blur": 1.5,
    "edge_threshold": 3.0,
    "inner_margin_px": 9,
    "chroma_threshold": 12,
    "darker_threshold": 60,
    "local_plate_window_px": 51,
    "food_min_component_fraction": 0.002,
    "fill_holes_max_fraction": 0.001,
}
PARAMETERS = {
    "work_long_edge": WORK_EDGE,
    "food_hue_max": 32,
    "food_hue_wrap_min": 245,
    "food_saturation_min": 110,
    "food_value": [25, 235],
    "food_min_component_fraction": 0.05,
    "plate_saturation_max": 120,
    "plate_value_min": 110,
    "edge_blur": 1.5,
    "edge_threshold": 3.0,
    "plate_seed_ring_px": [15, 25],
}


def parameters(method: str) -> dict:
    """The fixed settings recorded with every mask a method produces."""
    if method == "box-cut-v3":
        from ai import food_cut

        return food_cut.PARAMETERS
    return {"hsv-edge-hull-v1": PARAMETERS, "plate-contrast-v1": PLATE_CONTRAST}[method]


@dataclass
class Masks:
    food: np.ndarray
    plate: np.ndarray  # food plus plate

    def summary(self) -> dict:
        total = self.food.size
        return {
            "food_fraction": round(float(self.food.sum()) / total, 4),
            "food_plate_fraction": round(float(self.plate.sum()) / total, 4),
        }


def _components(mask: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """4-connected labels (0 = off) and sizes, by vectorised union-find with pointer jumping."""
    height, width = mask.shape
    count = height * width
    flat = mask.ravel()
    index = np.arange(count, dtype=np.int64)
    right = (mask[:, :-1] & mask[:, 1:]).ravel()
    down = (mask[:-1, :] & mask[1:, :]).ravel()
    across = (np.arange(height)[:, None] * width + np.arange(width - 1)[None, :]).ravel()[right]
    below = (np.arange(height - 1)[:, None] * width + np.arange(width)[None, :]).ravel()[down]
    source = np.concatenate([across, below])
    target = np.concatenate([across + 1, below + width])
    parent = np.append(np.where(flat, index, count), count)
    while True:
        first, second = parent[source], parent[target]
        low, high = np.minimum(first, second), np.maximum(first, second)
        moved = low != high
        if not moved.any():
            break
        np.minimum.at(parent, high[moved], low[moved])
        while True:
            jumped = parent[parent]
            if (jumped == parent).all():
                break
            parent = jumped
    roots = np.where(flat, parent[:count], count)
    unique, labels = np.unique(roots, return_inverse=True)
    labels = labels.reshape(height, width) + 1
    labels[~mask] = 0
    found = len(unique) - (1 if unique[-1] == count else 0)
    sizes = np.bincount(labels.ravel(), minlength=found + 1)
    return labels, [0, *sizes[1:].tolist()]


def _morph(mask: np.ndarray, size: int, op: str) -> np.ndarray:
    """Square max (dilate) or min (erode) filter, edge pixels replicated like Pillow's."""
    reduce = np.max if op == "dilate" else np.min
    half = size // 2
    padded = np.pad(mask, half, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, size, axis=1)
    rows = reduce(windows, axis=-1)
    windows = np.lib.stride_tricks.sliding_window_view(rows, size, axis=0)
    return reduce(windows, axis=-1)


def _close(mask, size):
    return _morph(_morph(mask, size, "dilate"), size, "erode")


def _open(mask, size):
    return _morph(_morph(mask, size, "erode"), size, "dilate")


def _fill_holes(mask: np.ndarray) -> np.ndarray:
    labels, _ = _components(~mask)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    return mask | ~np.isin(labels, border)


def _hull(mask: np.ndarray) -> np.ndarray:
    edge = mask & ~_morph(mask, 3, "erode")
    points = sorted(zip(*np.nonzero(edge.T), strict=True))
    if len(points) < 3:
        return mask

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    canvas = Image.new("L", (mask.shape[1], mask.shape[0]), 0)
    polygon = [(int(x), int(y)) for x, y in lower[:-1] + upper[:-1]]
    ImageDraw.Draw(canvas).polygon(polygon, fill=255)
    return np.asarray(canvas) > 127


def segment(image: Image.Image, method: str = METHOD) -> Masks:
    """Return full-resolution food and food+plate masks for an RGB image."""
    if method == "plate-contrast-v1":
        return _plate_contrast(image)
    if method == "box-cut-v3":
        from ai import food_cut

        food = food_cut.cut(np.asarray(image.convert("RGB")))
        return Masks(food=food, plate=food.copy())
    if method != "hsv-edge-hull-v1":
        raise ValueError(f"Unknown mask method {method!r}.")
    p = PARAMETERS
    size = image.size
    work = image.convert("RGB")
    work.thumbnail((WORK_EDGE, WORK_EDGE))
    hsv = np.asarray(work.convert("HSV")).astype(np.int16)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]

    food = (
        ((hue < p["food_hue_max"]) | (hue > p["food_hue_wrap_min"]))
        & (sat > p["food_saturation_min"])
        & (val > p["food_value"][0])
        & (val < p["food_value"][1])
    )
    food = _open(food, 5)
    labels, sizes = _components(food)
    if len(sizes) > 1:
        largest = max(sizes[1:])
        keep = [
            i
            for i in range(1, len(sizes))
            if sizes[i] >= p["food_min_component_fraction"] * largest
        ]
        food = np.isin(labels, keep)
    food = _fill_holes(_close(food, 7))

    grey = np.asarray(work.convert("L").filter(ImageFilter.GaussianBlur(p["edge_blur"])))
    grad_y, grad_x = np.gradient(grey.astype(np.float32))
    edge = np.hypot(grad_x, grad_y) > p["edge_threshold"]
    bright = (sat < p["plate_saturation_max"]) & (val > p["plate_value_min"])
    inner, outer = p["plate_seed_ring_px"]
    ring = _morph(food, outer, "dilate") & ~_morph(food, inner, "dilate")
    labels, _ = _components(bright & ~edge & ~food)
    plate = np.isin(labels, [i for i in np.unique(labels[ring]) if i])
    plate = _open(_close(plate, 3), 11)
    plate = _fill_holes(_hull(plate | food) & (bright | food)) | food

    return Masks(food=_full(food, size), plate=_full(plate, size))


def _full(mask: np.ndarray, size) -> np.ndarray:
    resized = Image.fromarray(mask.astype(np.uint8) * 255).resize(size, Image.NEAREST)
    return np.asarray(resized) > 127


def _box_mean(values: np.ndarray, window: int) -> np.ndarray:
    radius = window // 2
    padded = np.pad(values.astype(np.float64), ((radius + 1, radius), (radius + 1, radius)), "edge")
    total = padded.cumsum(0).cumsum(1)
    return (
        total[window:, window:]
        - total[:-window, window:]
        - total[window:, :-window]
        + total[:-window, :-window]
    ) / (window * window)


def _plate_contrast(image: Image.Image) -> Masks:
    p = PLATE_CONTRAST
    size = image.size
    work = image.convert("RGB")
    work.thumbnail((WORK_EDGE, WORK_EDGE))
    width, height = work.size
    hsv = np.asarray(work.convert("HSV")).astype(np.int16)
    sat, val = hsv[..., 1], hsv[..., 2]
    raw = np.asarray(work.convert("LAB"))
    light = raw[..., 0].astype(np.float32)
    chroma_ab = raw[..., 1:].view(np.int8).astype(np.float32)  # Pillow stores a*, b* as int8

    grey = np.asarray(work.convert("L").filter(ImageFilter.GaussianBlur(p["edge_blur"])))
    grad_y, grad_x = np.gradient(grey.astype(np.float32))
    edge = np.hypot(grad_x, grad_y) > p["edge_threshold"]
    bright = (sat < p["plate_saturation_max"]) & (val > p["plate_value_min"])
    labels, sizes = _components(bright & ~edge)
    rows, cols = np.mgrid[:height, :width]
    best, score = 0, -1.0
    for label in range(1, len(sizes)):
        if sizes[label] < p["plate_min_area_fraction"] * height * width:
            continue
        member = labels == label
        offset = np.hypot(rows[member].mean() / height - 0.5, cols[member].mean() / width - 0.5)
        value = sizes[label] * (1 - min(1.0, 2 * offset))
        if value > score:
            best, score = label, value
    if not best:
        empty = np.zeros((size[1], size[0]), bool)
        return Masks(food=empty, plate=empty)
    plate_pixels = _open(_close(labels == best, 3), 11)
    reference = np.median(chroma_ab[plate_pixels], axis=0)
    inner = _morph(_hull(plate_pixels), p["inner_margin_px"], "erode")
    chroma = np.linalg.norm(chroma_ab - reference, axis=-1)
    weight = plate_pixels.astype(np.float64)
    window = p["local_plate_window_px"]
    local = _box_mean(light * weight, window) / np.maximum(_box_mean(weight, window), 1e-3)
    darker = local - light > p["darker_threshold"]
    food = _open(inner & ((chroma > p["chroma_threshold"]) | darker), 5)
    area = height * width
    labels, sizes = _components(food)
    big = [i for i in range(1, len(sizes)) if sizes[i] >= p["food_min_component_fraction"] * area]
    food = _close(np.isin(labels, big), 5)
    holes, sizes = _components(_fill_holes(food) & ~food)
    small = [i for i in range(1, len(sizes)) if sizes[i] < p["fill_holes_max_fraction"] * area]
    food = food | np.isin(holes, small)
    plate = _fill_holes(_hull(plate_pixels | food) & (bright | food)) | food
    return Masks(food=_full(food, size), plate=_full(plate, size))


def save_png(mask: np.ndarray, path) -> None:
    """COLMAP convention: white keeps features, black drops them."""
    Image.fromarray(mask.astype(np.uint8) * 255).save(path, format="PNG")


def overlay(image: Image.Image, food: np.ndarray, plate: np.ndarray) -> Image.Image:
    """What the engine keeps: food in full colour, plate dimmed, background dark grey.

    A view of the saved masks for people; the reconstruction itself never sees this image.
    """
    rgb = np.asarray(image.convert("RGB"))
    if food.shape != rgb.shape[:2] or plate.shape != rgb.shape[:2]:
        raise ValueError("Mask and photo sizes differ.")
    grey = rgb.mean(axis=2, keepdims=True).astype(np.uint16)
    out = (grey // 4 + 24).astype(np.uint8).repeat(3, axis=2)
    plate_only = plate & ~food
    out[plate_only] = (rgb[plate_only].astype(np.uint16) * 2 // 5 + 60).astype(np.uint8)
    out[food] = rgb[food]
    edge = food & ~(
        np.roll(food, 1, 0) & np.roll(food, -1, 0) & np.roll(food, 1, 1) & np.roll(food, -1, 1)
    )
    edge = edge | np.roll(edge, 1, 0) | np.roll(edge, 1, 1)
    out[edge] = (64, 220, 120)
    return Image.fromarray(out)


def lookup(mask: np.ndarray, xy) -> bool:
    x, y = int(round(xy[0])), int(round(xy[1]))
    return 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] and bool(mask[y, x])


def label_points(rec, food: dict, plate: dict) -> dict[int, str]:
    """Majority label of each 3D point over its observed 2D detections."""
    labels = {}
    for pid, point in rec.points3D.items():
        votes = {"food": 0, "plate": 0, "background": 0}
        for element in point.track.elements:
            image = rec.images[element.image_id]
            xy = image.points2D[element.point2D_idx].xy
            if lookup(food[image.name], xy):
                votes["food"] += 1
            elif lookup(plate[image.name], xy):
                votes["plate"] += 1
            else:
                votes["background"] += 1
        labels[pid] = max(votes, key=lambda k: (votes[k], k == "food", k == "plate"))
    return labels
