"""Image intake events, screening outcomes and image-aligned mask metadata."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from ai.contracts.core import ArtifactRef, Observation, count, require, text


@dataclass(frozen=True, slots=True)
class ImageGrid:
    width_px: int
    height_px: int

    def __post_init__(self) -> None:
        count(self.width_px, "image width", minimum=1)
        count(self.height_px, "image height", minimum=1)


@dataclass(frozen=True, slots=True)
class CaptureEvent:
    session_id: str
    image_id: str
    sequence: int
    captured_at: datetime
    original: ArtifactRef
    grid: ImageGrid

    def __post_init__(self) -> None:
        text(self.session_id, "session ID")
        text(self.image_id, "image ID")
        count(self.sequence, "image sequence", minimum=1)
        require(
            isinstance(self.captured_at, datetime) and self.captured_at.utcoffset() == timedelta(0),
            "capture time must include UTC offset",
        )


class CaptureDisposition(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class CaptureGate(StrEnum):
    SCREENING = "screening"
    SPATIAL = "spatial"


@dataclass(frozen=True, slots=True)
class CaptureAssessment:
    event: CaptureEvent
    gate: CaptureGate
    disposition: CaptureDisposition
    reason: str

    def __post_init__(self) -> None:
        require(isinstance(self.gate, CaptureGate), "invalid capture gate")
        require(isinstance(self.disposition, CaptureDisposition), "invalid capture disposition")
        text(self.reason, "capture assessment reason")

    @property
    def accepted_for_reconstruction(self) -> bool:
        return self.gate is CaptureGate.SPATIAL and self.disposition is CaptureDisposition.ACCEPTED


class MaskKind(StrEnum):
    FOREGROUND = "foreground"
    BACKGROUND = "background"
    COMPONENT = "component"


@dataclass(frozen=True, slots=True)
class MaskRef:
    raster: ArtifactRef
    registered_image: ArtifactRef
    grid: ImageGrid
    kind: MaskKind
    component_id: str | None = None

    def __post_init__(self) -> None:
        require(isinstance(self.kind, MaskKind), "invalid mask kind")
        if self.kind is MaskKind.COMPONENT:
            text(self.component_id, "component ID")
        else:
            require(self.component_id is None, "only component masks have a component ID")

    def check_registration(self, event: CaptureEvent, preprocessed: ArtifactRef | None) -> None:
        require(
            self.registered_image in (event.original, preprocessed),
            "mask refers to an unrelated image",
        )
        require(
            self.registered_image != event.original or self.grid == event.grid,
            "original-space mask grid differs",
        )


@dataclass(frozen=True, slots=True)
class CaptureScreen:
    assessment: CaptureAssessment
    preprocessed: Observation[ArtifactRef]
    masks: Observation[tuple[MaskRef, ...]]
    admission_checks: Observation[ArtifactRef]

    def __post_init__(self) -> None:
        require(self.assessment.gate is CaptureGate.SCREENING, "screening requires an E01 decision")
        for mask in self.masks.value or ():
            mask.check_registration(self.assessment.event, self.preprocessed.value)
