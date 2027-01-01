"""What lens, sheet and food size allow for a photo (``capture-limits-v1``).

Limits only, in the shape of ``PhysicalConstraints`` in ``integration/e06/contract.py``. They say from
where a whole, readable photo is possible at all. They rate no view and name none. What nobody
measured stays null: obstacles, the room around the table and the nearest focus distance.
"""

from __future__ import annotations

from time import time

import numpy as np

from capture import sheet

VERSION = "capture-limits-v1"
MARGIN = 0.04  # of each half of the photo stays free around the food
MARKER_PX = 20.0  # side of a marker from which the detector reads it; 18 px are 3 px a cell


def field_of_view(size, K) -> dict:
    """Degrees across the photo, and its size in pixels."""
    w, h = size
    return {
        "widthPx": float(w),
        "heightPx": float(h),
        "horizontalFovDeg": round(float(np.degrees(2 * np.arctan(w / 2 / K[0][0]))), 2),
        "verticalFovDeg": round(float(np.degrees(2 * np.arctan(h / 2 / K[1][1]))), 2),
    }


def nearest(reach_mm: float, height_mm: float, size, K) -> float:
    """Distance from the food's middle at which all of it fits, from every side.

    The food is taken as a ball around its middle, and the camera points at that middle.
    """
    half = (1 - MARGIN) * min(size[0] / 2 / K[0][0], size[1] / 2 / K[1][1])
    ball = float(np.hypot(reach_mm, height_mm / 2))
    return ball / np.sin(np.arctan(half))


def farthest(size, K) -> float:
    """Distance at which a sheet marker seen head on is still large enough to be read."""
    return float(K[0][0]) * sheet.MARKER_MM / MARKER_PX


def limits(
    size,
    K,
    *,
    food: dict | None = None,
    positions=(),
    operational: dict | None = None,
    now: int | None = None,
) -> dict:
    """``food`` is the result of ``ai.food_view.solid``; ``positions`` are measured camera places."""
    known = bool(food) and food.get("knowledge") == "estimated"
    low, high, notes = None, farthest(size, K), []
    if known:
        low = nearest(food["reach_mm"], food["height_mm_at_most"], size, K)
        notes.append("whole_food_needs_distance")
    notes.append("markers_need_size")
    fits = low is not None and low <= high
    if low is not None and not fits:
        notes.append("food_and_markers_do_not_fit_together")
    return {
        "coordinateFrame": "sheet_z_up_mm",
        "observableWorkspace": [[round(float(v), 1) for v in p] for p in positions] or None,
        "distanceLimits": {"low": round(low, 1), "high": round(high, 1)} if fits else None,
        "elevationLimits": None,
        "blockedAzimuths": [],
        "cameraCapabilities": field_of_view(size, K),
        "detectedObstacles": None,
        "measuredRestrictions": notes,
        "operationalLimits": dict(operational or {}),
        "confidence": None,
        "timestamp": int(time() * 1000) if now is None else now,
    }
