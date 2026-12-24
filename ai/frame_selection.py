"""Pick photos that add a viewpoint: drop repeats, prefer the sharper of two repeats, flag gaps.

Level L15 found that half of the frames used for bread and olives showed one unmoved view. The
measure is image motion between a photo and the last kept one: Lucas-Kanade tracks that return
to their start, as a share of the photo width. The 80th percentile is used because a turntable
rig leaves the background still. No pose, model or weight is needed.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

VERSION = "frame-selection-v1"
WIDTH = 640


@dataclass(frozen=True)
class Limits:
    repeat: float = 0.005  # below this share of the width the camera has not moved
    lost: float = 0.35  # below this share of surviving tracks the overlap is doubtful


def working_copy(image: np.ndarray) -> np.ndarray:
    import cv2

    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY) if image.ndim == 3 else image
    size = (WIDTH, round(gray.shape[0] * WIDTH / gray.shape[1]))
    return cv2.resize(gray, size, interpolation=cv2.INTER_AREA)


def sharpness(gray: np.ndarray) -> float:
    import cv2

    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def motion(first: np.ndarray, second: np.ndarray) -> tuple[float, float]:
    """``(motion as a share of the width, share of tracks that survive)``."""
    import cv2

    start = cv2.goodFeaturesToTrack(first, 1500, 0.01, 5)
    if start is None or len(start) < 20:
        return 0.0, 0.0
    options = {"winSize": (21, 21), "maxLevel": 4}
    there, ok, _ = cv2.calcOpticalFlowPyrLK(first, second, start, None, **options)
    back, ok_back, _ = cv2.calcOpticalFlowPyrLK(second, first, there, None, **options)
    error = np.linalg.norm((start - back).reshape(-1, 2), axis=1)
    kept = (ok.ravel() > 0) & (ok_back.ravel() > 0) & (error < 1)
    if kept.sum() < 20:
        return float("inf"), float(kept.mean())
    length = np.linalg.norm((there - start).reshape(-1, 2), axis=1)[kept]
    return float(np.percentile(length, 80) / first.shape[1]), float(kept.mean())


def select(images: list[np.ndarray], limits: Limits = Limits()) -> list[dict]:
    """One row per photo in order: ``kept``, ``repeat`` or ``kept`` with ``gap`` set."""
    gray = [working_copy(image) for image in images]
    sharp = [sharpness(g) for g in gray]
    rows = []
    last = None
    for i, current in enumerate(gray):
        row = {"index": i, "sharpness": round(sharp[i], 1), "state": "kept", "gap": False}
        if last is not None:
            moved, survived = motion(gray[last], current)
            row |= {"motion": round(moved, 5), "tracks_kept": round(survived, 3)}
            if moved < limits.repeat:
                if sharp[i] > 1.1 * sharp[last]:
                    rows[last]["state"] = "repeat"
                    last = i
                else:
                    row["state"] = "repeat"
            else:
                row["gap"] = survived < limits.lost
                last = i
        else:
            last = i
        rows.append(row)
    return rows
