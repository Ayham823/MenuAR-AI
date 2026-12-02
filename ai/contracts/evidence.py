"""Capture evidence, execution resource metadata and explicit lineage."""

from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.capture import CaptureAssessment, CaptureDisposition, MaskRef
from ai.contracts.core import (
    V1,
    ArtifactRef,
    ContractVersion,
    Envelope,
    Evidence,
    Observation,
    count,
    number,
    require,
    text,
    validate_payload,
)
from ai.contracts.decision import DecisionOutput
from ai.contracts.reconstruction import (
    MetricAssessment,
    PreviewPhase,
    QualityReport,
    ReconstructionState,
    ReconstructionUpdate,
)
from ai.contracts.spatial import SpatialObservation
from ai.registry import ConfigPin, EngineId, ModelKey

IMAGE_EVIDENCE_SCHEMA = "capture.image_evidence"


class DatasetPartition(StrEnum):
    SYNTHETIC_FIXTURE = "synthetic_fixture"
    DEVELOPMENT = "development"
    TRAIN = "train"
    VALIDATION = "validation"
    LOCKED_TEST = "locked_test"


@dataclass(frozen=True, slots=True)
class DatasetPin:
    manifest: ArtifactRef
    partition: DatasetPartition

    def __post_init__(self) -> None:
        require(isinstance(self.partition, DatasetPartition), "invalid dataset partition")


@dataclass(frozen=True, slots=True)
class ModelUse:
    model: ModelKey
    implementation: ArtifactRef
    weights: Evidence[tuple[ArtifactRef, ...]]


@dataclass(frozen=True, slots=True)
class EngineExecution:
    engine: EngineId
    registration_id: str
    adapter_id: str
    contract_version: ContractVersion

    def __post_init__(self) -> None:
        require(isinstance(self.engine, EngineId), "invalid executed engine")
        text(self.registration_id, "model registration ID")
        text(self.adapter_id, "executed adapter ID")
        require(
            isinstance(self.contract_version, ContractVersion), "invalid engine contract version"
        )


@dataclass(frozen=True, slots=True)
class ExecutionTrace:
    configuration_id: str
    engines: tuple[EngineExecution, ...]

    def __post_init__(self) -> None:
        text(self.configuration_id, "configuration registration ID")
        require(1 <= len(self.engines) <= len(EngineId), "invalid executed engine count")
        require(
            len({item.engine for item in self.engines}) == len(self.engines), "duplicate engine"
        )


@dataclass(frozen=True, slots=True)
class RunLineage:
    job_id: str
    attempt: int
    code_revision: str
    environment: ArtifactRef
    configuration: ConfigPin
    models: tuple[ModelUse, ...]
    dataset: Evidence[DatasetPin]
    experiment_id: Evidence[str]
    execution: ExecutionTrace | None = None

    def __post_init__(self) -> None:
        text(self.job_id, "job ID")
        count(self.attempt, "job attempt", minimum=1)
        text(self.code_revision, "code revision")
        if self.execution is not None:
            require(
                len(self.models) == len(self.execution.engines), "execution model count mismatch"
            )
        if self.experiment_id.value is not None:
            text(self.experiment_id.value, "experiment ID")


@dataclass(frozen=True, slots=True)
class RuntimeTrace:
    elapsed_s: Observation[float]
    peak_ram_bytes: Observation[int]
    peak_vram_bytes: Observation[int]

    def __post_init__(self) -> None:
        if self.elapsed_s.value is not None:
            number(self.elapsed_s.value, "elapsed seconds", minimum=0)
        for trace in (self.peak_ram_bytes, self.peak_vram_bytes):
            if trace.value is not None:
                count(trace.value, "memory bytes")


@dataclass(frozen=True, slots=True)
class HumanCorrection:
    actor_id: str
    reason: str
    prior: ArtifactRef
    replacement: ArtifactRef

    def __post_init__(self) -> None:
        text(self.actor_id, "correction actor")
        text(self.reason, "correction reason")
        require(
            self.prior != self.replacement,
            "correction must retain distinct prior and new artifacts",
        )


class ImageOutcome(StrEnum):
    REJECTED = "rejected"
    COLLECTED = "collected"
    IMPROVED = "improved"
    UNCHANGED = "unchanged"
    REGRESSED = "regressed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class ImageEvidence:
    assessment: CaptureAssessment
    lineage: RunLineage
    outcome: ImageOutcome
    outcome_reason: str
    screening_checks: Evidence[ArtifactRef]
    preprocessed: Evidence[ArtifactRef]
    masks: Evidence[tuple[MaskRef, ...]]
    spatial: Evidence[SpatialObservation]
    angle_deg: Observation[tuple[float, float]]
    before: Evidence[ReconstructionState]
    after: Evidence[ReconstructionState]
    metric: Evidence[MetricAssessment]
    quality: Evidence[QualityReport]
    material: Evidence[tuple[ArtifactRef, ...]]
    decision: Evidence[DecisionOutput]
    resources: Evidence[RuntimeTrace]
    corrections: tuple[HumanCorrection, ...] = ()

    def __post_init__(self) -> None:
        require(isinstance(self.outcome, ImageOutcome), "invalid image outcome")
        text(self.outcome_reason, "image outcome reason")
        event = self.assessment.event
        if self.angle_deg.value is not None:
            require(len(self.angle_deg.value) == 2, "angle needs azimuth and elevation")
            for angle in self.angle_deg.value:
                number(angle, "camera angle in degrees")
        for mask in self.masks.value or ():
            mask.check_registration(event, self.preprocessed.value)
        if self.spatial.value is not None:
            require(
                self.spatial.value.registered_image in (event.original, self.preprocessed.value),
                "spatial observation refers to an unrelated image",
            )
        for state in (self.before.value, self.after.value):
            require(
                state is None or state.session_id == event.session_id,
                "evidence state belongs to another session",
            )
        if self.outcome in (ImageOutcome.REJECTED, ImageOutcome.FAILED):
            if self.outcome is ImageOutcome.REJECTED:
                require(
                    self.assessment.disposition is CaptureDisposition.REJECTED,
                    "rejected evidence requires a rejection",
                )
            require(
                self.after.value is None or self.after.value == self.before.value,
                "rejection or failure cannot advance the committed state",
            )
        else:
            require(
                self.assessment.accepted_for_reconstruction
                and self.spatial.value is not None
                and self.before.value is not None
                and self.after.value is not None,
                "successful evidence needs spatial acceptance and before/after states",
            )
            ReconstructionUpdate(self.assessment, self.before.value, self.after.value)
            require(
                (self.outcome is ImageOutcome.COLLECTED)
                == (self.after.value.phase is PreviewPhase.COLLECTING),
                "collection and preview evidence need the corresponding outcome",
            )
        for report in (self.metric.value, self.quality.value):
            if report is not None:
                require(report.state == self.after.value, "report and recorded state differ")
        if self.decision.value is not None:
            require(self.decision.value.capture == self.assessment, "decision capture mismatch")

    def envelope(self) -> Envelope["ImageEvidence"]:
        validate_payload(self, ImageEvidence)
        return Envelope(IMAGE_EVIDENCE_SCHEMA, V1, self)
