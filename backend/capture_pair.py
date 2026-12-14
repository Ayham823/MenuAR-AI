"""Transient two-view screening for the Research workspace."""

from base64 import b64decode
from binascii import Error
from threading import Lock

from pydantic import Field

from backend.errors import Fault
from backend.schemas import Command

MAX_EDGE = 512
_worker = Lock()


class Raster(Command):
    width: int = Field(ge=24, le=MAX_EDGE)
    height: int = Field(ge=24, le=MAX_EDGE)
    pixels: str = Field(min_length=1, max_length=4 * ((MAX_EDGE**2 + 2) // 3))

    def samples(self):
        try:
            body = b64decode(self.pixels, validate=True)
        except (ValueError, Error) as error:
            raise Fault(422, "capture_pair_invalid_pixels") from error
        if len(body) != self.width * self.height:
            raise Fault(422, "capture_pair_invalid_pixels")
        return body


class Pair(Command):
    views: list[Raster] = Field(min_length=2, max_length=2)


def _fundamental(left, right):
    import torch

    from ai.multiview import _null_vector

    def normalize(points):
        centre = points.mean(dim=0)
        scale = (2.0**0.5) / (points - centre).norm(dim=1).mean().clamp_min(1e-8)
        transform = torch.eye(3, dtype=points.dtype)
        transform[0, 0] = transform[1, 1] = scale
        transform[:2, 2] = -centre * scale
        homogeneous = torch.nn.functional.pad(points, (0, 1), value=1)
        return homogeneous @ transform.T, transform

    a, ta = normalize(left[:, :2])
    b, tb = normalize(right[:, :2])
    design = (b[:, :, None] * a[:, None, :]).reshape(-1, 9)
    vector = _null_vector(design, 8)
    if vector is None:
        return None
    u, values, vh = torch.linalg.svd(vector.reshape(3, 3))
    values[-1] = 0
    return tb.T @ u @ torch.diag(values) @ vh @ ta


def _consistent(matches, views):
    from ai.contracts.core import ContractError
    from ai.multiview import _epipolar, _homogeneous, _robust, _tensor

    if len(matches) < 12:
        return []
    coordinates = tuple(_homogeneous(_tensor(points)) for points in zip(*matches, strict=True))
    try:
        _, mask = _robust(coordinates, 8, _fundamental, _epipolar, 2.0, 0)
    except ContractError:
        return []
    indices = mask.nonzero().flatten().tolist()
    if len(indices) < 12:
        return []
    for side, grid in enumerate(views):
        occupied = {
            (int(matches[i][side][0] * 4 / grid.width), int(matches[i][side][1] * 4 / grid.height))
            for i in indices
        }
        if len(occupied) < 4:
            return []
    return indices


def screen(pair: Pair):
    """Compute pixel observations and a conservative epipolar screen without camera intrinsics."""
    first, second = (view.samples() for view in pair.views)
    if first == second and pair.views[0].width == pair.views[1].width:
        raise Fault(422, "capture_pair_duplicate_pixels")
    if not _worker.acquire(blocking=False):
        raise Fault(429, "capture_pair_busy")
    try:
        import torch

        from ai.incremental import FEATURE_PROFILE, describe, match_descriptors

        rasters = [
            torch.frombuffer(bytearray(body), dtype=torch.uint8).reshape(view.height, view.width)
            for body, view in zip((first, second), pair.views, strict=True)
        ]
        features = [describe(image.float() / 255) for image in rasters]
        matches = match_descriptors(*features)
        indices = set(_consistent(matches, pair.views))
        views = [
            {
                "width_px": view.width,
                "height_px": view.height,
                "mean_luma": round(float(raster.float().mean()), 2),
                "dark_fraction": round(float((raster < 35).float().mean()), 4),
                "bright_fraction": round(float((raster > 225).float().mean()), 4),
                "corners": len(feature[0]),
            }
            for view, raster, feature in zip(pair.views, rasters, features, strict=True)
        ]
        return {
            "profile": FEATURE_PROFILE,
            "calibration": "unverified",
            "status": "calibration_required" if indices else "more_overlap_required",
            "views": views,
            "tentative_matches": len(matches),
            "supported_matches": len(indices),
            "pairs": [
                {"pixels": pixels, "supported": index in indices}
                for index, pixels in enumerate(matches)
            ],
        }
    finally:
        _worker.release()
