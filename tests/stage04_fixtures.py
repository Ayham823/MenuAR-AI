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


def estimated(value, *sources):
    return Observation(
        Knowledge.ESTIMATED, value, "synthetic construction", sources or (artifact("method"),)
    )


def event(sequence: int = 1) -> CaptureEvent:
    return CaptureEvent(
        "session-1",
        f"image-{sequence}",
        sequence,
        datetime(2026, 12, 1, tzinfo=UTC),
        artifact("original" if sequence == 1 else f"original-{sequence}"),
        GRID,
    )


def spatial(sequence: int = 1) -> SpatialResult:
    image = event(sequence)
    intrinsics = PinholeIntrinsics(GRID, 2, 2, 3, 2, artifact("calibration"))
    pose = CameraPose(CAMERA, SESSION, IDENTITY, (sequence - 1, 0, 1))
    observation = SpatialObservation(
        image.original, estimated(intrinsics), estimated(pose), UNKNOWN, UNKNOWN, UNKNOWN
    )
    assessment = CaptureAssessment(
        image, CaptureGate.SPATIAL, CaptureDisposition.ACCEPTED, "Synthetic camera consistency"
    )
    return SpatialResult(assessment, estimated(observation))


def update(*, sequence: int = 1, preview: bool = False) -> ReconstructionUpdate:
    before = ReconstructionState(
        "session-1",
        sequence - 1,
        tuple(f"image-{index}" for index in range(1, sequence)),
        SESSION,
        PreviewPhase.COLLECTING,
        UNKNOWN,
        checkpoint=artifact(f"checkpoint-{sequence - 1}") if sequence > 1 else None,
    )
    after = ReconstructionState(
        "session-1",
        sequence,
        (*before.accepted_image_ids, f"image-{sequence}"),
        SESSION,
        PreviewPhase.PREVIEW if preview else PreviewPhase.COLLECTING,
        estimated(artifact("preview")) if preview else UNKNOWN,
        artifact("fixture-preview-criteria") if preview else None,
        artifact(f"checkpoint-{sequence}-preview" if preview else f"checkpoint-{sequence}"),
    )
    return ReconstructionUpdate(spatial(sequence).assessment, before, after)
