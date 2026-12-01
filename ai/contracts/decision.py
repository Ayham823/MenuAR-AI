"""FA-MONBV inputs and explainable action decisions."""

from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.capture import CaptureAssessment
from ai.contracts.core import ArtifactRef, Observation, number, require, text
from ai.contracts.reconstruction import MetricAssessment, QualityReport, check_confidence
from ai.contracts.spatial import CameraPose


@dataclass(frozen=True, slots=True)
class ViewCandidate:
    identifier: str
    pose: CameraPose

    def __post_init__(self) -> None:
        text(self.identifier, "view candidate ID")


@dataclass(frozen=True, slots=True)
class DecisionInput:
    capture: CaptureAssessment
    metric: MetricAssessment | None
    quality: QualityReport | None
    views: tuple[ViewCandidate, ...]

    def __post_init__(self) -> None:
        session = self.capture.event.session_id
        if self.capture.accepted_for_reconstruction:
            require(
                self.metric is not None and self.quality is not None,
                "accepted capture decisions require metric and quality reports",
            )
            require(
                self.metric.state.accepted_image_ids[-1:] == (self.capture.event.image_id,),
                "accepted capture decisions require the current image state",
            )
        if self.metric is not None:
            require(self.metric.state.session_id == session, "metric report session mismatch")
        if self.quality is not None:
            require(self.quality.state.session_id == session, "quality report session mismatch")
        if self.metric is not None and self.quality is not None:
            require(
                self.metric.state == self.quality.state,
                "decision reports disagree on current state",
            )
        identifiers = [view.identifier for view in self.views]
        require(len(set(identifiers)) == len(identifiers), "duplicate view candidate ID")
        if self.metric is not None:
            require(
                all(view.pose.session == self.metric.state.frame for view in self.views),
                "candidate views must use the reconstruction frame",
            )


@dataclass(frozen=True, slots=True)
class ViewObjectives:
    geometry_gain: Observation[float]
    scale_gain: Observation[float]
    texture_gain: Observation[float]
    coverage_gain: Observation[float]
    semantic_gain: Observation[float]
    capture_cost: Observation[float]

    def __post_init__(self) -> None:
        for objective in (
            self.geometry_gain,
            self.scale_gain,
            self.texture_gain,
            self.coverage_gain,
            self.semantic_gain,
        ):
            if objective.value is not None:
                number(objective.value, "expected gain")
        if self.capture_cost.value is not None:
            number(self.capture_cost.value, "capture cost", minimum=0)


@dataclass(frozen=True, slots=True)
class RankedView:
    candidate_id: str
    objectives: ViewObjectives
    utility: Observation[float]

    def __post_init__(self) -> None:
        text(self.candidate_id, "ranked view candidate ID")
        if self.utility.value is not None:
            number(self.utility.value, "utility")
            require(
                all(
                    term.value is not None
                    for term in (
                        self.objectives.geometry_gain,
                        self.objectives.scale_gain,
                        self.objectives.texture_gain,
                        self.objectives.coverage_gain,
                        self.objectives.semantic_gain,
                        self.objectives.capture_cost,
                    )
                ),
                "known utility needs all six objective values",
            )


class Action(StrEnum):
    CAPTURE = "capture"
    RETAKE = "retake"
    CORRECT = "correct"
    CALIBRATE = "calibrate"
    STOP_COMPLETE = "stop_complete"
    STOP_INCOMPLETE = "stop_incomplete"


@dataclass(frozen=True, slots=True)
class ActionOption:
    action: Action
    reason: str
    confidence: Observation[float]
    evidence: tuple[ArtifactRef, ...]
    view_id: str | None = None

    def __post_init__(self) -> None:
        require(isinstance(self.action, Action), "unknown action")
        text(self.reason, "action reason")
        require(bool(self.evidence), "action must link evidence")
        if self.action is Action.CAPTURE:
            text(self.view_id, "capture view ID")
        else:
            require(self.view_id is None, "only a new capture selects a candidate view")
        check_confidence(self.confidence, "decision confidence")


@dataclass(frozen=True, slots=True)
class DecisionOutput:
    capture: CaptureAssessment
    policy: ArtifactRef
    selected: ActionOption
    alternatives: tuple[ActionOption, ...]
    ranked_views: tuple[RankedView, ...]

    def __post_init__(self) -> None:
        view_ids = {view.candidate_id for view in self.ranked_views}
        require(len(view_ids) == len(self.ranked_views), "duplicate ranked view ID")
        for option in (self.selected, *self.alternatives):
            require(
                option.view_id is None or option.view_id in view_ids,
                "action refers to an unranked view",
            )
