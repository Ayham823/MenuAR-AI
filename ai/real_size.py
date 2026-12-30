"""Real size of a finished model from a printed square marker that lay beside the food.

Works after any engine that leaves a camera trace, so the pinned engines stay as they are. The
result is ``estimated`` at best: only a second, independent measurement can confirm it.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np

FORMAT = "menuar.real-size.v1"
VERSION = "real-size-v1"


@dataclass(frozen=True)
class Limits:
    views: int = 4  # photos in which the marker must be read
    turn: float = 15.0  # degrees between the two most different of these views
    side_px: float = 20.0  # smaller markers are not used
    off_px: float = 2.0  # a photo whose corners land further away is dropped
    spread: float = 0.03  # largest disagreement between the sides of the square


def corners_in(cameras, marker_id: int, limits: Limits) -> list[tuple]:
    """``(camera, 4 x 2 corners)`` for each photo that shows this marker exactly once."""
    import cv2

    from ai.surface import marker_detector

    detector, seen = marker_detector(), []
    for camera in cameras:
        found, ids, _ = detector.detectMarkers(cv2.cvtColor(camera.image, cv2.COLOR_RGB2GRAY))
        quads = [] if ids is None else [q for q, i in zip(found, ids.ravel()) if i == marker_id]
        if len(quads) == 1:
            quad = quads[0].reshape(4, 2).astype(float)
            if np.linalg.norm(quad - np.roll(quad, 1, 0), axis=1).min() >= limits.side_px:
                seen.append((camera, quad))
    return seen


def square_of(seen, limits: Limits) -> tuple[np.ndarray, list]:
    """The marker's corners in camera space, without the photos that contradict the others."""
    from ai.surface import triangulate

    while True:
        square = np.array([triangulate([(c, q[k]) for c, q in seen]) for k in range(4)])
        off = [np.linalg.norm(c.project(square)[0] - q, axis=1).max() for c, q in seen]
        worst = int(np.argmax(off))
        if off[worst] <= limits.off_px or len(seen) <= limits.views:
            return square, off
        seen.pop(worst)


def measure(cameras, side_mm: float, marker_id: int = 0, limits: Limits = Limits()) -> dict:
    """Metres for one unit of the cameras' space, or the reason why there is no scale."""
    if not (np.isfinite(side_mm) and 10 <= side_mm <= 500):
        raise ValueError("the marker side must be 10 to 500 mm")
    result = {
        "format": FORMAT,
        "version": VERSION,
        "status": "needs_calibration",
        "reason": None,
        "marker_id": marker_id,
        "marker_mm": float(side_mm),
        "limits": asdict(limits),
    }
    seen = corners_in(cameras, marker_id, limits)
    result["photos_with_marker"] = len(seen)
    if len(seen) < limits.views:
        return result | {"reason": "marker_not_seen_enough"}
    square, off = square_of(seen, limits)
    rays = np.array([c.centre - square.mean(axis=0) for c, _ in seen])
    rays /= np.linalg.norm(rays, axis=1)[:, None]
    turn = float(np.degrees(np.arccos(np.clip(rays @ rays.T, -1, 1).min())))
    sides = np.linalg.norm(square - np.roll(square, -1, axis=0), axis=1)
    diagonals = np.linalg.norm(square[:2] - square[2:], axis=1) / np.sqrt(2)
    lengths = np.concatenate([sides, diagonals])
    spread = float(np.ptp(lengths) / lengths.mean())
    result |= {
        "photos_used": len(seen),
        "corner_error_px": round(float(max(off)), 2),
        "view_turn_degrees": round(turn, 1),
        "spread": round(spread, 4),
    }
    if turn < limits.turn:
        return result | {"reason": "marker_seen_from_one_side"}
    if max(off) > limits.off_px or not spread <= limits.spread:
        return result | {"reason": "marker_does_not_fit"}
    return result | {
        "status": "estimated",
        "metres_per_unit": float(side_mm / 1000 / sides.mean()),
    }


def measure_run(output: Path, glb: Path, side_mm: float, marker_id: int = 0) -> dict:
    """Scale of one finished run, with the factor and the size of its display model."""
    import cv2

    from ai.geometry_check import load_trace
    from ai.textured_ar import read_glb

    cameras, matrix = load_trace(output / "trace.npz")
    result = measure(cameras, side_mm, marker_id)
    if result["status"] != "estimated":
        return result
    # the trace's matrix turns and scales the display model into the cameras' space
    factor = result["metres_per_unit"] * float(np.cbrt(np.linalg.det(matrix[:3, :3])))
    points = read_glb(glb.read_bytes())["positions"].astype(float) * factor
    # the display model may be turned anyhow, so its own axes say nothing about length and width
    sides = cv2.minAreaRect(points[:, [0, 2]].astype(np.float32))[1]
    size = max(sides), min(sides), np.ptp(points[:, 1])
    return result | {
        "display_factor": factor,
        "dimensions_m": [round(float(v), 4) for v in size],
    }


def resize(glb: Path, factor: float, folder: Path, name: str) -> dict:
    """Write ``name.glb`` and ``name.usdz`` at real size. The original stays as it is."""
    from ai import textured_ar

    if not (np.isfinite(factor) and factor > 0):
        raise ValueError("the factor must be positive")
    targets = {kind: folder / f"{name}.{kind}" for kind in ("glb", "usdz")}
    if any(path.exists() for path in targets.values()):
        raise FileExistsError(f"{name} already exists; models are never replaced")
    model = textured_ar.read_glb(glb.read_bytes())
    positions = (model["positions"].astype(float) * factor).astype(np.float32)
    surface = positions, model["faces"], model["uvs"], model["texture"]
    data = {
        "glb": textured_ar.glb(*surface, orm_jpeg=model["orm"]),
        "usdz": textured_ar.usdz(*surface, orm_jpeg=model["orm"]),
    }
    for made in (textured_ar.read_glb(data["glb"]), textured_ar.read_usdz(data["usdz"])):
        if (
            not np.array_equal(made["faces"], model["faces"])
            or made["texture"] != model["texture"]
            or np.abs(made["positions"] - positions).max() > 1e-5
            or np.abs(made["uvs"] - model["uvs"]).max() > 1e-5
        ):
            raise RuntimeError("the resized model differs from the original")
    for kind, path in targets.items():
        with path.open("xb") as file:
            file.write(data[kind])
    return {
        kind: {
            "name": path.name,
            "sha256": sha256(data[kind]).hexdigest(),
            "bytes": len(data[kind]),
        }
        for kind, path in targets.items()
    }
