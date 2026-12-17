"""Training-free CPU food and plate masks for plated food photos (v2 candidate).

Colour rules find saturated warm food pixels; the plate grows from a ring around the food through
bright, low-saturation pixels stopped by image edges and is closed by a convex hull. Pure NumPy and
Pillow, deterministic, no learned weights. Tuned on one dish (dark bread, white plate); other foods
need their own reference masks before the result is trusted.
"""

from collections import deque
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

METHOD = "hsv-edge-hull-v1"
WORK_EDGE = 480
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
    labels = np.zeros(mask.shape, np.int32)
    sizes = [0]
    height, width = mask.shape
    for y0, x0 in zip(*np.nonzero(mask), strict=True):
        if labels[y0, x0]:
            continue
        label = len(sizes)
        labels[y0, x0] = label
        queue, size = deque([(y0, x0)]), 0
        while queue:
            y, x = queue.popleft()
            size += 1
            for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= yy < height and 0 <= xx < width and mask[yy, xx] and not labels[yy, xx]:
                    labels[yy, xx] = label
                    queue.append((yy, xx))
        sizes.append(size)
    return labels, sizes


def _morph(mask: np.ndarray, size: int, op: str) -> np.ndarray:
    image = Image.fromarray(mask.astype(np.uint8) * 255)
    rank = ImageFilter.MaxFilter(size) if op == "dilate" else ImageFilter.MinFilter(size)
    return np.asarray(image.filter(rank)) > 127


def _close(mask, size):
    return _morph(_morph(mask, size, "dilate"), size, "erode")


def _open(mask, size):
    return _morph(_morph(mask, size, "erode"), size, "dilate")


def _fill_holes(mask: np.ndarray) -> np.ndarray:
    labels, _ = _components(~mask)
    border = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    return mask | ~np.isin(labels, border)


def _hull(mask: np.ndarray) -> np.ndarray:
    points = sorted(set(zip(*np.nonzero(mask.T), strict=True)))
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


def segment(image: Image.Image) -> Masks:
    """Return full-resolution food and food+plate masks for an RGB image."""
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

    def full(mask):
        return (
            np.asarray(Image.fromarray(mask.astype(np.uint8) * 255).resize(size, Image.NEAREST))
            > 127
        )

    return Masks(food=full(food), plate=full(plate))


def save_png(mask: np.ndarray, path) -> None:
    """COLMAP convention: white keeps features, black drops them."""
    Image.fromarray(mask.astype(np.uint8) * 255).save(path, format="PNG")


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
