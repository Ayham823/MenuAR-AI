"""Synthetic identity, camera and session fixtures without local asset files."""

from datetime import UTC, datetime
from hashlib import sha256

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureEvent,
    CaptureGate,
    ImageGrid,
)
from ai.contracts.core import ArtifactRef, Knowledge, Observation
from ai.contracts.reconstruction import PreviewPhase, ReconstructionState, ReconstructionUpdate
from ai.contracts.spatial import (
    CameraPose,
    Frame,
    FrameKind,
    LengthUnit,
    PinholeIntrinsics,
    SpatialObservation,
    SpatialResult,
)

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
CAMERA = Frame("camera-1", FrameKind.CAMERA, LengthUnit.SCENE)
SESSION = Frame("session-frame", FrameKind.SESSION, LengthUnit.SCENE)
GRID = ImageGrid(8, 6)
UNKNOWN = Observation.unknown("Synthetic fixture has no evidence for this field")


def artifact(name: str) -> ArtifactRef:
    return ArtifactRef(name, sha256(name.encode()).hexdigest())


def estimated(value):
    return Observation(Knowledge.ESTIMATED, value, "synthetic construction", (artifact("method"),))


def event() -> CaptureEvent:
    return CaptureEvent(
        "session-1", "image-1", 1, datetime(2026, 12, 1, tzinfo=UTC), artifact("original"), GRID
    )


def spatial() -> SpatialResult:
    image = event()
    intrinsics = PinholeIntrinsics(GRID, 2, 2, 3, 2, artifact("calibration"))
    pose = CameraPose(CAMERA, SESSION, IDENTITY, (0, 0, 1))
    observation = SpatialObservation(
        image.original, estimated(intrinsics), estimated(pose), UNKNOWN, UNKNOWN, UNKNOWN
    )
    assessment = CaptureAssessment(
        image, CaptureGate.SPATIAL, CaptureDisposition.ACCEPTED, "Synthetic camera consistency"
    )
    return SpatialResult(assessment, estimated(observation))


def update(*, preview: bool = False) -> ReconstructionUpdate:
    before = ReconstructionState("session-1", 0, (), SESSION, PreviewPhase.COLLECTING, UNKNOWN)
    after = ReconstructionState(
        "session-1",
        1,
        ("image-1",),
        SESSION,
        PreviewPhase.PREVIEW if preview else PreviewPhase.COLLECTING,
        estimated(artifact("preview")) if preview else UNKNOWN,
        artifact("fixture-preview-criteria") if preview else None,
        artifact("fixture-preview-state" if preview else "fixture-collecting-state"),
    )
    return ReconstructionUpdate(spatial().assessment, before, after)
