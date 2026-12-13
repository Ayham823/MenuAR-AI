"""Triangulate observed matches with already-qualified E02 camera poses."""

from dataclasses import dataclass
from math import dist, hypot, sqrt

from ai.contracts.core import ArtifactRef, number, require, validate_payload
from ai.contracts.spatial import Frame, SpatialResult, Vec3


@dataclass(frozen=True, slots=True)
class PixelMatch:
    view: SpatialResult
    pixel: tuple[float, float]


@dataclass(frozen=True, slots=True)
class SparsePoint:
    frame: Frame
    position: Vec3
    original_views: tuple[ArtifactRef, ...]
    calibration: tuple[ArtifactRef, ...]
    reprojection_px: tuple[float, ...]


def _solve(matrix, target) -> Vec3:
    augmented = [row + [value] for row, value in zip(matrix, target, strict=True)]
    for k in range(3):
        i = max(range(k, 3), key=lambda i: abs(augmented[i][k]))
        require(abs(augmented[i][k]) > 1e-10, "insufficient ray geometry")
        augmented[i], augmented[k] = augmented[k], augmented[i]
        pivot = augmented[k][k]
        augmented[k] = [v / pivot for v in augmented[k]]
        for i in range(3):
            if i != k:
                factor = augmented[i][k]
                augmented[i] = [
                    own - factor * pivot_row
                    for own, pivot_row in zip(augmented[i], augmented[k], strict=True)
                ]
    return tuple(row[3] for row in augmented)


def triangulate(matches: tuple[PixelMatch, ...], *, max_reprojection_px: float) -> SparsePoint:
    """Fit one point from two views or refine it using a third observed match."""
    number(max_reprojection_px, "reprojection threshold", minimum=0)
    require(2 <= len(matches) <= 3, "two or three calibrated views are required")
    rays = []
    originals = []
    calibrations = []
    identifiers = set()
    frame = None
    matrix = [[0.0] * 3 for _ in range(3)]
    target = [0.0] * 3
    for match in matches:
        validate_payload(match, PixelMatch)
        view = match.view
        event = view.assessment.event
        require(view.assessment.accepted_for_reconstruction, "ineligible camera view")
        obs = view.observation.value
        intrinsics = obs.intrinsics.value
        pose = obs.pose.value
        require(intrinsics is not None and pose is not None, "camera evidence unavailable")
        require(pose.camera.identifier == event.image_id, "pose and capture identity differ")
        require(frame is None or pose.session == frame, "camera views use different frames")
        frame = pose.session
        require(
            event.image_id not in identifiers and event.original.sha256 not in originals,
            "camera views must have distinct observed sources",
        )
        identifiers.add(event.image_id)
        originals.append(event.original.sha256)
        calibrations.append(intrinsics.calibration)
        u, v = match.pixel
        require(
            0 <= u < intrinsics.grid.width_px and 0 <= v < intrinsics.grid.height_px,
            "feature outside the calibrated image grid",
        )
        camera = intrinsics.unproject_z(u, v, 1.0)
        # Rotation only. Subtracting a large translation from a transformed ray can lose precision.
        direction = tuple(
            sum(a * b for a, b in zip(row, camera, strict=True)) for row in pose.rotation
        )
        norm = sqrt(sum(x * x for x in direction))
        unit = tuple(x / norm for x in direction)
        require(
            all(dist(pose.translation, prior[0].translation) > 1e-8 for prior in rays),
            "camera centres must differ",
        )
        for i in range(3):
            for j in range(3):
                coeff = float(i == j) - unit[i] * unit[j]
                matrix[i][j] += coeff
                target[i] += coeff * pose.translation[j]
        rays.append((pose, intrinsics, u, v))

    point = _solve(matrix, target)
    errors = []
    for pose, intrinsics, u, v in rays:
        offset = tuple(point[i] - pose.translation[i] for i in range(3))
        x, y, z = (
            sum(a * b for a, b in zip(col, offset, strict=True))
            for col in zip(*pose.rotation, strict=True)
        )
        require(z > 0, "triangulated point is behind the camera")
        error = hypot(
            intrinsics.fx_px * x / z + intrinsics.cx_px - u,
            intrinsics.fy_px * y / z + intrinsics.cy_px - v,
        )
        require(error <= max_reprojection_px, "correspondence fails reprojection threshold")
        errors.append(error)
    return SparsePoint(
        frame,
        point,
        tuple(m.view.assessment.event.original for m in matches),
        tuple(calibrations),
        tuple(errors),
    )
