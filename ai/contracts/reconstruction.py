"""Version-independent payload shapes for reconstruction, metric scale and quality."""

from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.capture import CaptureAssessment
from ai.contracts.core import ArtifactRef, Observation, count, number, require, text
from ai.contracts.spatial import CameraPose, Frame, FrameKind, SpatialResult


class PreviewPhase(StrEnum):
    COLLECTING = "collecting"
    PREVIEW = "preview"


@dataclass(frozen=True, slots=True)
class ReconstructionState:
    session_id: str
    revision: int
    accepted_image_ids: tuple[str, ...]
    frame: Frame
    phase: PreviewPhase
    geometry: Observation[ArtifactRef]
    preview_criteria_evidence: ArtifactRef | None = None
    checkpoint: ArtifactRef | None = None

    def __post_init__(self) -> None:
        text(self.session_id, "session ID")
        count(self.revision, "reconstruction revision")
        require(self.frame.kind is FrameKind.SESSION, "reconstruction needs a session frame")
        require(isinstance(self.phase, PreviewPhase), "invalid preview phase")
        if self.revision == 0:
            require(
                not self.accepted_image_ids and self.checkpoint is None,
                "initial state has no prior checkpoint or accepted images",
            )
        else:
            require(
                bool(self.accepted_image_ids) and self.checkpoint is not None,
                "revised state requires accepted images and a checkpoint",
            )
        for image_id in self.accepted_image_ids:
            text(image_id, "accepted image ID")
        require(
            len(set(self.accepted_image_ids)) == len(self.accepted_image_ids), "duplicate image"
        )
        if self.phase is PreviewPhase.PREVIEW:
            require(
                bool(self.accepted_image_ids)
                and self.geometry.value is not None
                and self.preview_criteria_evidence is not None,
                "preview requires accepted views, geometry and criteria evidence",
            )
        else:
            require(
                self.geometry.value is None and self.preview_criteria_evidence is None,
                "collecting state cannot publish preview geometry",
            )


@dataclass(frozen=True, slots=True)
class ReconstructionInput:
    spatial: SpatialResult
    before: ReconstructionState

    def __post_init__(self) -> None:
        require(
            self.spatial.assessment.accepted_for_reconstruction,
            "reconstruction requires E02 acceptance",
        )
        require(
            self.spatial.assessment.event.session_id == self.before.session_id, "session mismatch"
        )
        require(
            self.spatial.assessment.event.image_id not in self.before.accepted_image_ids,
            "image already applied",
        )
        pose: CameraPose | None = self.spatial.observation.value.pose.value
        require(
            pose is not None and pose.session == self.before.frame,
            "pose and reconstruction frames differ",
        )


@dataclass(frozen=True, slots=True)
class ReconstructionUpdate:
    assessment: CaptureAssessment
    before: ReconstructionState
    after: ReconstructionState

    def __post_init__(self) -> None:
        require(
            self.assessment.accepted_for_reconstruction, "rejected captures cannot advance state"
        )
        event = self.assessment.event
        require(
            event.session_id == self.before.session_id == self.after.session_id,
            "update must stay in one session",
        )
        require(self.after.revision == self.before.revision + 1, "update must advance one revision")
        require(self.before.frame == self.after.frame, "implicit frame or unit change is forbidden")
        require(self.before.checkpoint != self.after.checkpoint, "update needs a new checkpoint")
        require(
            self.after.accepted_image_ids == (*self.before.accepted_image_ids, event.image_id),
            "update must append exactly its accepted image",
        )
        if self.before.phase is PreviewPhase.PREVIEW:
            require(
                self.after.phase is PreviewPhase.PREVIEW,
                "a valid preview must be retained for recovery",
            )


def check_confidence(value: Observation[float], label: str = "confidence") -> None:
    if value.value is not None:
        number(value.value, label, minimum=0)
        require(value.value <= 1, f"{label} cannot exceed 1")


class ScaleSourceKind(StrEnum):
    LEARNED = "learned"
    CALIBRATED_DEPTH = "calibrated_depth"
    KNOWN_REFERENCE = "known_reference"


@dataclass(frozen=True, slots=True)
class ScaleSource:
    kind: ScaleSourceKind
    metres_per_scene_unit: Observation[float]
    independent_reference: ArtifactRef | None = None

    def __post_init__(self) -> None:
        require(isinstance(self.kind, ScaleSourceKind), "unknown scale source")
        if self.metres_per_scene_unit.value is not None:
            number(self.metres_per_scene_unit.value, "source scale", minimum=0)
            require(self.metres_per_scene_unit.value > 0, "source scale must be positive")
        if self.kind is ScaleSourceKind.LEARNED:
            require(
                self.independent_reference is None, "learned scale is not an independent reference"
            )


@dataclass(frozen=True, slots=True)
class MetricInput:
    update: ReconstructionUpdate
    references: tuple[ScaleSource, ...]


class MetricStatus(StrEnum):
    NEEDS_CALIBRATION = "needs_calibration"
    ESTIMATED = "estimated"
    VERIFIED = "verified"


@dataclass(frozen=True, slots=True)
class MetricAssessment:
    state: ReconstructionState
    status: MetricStatus
    sources: tuple[ScaleSource, ...]
    metres_per_scene_unit: Observation[float]
    confidence: Observation[float]
    consistency: Observation[ArtifactRef]
    dimensions_m: Observation[tuple[float, float, float]]
    volume_m3: Observation[float]

    def __post_init__(self) -> None:
        require(isinstance(self.status, MetricStatus), "invalid metric status")
        factor = self.metres_per_scene_unit.value
        if factor is not None:
            number(factor, "scale", minimum=0)
            require(factor > 0, "scale must be positive")
        if self.dimensions_m.value is not None:
            require(
                len(self.dimensions_m.value) == 3,
                "dimensions need ordered length, width and height",
            )
            for dimension in self.dimensions_m.value:
                number(dimension, "dimension in metres", minimum=0)
        if self.volume_m3.value is not None:
            number(self.volume_m3.value, "volume in cubic metres", minimum=0)
        check_confidence(self.confidence, "scale confidence")
        if self.status is MetricStatus.ESTIMATED:
            require(
                factor is not None and bool(self.sources),
                "estimated scale needs a factor and a source",
            )
        if self.status is MetricStatus.VERIFIED:
            require(
                self.state.phase is PreviewPhase.PREVIEW
                and factor is not None
                and self.dimensions_m.value is not None
                and self.consistency.value is not None
                and self.confidence.value is not None,
                "verified scale needs preview, factor, dimensions, confidence and consistency evidence",
            )
            require(
                any(
                    s.independent_reference is not None
                    and s.metres_per_scene_unit.value is not None
                    for s in self.sources
                ),
                "verified scale needs an independent reference",
            )


class RegionSupport(StrEnum):
    OBSERVED = "observed"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class RegionEvidence:
    region_id: str
    support: RegionSupport
    image_ids: tuple[str, ...]
    reason: str

    def __post_init__(self) -> None:
        text(self.region_id, "region ID")
        require(isinstance(self.support, RegionSupport), "invalid region support")
        text(self.reason, "region evidence explanation")
        if self.support is RegionSupport.OBSERVED:
            require(bool(self.image_ids), "observed regions need image evidence")
        for image_id in self.image_ids:
            text(image_id, "supporting image ID")


@dataclass(frozen=True, slots=True)
class ConfidenceDimensions:
    geometry: Observation[float]
    scale: Observation[float]
    texture: Observation[float]
    semantic: Observation[float]
    camera: Observation[float]
    observation: Observation[float]
    model: Observation[float]

    def __post_init__(self) -> None:
        for score in (
            self.geometry,
            self.scale,
            self.texture,
            self.semantic,
            self.camera,
            self.observation,
            self.model,
        ):
            check_confidence(score)


@dataclass(frozen=True, slots=True)
class QualityInput:
    update: ReconstructionUpdate
    metric: MetricAssessment

    def __post_init__(self) -> None:
        require(self.update.after == self.metric.state, "quality inputs refer to different states")


@dataclass(frozen=True, slots=True)
class QualityReport:
    state: ReconstructionState
    confidence: ConfidenceDimensions
    coverage_fraction: Observation[float]
    regions: tuple[RegionEvidence, ...]
    component_checks: Observation[ArtifactRef]
    calibration: Observation[ArtifactRef]
    out_of_distribution: Observation[bool]

    def __post_init__(self) -> None:
        check_confidence(self.coverage_fraction, "coverage fraction")
        if self.out_of_distribution.value is not None:
            require(type(self.out_of_distribution.value) is bool, "OOD indicator must be Boolean")
        for region in self.regions:
            require(
                set(region.image_ids) <= set(self.state.accepted_image_ids),
                "region cites an image outside the reconstruction",
            )
