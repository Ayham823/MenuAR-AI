"""Camera calibration, named coordinate frames and image-registered depth."""

from dataclasses import dataclass
from enum import StrEnum
from math import isclose, sqrt

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureGate,
    CaptureScreen,
    ImageGrid,
)
from ai.contracts.core import ArtifactRef, Observation, number, require, text

Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]


def vector(values: Vec3, label: str) -> None:
    require(len(values) == 3, f"{label} must have three elements")
    for value in values:
        number(value, label)


class LengthUnit(StrEnum):
    METRE = "m"
    CENTIMETRE = "cm"
    MILLIMETRE = "mm"
    SCENE = "scene_unit"

    def metres(self, value: float) -> float:
        number(value, "length")
        require(self is not LengthUnit.SCENE, "scene units require explicit metric scale evidence")
        return (
            value
            * {LengthUnit.METRE: 1.0, LengthUnit.CENTIMETRE: 0.01, LengthUnit.MILLIMETRE: 0.001}[
                self
            ]
        )


class FrameKind(StrEnum):
    CAMERA = "camera_right_down_forward"
    SESSION = "session_right_handed_y_up"


@dataclass(frozen=True, slots=True)
class Frame:
    identifier: str
    kind: FrameKind
    unit: LengthUnit

    def __post_init__(self) -> None:
        text(self.identifier, "frame ID")
        require(isinstance(self.kind, FrameKind), "invalid axis convention")
        require(
            self.unit in (LengthUnit.METRE, LengthUnit.SCENE) and isinstance(self.unit, LengthUnit),
            "canonical frame units must be metre or scene unit",
        )


@dataclass(frozen=True, slots=True)
class PinholeIntrinsics:
    grid: ImageGrid
    fx_px: float
    fy_px: float
    cx_px: float
    cy_px: float
    calibration: ArtifactRef

    def __post_init__(self) -> None:
        for value in (self.fx_px, self.fy_px, self.cx_px, self.cy_px):
            number(value, "intrinsic parameter")
        require(self.fx_px > 0 and self.fy_px > 0, "focal lengths must be positive")

    def unproject_z(self, u_px: float, v_px: float, z: float) -> Vec3:
        number(u_px, "pixel u")
        number(v_px, "pixel v")
        number(z, "camera depth", minimum=0)
        require(z > 0, "camera depth must be positive")
        return ((u_px - self.cx_px) * z / self.fx_px, (v_px - self.cy_px) * z / self.fy_px, z)


@dataclass(frozen=True, slots=True)
class CameraPose:
    camera: Frame
    session: Frame
    rotation: Mat3
    translation: Vec3

    def __post_init__(self) -> None:
        require(
            self.camera.kind is FrameKind.CAMERA and self.session.kind is FrameKind.SESSION,
            "pose must map camera to session axes",
        )
        require(self.camera.identifier != self.session.identifier, "pose frames must be distinct")
        require(self.camera.unit is self.session.unit, "rigid pose frames must share length units")
        vector(self.translation, "translation")
        require(len(self.rotation) == 3, "rotation must have three rows")
        a, b, c = self.rotation
        for row in self.rotation:
            vector(row, "rotation row")
        for i, left in enumerate(self.rotation):
            for j, right in enumerate(self.rotation):
                dot = sum(x * y for x, y in zip(left, right, strict=True))
                require(
                    isclose(dot, float(i == j), rel_tol=0.0, abs_tol=1e-6),
                    "rotation rows must be orthonormal",
                )
        determinant = (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        )
        require(isclose(determinant, 1.0, abs_tol=1e-6), "rotation must preserve handedness")

    def to_session(self, point: Vec3) -> Vec3:
        vector(point, "camera point")
        x, y, z = (
            sum(r * v for r, v in zip(row, point, strict=True)) + offset
            for row, offset in zip(self.rotation, self.translation, strict=True)
        )
        return (x, y, z)


class DepthKind(StrEnum):
    CAMERA_Z = "camera_z"
    RAY_RANGE = "ray_range"


@dataclass(frozen=True, slots=True)
class DepthRef:
    raster: ArtifactRef
    registered_image: ArtifactRef
    camera: Frame
    grid: ImageGrid
    kind: DepthKind
    unit: LengthUnit
    validity_mask: ArtifactRef

    def __post_init__(self) -> None:
        require(isinstance(self.kind, DepthKind), "invalid depth kind")
        require(self.camera.kind is FrameKind.CAMERA, "depth requires a camera frame")
        require(isinstance(self.unit, LengthUnit), "invalid depth unit")
        require(
            (self.unit is LengthUnit.SCENE) == (self.camera.unit is LengthUnit.SCENE),
            "depth and camera may not mix metric and scene units",
        )

    def to_camera_point(
        self, intrinsics: PinholeIntrinsics, u: float, v: float, sample: float
    ) -> Vec3:
        require(self.grid == intrinsics.grid, "depth grid does not match intrinsics")
        number(u, "depth pixel u")
        number(v, "depth pixel v")
        require(
            0 <= u < self.grid.width_px and 0 <= v < self.grid.height_px, "pixel outside depth grid"
        )
        number(sample, "depth sample", minimum=0)
        require(sample > 0, "invalid depth must be excluded by the validity mask")
        z = sample if self.unit is LengthUnit.SCENE else self.unit.metres(sample)
        if self.kind is DepthKind.RAY_RANGE:
            x, y, _ = intrinsics.unproject_z(u, v, 1)
            z /= sqrt(x * x + y * y + 1)
        return intrinsics.unproject_z(u, v, z)


@dataclass(frozen=True, slots=True)
class SpatialObservation:
    registered_image: ArtifactRef
    intrinsics: Observation[PinholeIntrinsics]
    pose: Observation[CameraPose]
    depth: Observation[DepthRef]
    correspondence: Observation[ArtifactRef]
    occlusion_and_change: Observation[ArtifactRef]

    def __post_init__(self) -> None:
        depth = self.depth.value
        if depth is not None:
            require(
                depth.registered_image == self.registered_image, "depth refers to a different image"
            )
            if self.intrinsics.value is not None:
                require(depth.grid == self.intrinsics.value.grid, "depth and camera grids differ")
            if self.pose.value is not None:
                require(
                    depth.camera == self.pose.value.camera, "depth and pose camera frames differ"
                )


@dataclass(frozen=True, slots=True)
class SpatialResult:
    assessment: CaptureAssessment
    observation: Observation[SpatialObservation]

    def __post_init__(self) -> None:
        require(
            self.assessment.gate is CaptureGate.SPATIAL, "spatial result requires an E02 decision"
        )
        if self.assessment.accepted_for_reconstruction:
            value = self.observation.value
            require(
                value is not None
                and value.pose.value is not None
                and value.intrinsics.value is not None,
                "spatial acceptance requires a pose and calibration",
            )


@dataclass(frozen=True, slots=True)
class SpatialInput:
    screen: CaptureScreen
    session_frame: Frame
    prior_views: tuple[SpatialResult, ...] = ()

    def __post_init__(self) -> None:
        require(
            self.screen.assessment.disposition is CaptureDisposition.ACCEPTED,
            "E02 requires admission by capture screening",
        )
        require(
            self.session_frame.kind is FrameKind.SESSION, "spatial intake requires a session frame"
        )
        event = self.screen.assessment.event
        seen = {event.image_id}
        for prior in self.prior_views:
            previous = prior.assessment.event
            require(
                prior.assessment.accepted_for_reconstruction
                and previous.session_id == event.session_id
                and previous.sequence < event.sequence
                and previous.image_id not in seen,
                "prior spatial context needs distinct earlier accepted views from this session",
            )
            require(
                prior.observation.value.pose.value.session == self.session_frame,
                "prior view uses a different session frame",
            )
            seen.add(previous.image_id)

    def matches_result(self, result: SpatialResult) -> bool:
        event = self.screen.assessment.event
        if result.assessment.event != event:
            return False
        observation = result.observation.value
        if observation is None:
            return True
        if observation.registered_image not in (event.original, self.screen.preprocessed.value):
            return False
        if (
            observation.registered_image == event.original
            and observation.intrinsics.value is not None
        ):
            if observation.intrinsics.value.grid != event.grid:
                return False
        return (
            observation.pose.value is None or observation.pose.value.session == self.session_frame
        )
