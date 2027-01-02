"""What the photos themselves show: food, technical quality and the limits that follow from both.

The measuring is ``ai/capture_check.py``, ``ai/food_view.py`` and ``ai/capture_limits.py``. This file
only calls them for the photos of a capture, one at a time and after the answer for a new photo is
out, so that nobody waits for it. The results travel with the next observation. Outlines stay in
memory and are never written.
"""

from __future__ import annotations

import sys
import time
from hashlib import sha256
from pathlib import Path

import contract
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ai import capture_check, capture_limits, food_view

FORMAT = "menuar.e06-perception.v1"
LOWEST = 22.0  # degrees; below about 18 the sheet is too flat in the photo to be read
MOST = 12  # outlines used for the size of the food, spread over the capture
STEP = 5.0  # mm; 3 takes five times as long and moves the length by about 1 mm


def constraints(
    now: int, measured: dict | None = None, operational=None
) -> contract.PhysicalConstraints:
    """The height from which the sheet can be read, and what was measured beyond that."""
    values = dict(measured or dict(coordinateFrame="sheet_z_up_mm", timestamp=now))
    values["elevationLimits"] = dict(low=LOWEST, high=90)
    values["measuredRestrictions"] = [
        "sheet_unreadable_when_lower",
        *values.get("measuredRestrictions", []),
    ]
    values["operationalLimits"] = {**values.get("operationalLimits", {}), **(operational or {})}
    return contract.PhysicalConstraints(**values)


class Perception:
    """The photos of one capture. ``places``: digest -> (R, t, K, dist, size), renewed by the observer."""

    def __init__(self, ident: str):
        self.ident = ident
        self.photos: dict[str, dict] = {}
        self.size: dict = dict(knowledge="unknown", reason="too_few_photos")
        self.points = None  # (n, 3) float32, sheet_z_up_mm: skin of the largest shape allowed
        self.limits: dict | None = None
        self.seconds: float | None = None  # for the size
        self.written: tuple = ()  # the photos that the stored record is about
        self._used: tuple = ()

    def missing(self, digests: list[str]) -> str | None:
        """The next photo to look at, the newest first."""
        return next((d for d in reversed(digests) if d not in self.photos), None)

    def add(self, digest: str, jpeg: bytes, markers: dict, place: tuple | None) -> None:
        R, t, K, dist = place[:4] if place else (None,) * 4
        got = capture_check.observe(
            jpeg, f"i{digest[:16]}", "food", markers=markers, pose=place and (R, t), K=K, dist=dist,
            sheet_required=True,
        )  # fmt: skip
        food, quality = got["foodObservation"], got["frameQuality"]
        self.photos[digest] = dict(
            food=food and contract.FoodObservation(**food),
            quality=contract.FrameQuality(**quality),
            details=got["details"],
            # an unsure outline may hold the table, and then the size would be the table's
            mask=got["mask"] if food and (food["confidence"] or 0) >= capture_check.SURE else None,
        )

    def measure(self, digests: list[str], places: dict[str, tuple]) -> None:
        """Size of the food and the distances that it allows, from all photos that have a place."""
        ready = tuple(d for d in digests if d in places and d in self.photos)
        good = [d for d in ready if self.photos[d]["mask"] is not None]
        before = len(self._used)
        if not ready or ready == self._used or 3 < before <= len(ready) < 1.25 * before:
            return  # one more photo among many changes little
        self._used, began = ready, time.perf_counter()
        if len(good) > MOST:
            good = [good[round(i)] for i in np.linspace(0, len(good) - 1, MOST)]
        seen = [food_view.Seen(self.photos[d]["mask"], *places[d][:4]) for d in good]
        self.size = food_view.solid(seen, step=STEP, points=True)
        self.points = self.size.pop("points_mm", None)
        _, _, K, _, size = places[ready[-1]]
        stands = [tuple(-places[d][0].T @ places[d][1]) for d in ready]
        self.limits = capture_limits.limits(size, K, food=self.size, positions=stands)
        self.seconds = round(time.perf_counter() - began, 3)

    def geometry(self) -> contract.PartialGeometry | None:
        """Names the estimated shape. The points stay in memory and are not written."""
        if self.points is None:
            return None
        return contract.PartialGeometry(
            coordinateFrame="sheet_z_up_mm",
            source="estimated_from_food_outlines",
            points=len(self.points),
            sha256=sha256(self.points.astype("<f4").tobytes()).hexdigest(),
        )

    def newest(self, digests: list[str]) -> dict:
        """The last photo that was looked at. ``imageId`` in it names the photo."""
        found = next((self.photos[d] for d in reversed(digests) if d in self.photos), None)
        return dict(
            foodObservation=found and found["food"], frameQuality=found and found["quality"]
        )

    def record(self, digests: list[str]) -> dict:
        rows = []
        for i, d in enumerate(digests):
            if found := self.photos.get(d):
                rows.append(
                    dict(
                        id=str(i), digest=d, details=found["details"],
                        food=found["food"] and found["food"].model_dump(mode="json"),
                        quality=found["quality"].model_dump(mode="json"),
                    )
                )  # fmt: skip
        return dict(format=FORMAT, id=self.ident, photos=rows, size=self.size, limits=self.limits,
                    sizeSeconds=self.seconds)  # fmt: skip
