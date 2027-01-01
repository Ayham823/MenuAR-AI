"""Coordinates between the product and the planner. One place, no guesses.

object   planner frame: origin at the object reference, +Z up, azimuth from +X towards +Y
sheet    ``capture.sheet`` frame in millimetres, origin at the middle of the sheet, +Z up
display  frame of the product's GLB files: +Y up, origin under the food; its unit is not a length
camera   x right, y down, z forward (OpenCV)

``sheet`` and ``object`` differ by a shift only. ``display`` to ``object`` is a turn about X.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

DISPLAY_TO_OBJECT = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])


@dataclass(frozen=True)
class Station:
    """Where a camera stands around the object."""

    az: float
    el: float
    distance: float
    unit: str  # "mm" or "display"
    off_axis: float  # degrees between the optical axis and the direction to the object
    position: tuple = ()
    orientation: tuple = ()  # rows of R, frame to camera

    def view(self, ident: str) -> dict:
        return dict(id=ident, az=self.az, el=self.el)


def station(R, t, *, reference=(0.0, 0.0, 0.0), unit="mm") -> Station | None:
    """From a world-to-camera pose whose world is Z up. None below the plane of the reference."""
    R, t = np.asarray(R, float), np.asarray(t, float)
    out = -R.T @ t - np.asarray(reference, float)
    distance = float(np.linalg.norm(out))
    if not np.isfinite(distance) or distance == 0 or out[2] < 0:
        return None
    flat = float(np.hypot(out[0], out[1]))
    az = 0.0 if flat == 0 else float(np.degrees(np.arctan2(out[1], out[0])) % 360)
    el = float(np.degrees(np.arctan2(out[2], flat)))
    cosine = np.clip(R[2] @ (-out / distance), -1, 1)
    # a value just below 0 becomes 360.0 after the modulo
    return Station(
        az % 360 if az < 360 else 0.0, el, distance, unit, float(np.degrees(np.arccos(cosine))),
        tuple((-R.T @ t).tolist()), tuple(tuple(row) for row in R.tolist()),
    )  # fmt: skip


def from_display(display_to_world, R, t) -> tuple[np.ndarray, np.ndarray]:
    """Pose of a camera of ``trace.npz`` in the object frame, in display units.

    ``R, t`` take the engine's world to the camera; ``display_to_world`` is a similarity.
    """
    M = np.asarray(display_to_world, float)
    scale = np.cbrt(np.linalg.det(M[:3, :3]))
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("display_to_world is not a similarity")
    turn = M[:3, :3] / scale
    if not np.allclose(turn @ turn.T, np.eye(3), atol=1e-5):
        raise ValueError("display_to_world is not a similarity")
    return np.asarray(R) @ turn @ DISPLAY_TO_OBJECT.T, (np.asarray(R) @ M[:3, 3] + t) / scale


def direction(az: float, el: float) -> np.ndarray:
    a, e = np.radians([az, el])
    return np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])


def move(now: Station, az: float, el: float) -> dict:
    """How a person who faces the food gets from ``now`` to a view.

    Azimuth grows anticlockwise from above, which is to the person's right.
    """
    turn = (az - now.az + 180) % 360 - 180
    if max(now.el, el) > 85:  # above the food the azimuth means nothing
        turn = 0.0
    apart = np.degrees(np.arccos(np.clip(direction(now.az, now.el) @ direction(az, el), -1, 1)))
    return dict(
        side="right" if turn > 0 else "left" if turn < 0 else "none",
        turnDeg=round(abs(turn), 1),
        height="higher" if el > now.el else "lower" if el < now.el else "same",
        riseDeg=round(abs(el - now.el), 1),
        apartDeg=round(float(apart), 1),
    )
