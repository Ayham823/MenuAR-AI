"""Version-independent payload shapes for reconstruction, metric scale and quality."""

from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.capture import CaptureAssessment
from ai.contracts.core import ArtifactRef, Knowledge, Observation, count, number, require, text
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
        require(
            type(self.accepted_image_ids) is tuple
            and self.revision == len(self.accepted_image_ids),
            "reconstruction revision must equal the number of accepted images",
        )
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
                len(self.accepted_image_ids) >= 2,
                "multi-view preview requires at least two distinct accepted images",
            )
            require(
                self.geometry.value is not None and self.preview_criteria_evidence is not None,
                "preview requires geometry and criteria evidence",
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
class PhysicalScaleReference:
    kind: ScaleSourceKind
    artifact: ArtifactRef

    def __post_init__(self) -> None:
        require(
            self.kind is ScaleSourceKind.KNOWN_REFERENCE
            or self.kind is ScaleSourceKind.CALIBRATED_DEPTH,
            "physical scale reference needs a known measurement or calibrated depth",
        )
        require(type(self.artifact) is ArtifactRef, "physical scale reference needs an artifact")


def _check_scale_estimate(estimate: Observation[float]) -> None:
    if estimate.value is not None:
        require(estimate.knowledge is Knowledge.ESTIMATED, "derived scale must be an estimate")
        number(estimate.value, "scale", minimum=0)
        require(estimate.value > 0, "scale must be positive")


@dataclass(frozen=True, slots=True)
class ScaleSource:
    kind: ScaleSourceKind
    metres_per_scene_unit: Observation[float]
    independent_reference: PhysicalScaleReference | None = None

    def __post_init__(self) -> None:
        require(isinstance(self.kind, ScaleSourceKind), "unknown scale source")
        _check_scale_estimate(self.metres_per_scene_unit)
        reference = self.independent_reference
        if self.kind is ScaleSourceKind.LEARNED:
            require(reference is None, "learned scale cannot declare an independent reference")
        else:
            require(
                type(reference) is PhysicalScaleReference and reference.kind is self.kind,
                "physical scale source must link a reference of the same kind",
            )
            if self.metres_per_scene_unit.value is not None:
                require(
                    reference.artifact in self.metres_per_scene_unit.sources,
                    "physical scale estimate must cite its reference artifact",
                )


@dataclass(frozen=True, slots=True)
class MetricInput:
    update: ReconstructionUpdate
    references: tuple[PhysicalScaleReference, ...]

    def __post_init__(self) -> None:
        require(
            type(self.references) is tuple
            and all(type(reference) is PhysicalScaleReference for reference in self.references),
            "metric inputs must supply physical references separately from estimates",
        )
        require(
            len({reference.artifact.identifier for reference in self.references})
            == len(self.references),
            "supplied physical reference IDs must be unique",
        )

    def matches_result(self, metric: "MetricAssessment") -> bool:
        return metric.state == self.update.after and all(
            source.independent_reference is None or source.independent_reference in self.references
            for source in metric.sources
        )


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
        _check_scale_estimate(self.metres_per_scene_unit)
        usable_sources = tuple(
            source for source in self.sources if source.metres_per_scene_unit.value is not None
        )
        if factor is not None:
            evidence = set(self.metres_per_scene_unit.sources)
            require(
                any(
                    evidence.intersection(source.metres_per_scene_unit.sources)
                    for source in usable_sources
                ),
                "combined scale estimate must cite evidence from a usable scale source",
            )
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
                factor is not None,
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
            physical_evidence = {
                source.independent_reference.artifact
                for source in usable_sources
                if source.independent_reference is not None
            }
            require(
                bool(
                    physical_evidence.intersection(
                        self.metres_per_scene_unit.sources, self.consistency.sources
                    )
                ),
                "verified scale and consistency must cite the same usable physical reference",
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
