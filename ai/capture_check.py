"""Technical quality of one photo, and what camera, sheet and room allow (``capture-check-v1``).

``observe`` is the one call for a photo. Its results have the shape of ``FoodObservation`` and
``FrameQuality`` in ``integration/e06/contract.py``. Nothing here says which photo would help most.

Refusals are facts: unreadable, too small, almost black or white, no detail at all, a repeat, food
that leaves the photo, and a missing sheet where the session needs it. Everything less certain is a
warning.
"""

from __future__ import annotations

from hashlib import sha256
from time import perf_counter, time

import numpy as np

from ai import food_view

VERSION = "capture-check-v1"
SHORT_EDGE = 480  # pixels; the smallest photo that the engines were run with is 480 wide
# the limits of ``backend.product_quality``; tests keep the two alike
DARK, BRIGHT, BLURRED, SOFT = 20, 240, 2.5, 8.0
SOFT_EDGE = 0.005  # marker edge width as a share of the short side: 3.6 px at 720 px
NEAR_EDGE = 0.02  # free space around the food, share of the short side
SMALL_FOOD = 0.05  # of the photo
OFF_CENTRE = 0.25  # of the photo's diagonal
GLARE = 0.03  # share of the food's pixels that are blown out
SURE = 0.6  # confidence from which an outline may refuse a photo


def _exposure(mean: float) -> tuple[str, bool]:
    word = "under" if mean < 45 else "over" if mean > 215 else "good"
    return word, not DARK <= mean <= BRIGHT


def _decode(jpeg: bytes):
    import cv2

    return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR) if jpeg else None


def _box(mask) -> dict:
    rows, cols = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    return {
        "x": float(cols[0]),
        "y": float(rows[0]),
        "width": float(cols[-1] - cols[0] + 1),
        "height": float(rows[-1] - rows[0] + 1),
    }


def _on_sheet(mask, pose, K, dist) -> list[float] | None:
    """Where the ray through the middle of the outline meets the sheet, in millimetres."""
    import cv2

    R, t = np.asarray(pose[0], float), np.asarray(pose[1], float)
    spot = np.array([[food_view.middle(mask)]], float)
    ray = np.append(cv2.undistortPoints(spot, np.asarray(K, float), dist)[0, 0], 1.0) @ R
    centre = -R.T @ t
    if ray[2] >= -1e-6 or centre[2] <= 0:
        return None
    hit = centre - ray * (centre[2] / ray[2])
    return [round(float(hit[0]), 1), round(float(hit[1]), 1), 0.0]


def observe(
    jpeg: bytes,
    image_id: str,
    food_id: str,
    *,
    markers: dict | None = None,
    pose: tuple | None = None,
    K=None,
    dist=None,
    sheet_required: bool = False,
    capture_type: str = "complete",
    repeat: bool | None = None,
    motion: float | None = None,
    tracking_confidence: float | None = None,
    now: int | None = None,
) -> dict:
    """``{"foodObservation", "frameQuality", "mask", "details"}`` of one stored photo.

    ``markers``  corners from ``capture.sheet.detect``; looked for here when None
    ``pose``     ``(R, t)`` sheet to camera in millimetres, with ``K`` and ``dist``; optional
    ``sheet_required``  the session needs a place for every photo, so a photo without the sheet fails
    ``repeat``   what the product already found out against the earlier photo
    """
    import cv2

    from ai.frame_selection import sharpness, working_copy
    from capture import sheet

    start, now = perf_counter(), int(time() * 1000) if now is None else now
    bgr = _decode(jpeg)
    quality = dict(
        imageId=image_id,
        sharpness=None,
        motion=motion,
        exposure=None,
        clipping=None,
        visibility=None,
        occlusion=None,
        duplication=repeat,
        trackingConfidence=tracking_confidence,
        captureType=capture_type,
        accepted=False,
        rejectionReasons=[],
        warnings=[],
        processingTime=0.0,
    )
    refused, warned = quality["rejectionReasons"], quality["warnings"]

    def finish(food=None, mask=None, **details):
        quality["accepted"] = not refused
        quality["processingTime"] = round(1000 * (perf_counter() - start), 1)
        return dict(foodObservation=food, frameQuality=quality, mask=mask, details=details)

    if bgr is None:
        refused.append("unreadable_photo")
        return finish()
    grey = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    short = min(grey.shape)
    if short < SHORT_EDGE:
        refused.append("resolution_too_low")
    mean = float(grey.mean())
    quality["exposure"], unusable = _exposure(mean)
    if unusable:
        refused.append("too_dark" if mean < DARK else "too_bright")
    elif quality["exposure"] != "good":
        warned.append("light_is_poor")
    quality["sharpness"] = round(sharpness(working_copy(grey)), 2)
    if quality["sharpness"] < BLURRED:
        refused.append("blurred")
    elif quality["sharpness"] < SOFT:
        warned.append("little_detail")
    if repeat:
        refused.append("duplicate_photo")

    if markers is None:
        markers = sheet.detect(grey)
    count = sum(m in sheet.CENTRES for m in markers)
    edge = sheet.edge_quality(grey, markers)
    if edge and edge["blur_px"] / short > SOFT_EDGE:
        warned.append("edges_are_soft")
    if sheet_required and count < 2:
        refused.append("sheet_not_visible")

    lens = np.zeros(5) if dist is None else np.asarray(dist, float)
    view = food_view.find(bgr, markers)
    details = dict(
        method=view.method,
        markers=count,
        marker_edge_px=None if edge is None else round(edge["blur_px"], 2),
        version=VERSION,
    )
    food = dict(
        foodId=food_id,
        category=None,
        imageId=image_id,
        boundingBox=None,
        segmentationMask=None,
        visibleComponents=None,
        center=None,
        centerFrame=None,
        measuredDimensions=None,
        observedHeight=None,
        shapeDescriptors=None,
        textureDescriptors=None,
        confidence=view.confidence,
        timestamp=now,
    )
    if view.mask is None:
        details["reason"] = view.reason
        warned.append("food_not_found")
        return finish(food, None, **details)
    mask = view.mask
    food["boundingBox"] = _box(mask)
    food["shapeDescriptors"], food["textureDescriptors"] = food_view.look(bgr, mask)
    food["segmentationMask"] = sha256(food_view.png(mask)).hexdigest()
    ends = food_view.cut_off(mask)
    details["cut_off"] = ends
    sure = view.confidence >= SURE
    if ends["clipped"]:
        # an unsure outline that reaches the edge may be table, so it only warns
        quality["clipping"] = True if sure else None
        if capture_type == "complete":
            (refused if sure else warned).append("food_cut_off" if sure else "food_may_be_cut_off")
    elif sure:
        quality["clipping"] = False
        box = food["boundingBox"]
        room = min(
            box["x"],
            box["y"],
            mask.shape[1] - box["x"] - box["width"],
            mask.shape[0] - box["y"] - box["height"],
        )
        if room < NEAR_EDGE * short and capture_type == "complete":
            warned.append("food_close_to_edge")
    else:
        warned.append("food_edge_unknown")
    if sure:
        x, y = food_view.middle(mask)
        h, w = mask.shape
        if np.hypot(x - w / 2, y - h / 2) > OFF_CENTRE * np.hypot(w, h):
            warned.append("food_off_centre")
        if mask.mean() < SMALL_FOOD:
            warned.append("food_is_small")
    if food["textureDescriptors"]["highlightShare"] > GLARE:
        warned.append("strong_reflections")
    if pose is not None and K is not None and not ends["clipped"] and sure:
        food["center"] = _on_sheet(mask, pose, K, lens)
        food["centerFrame"] = "sheet_z_up_mm" if food["center"] else None
    return finish(food, mask, **details)
