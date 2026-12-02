"""Authored Stage 09 adapters. Every spatial value here is a fixture value."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from struct import pack
from zlib import compress, crc32

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureEvent,
    CaptureGate,
    CaptureScreen,
    ImageGrid,
    MaskKind,
    MaskRef,
)
from ai.contracts.core import V1, ArtifactRef, ContractVersion, Knowledge, Observation
from ai.contracts.decision import Action, ActionOption, DecisionInput, DecisionOutput
from ai.contracts.reconstruction import (
    ConfidenceDimensions,
    MetricAssessment,
    MetricInput,
    MetricStatus,
    PreviewPhase,
    QualityInput,
    QualityReport,
    ReconstructionInput,
    ReconstructionState,
    ReconstructionUpdate,
    RegionEvidence,
    RegionSupport,
)
from ai.contracts.spatial import (
    CameraPose,
    Frame,
    FrameKind,
    LengthUnit,
    PinholeIntrinsics,
    SpatialInput,
    SpatialObservation,
    SpatialResult,
)
from ai.engine import EngineContext
from ai.registry import EngineId

GRID = ImageGrid(8, 6)
FIXTURE_VIEWS = 3
UNKNOWN = Observation.unknown("This synthetic workflow supplies no observation for this field")
ROTATION = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0))


@dataclass(frozen=True, slots=True)
class FixtureAdapter[I, O]:
    engine: EngineId
    adapter_id: str
    implementation: ArtifactRef
    apply: Callable[[I], O]
    contract_version: ContractVersion = V1

    def process(self, payload: I, context: EngineContext) -> O:
        return self.apply(payload)


def fixture_png(sequence: int, *, mask: bool = False) -> bytes:
    """Generate a tiny real PNG without an imaging dependency."""

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return pack(">I", len(payload)) + kind + payload + pack(">I", crc32(kind + payload))

    rows = []
    for y in range(GRID.height_px):
        pixels = []
        for x in range(GRID.width_px):
            inside = 1 <= y <= 4 and sequence <= x <= sequence + 3
            pixels.append((255 if inside else 0) if mask else (200 if inside else 28))
        rows.append(b"\0" + bytes(pixels))
    header = pack(">IIBBBBB", GRID.width_px, GRID.height_px, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", compress(b"".join(rows)))
        + chunk(b"IEND", b"")
    )


def fixture_value[T](value: T, *sources: ArtifactRef) -> Observation[T]:
    return Observation(Knowledge.INFERRED, value, "Authored synthetic fixture", sources)


def screen(event: CaptureEvent, checks: ArtifactRef, mask: ArtifactRef | None) -> CaptureScreen:
    assessment = CaptureAssessment(
        event,
        CaptureGate.SCREENING,
        CaptureDisposition.ACCEPTED if mask else CaptureDisposition.REJECTED,
        "Authored admissible view" if mask else "Authored negative intake fixture",
    )
    return CaptureScreen(
        assessment,
        UNKNOWN,
        fixture_value((MaskRef(mask, event.original, GRID, MaskKind.FOREGROUND),), checks)
        if mask
        else UNKNOWN,
        fixture_value(checks, checks),
    )


def spatial(request: SpatialInput, calibration: ArtifactRef) -> SpatialResult:
    event = request.screen.assessment.event
    camera = Frame(event.image_id, FrameKind.CAMERA, LengthUnit.SCENE)
    pose = CameraPose(camera, request.session_frame, ROTATION, (event.sequence - 1.0, 0.0, 1.0))
    intrinsics = PinholeIntrinsics(GRID, 5.0, 5.0, 3.5, 2.5, calibration)
    observation = SpatialObservation(
        event.original,
        fixture_value(intrinsics, calibration),
        fixture_value(pose, calibration),
        UNKNOWN,
        UNKNOWN,
        UNKNOWN,
    )
    assessment = CaptureAssessment(
        event, CaptureGate.SPATIAL, CaptureDisposition.ACCEPTED, "Authored camera geometry"
    )
    return SpatialResult(assessment, fixture_value(observation, calibration))


def reconstruct(
    request: ReconstructionInput,
    checkpoint: ArtifactRef,
    geometry: ArtifactRef | None,
    criteria: ArtifactRef,
) -> ReconstructionUpdate:
    before = request.before
    assessment = request.spatial.assessment
    after = ReconstructionState(
        before.session_id,
        before.revision + 1,
        (*before.accepted_image_ids, assessment.event.image_id),
        before.frame,
        PreviewPhase.PREVIEW if geometry else PreviewPhase.COLLECTING,
        fixture_value(geometry, criteria) if geometry else UNKNOWN,
        criteria if geometry else None,
        checkpoint,
    )
    return ReconstructionUpdate(assessment, before, after)


def reconstruct_wide(
    request: ReconstructionInput,
    checkpoint: ArtifactRef,
    geometry: ArtifactRef | None,
    criteria: ArtifactRef,
) -> ReconstructionUpdate:
    update = reconstruct(request, checkpoint, geometry, criteria)
    if geometry is None:
        return update
    wide = Observation(Knowledge.INFERRED, geometry, "Authored wide-prism fixture", (criteria,))
    return replace(update, after=replace(update.after, geometry=wide))


def metric(request: MetricInput) -> MetricAssessment:
    return MetricAssessment(
        request.update.after, MetricStatus.NEEDS_CALIBRATION, (), *(UNKNOWN,) * 5
    )


def quality(request: QualityInput, checks: ArtifactRef) -> QualityReport:
    state = request.update.after
    return QualityReport(
        state,
        ConfidenceDimensions(*(UNKNOWN,) * 7),
        UNKNOWN,
        (RegionEvidence("authored-shape", RegionSupport.INFERRED, (), "Fixture construction"),),
        fixture_value(checks, checks),
        UNKNOWN,
        UNKNOWN,
    )


def decision(request: DecisionInput, checks: ArtifactRef, config: ArtifactRef) -> DecisionOutput:
    rejected = request.capture.disposition is CaptureDisposition.REJECTED
    selected = ActionOption(
        Action.RETAKE if rejected else Action.STOP_INCOMPLETE,
        "Authored rejection" if rejected else "Scientific stopping and view utility unavailable",
        UNKNOWN,
        (checks,),
    )
    return DecisionOutput(request.capture, config, selected, (), ())
