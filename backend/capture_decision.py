"""Product E06 adapter for current capture state and scripted decisions."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from ai import stage09_fixture
from ai.contracts.capture import CaptureDisposition
from ai.contracts.core import ArtifactRef, Observation, require, validate_payload
from ai.contracts.decision import (
    Action,
    ActionOption,
    DecisionInput,
    DecisionOutput,
    RankedView,
    ViewObjectives,
)
from ai.engine import DECISION, AdapterFault


def decide(
    request: DecisionInput, provider: Callable[[DecisionInput], DecisionOutput]
) -> DecisionOutput:
    validate_payload(request, DecisionInput)
    if request.views:
        require(request.metric is not None, "candidate views need a current session frame")
    try:
        response = provider(request)
    except (TimeoutError, ConnectionError) as error:
        raise AdapterFault("decision_unavailable", retryable=True) from error
    validate_payload(response, DecisionOutput)
    for option in (response.selected, *response.alternatives):
        candidate = response if option is response.selected else replace(response, selected=option)
        require(DECISION.related(request, candidate), "decision does not match the current capture")
        if request.capture.disposition is CaptureDisposition.REJECTED:
            require(
                option.action in (Action.RETAKE, Action.CORRECT, Action.STOP_INCOMPLETE),
                "rejected input cannot advance capture",
            )
    return response


@dataclass(frozen=True)
class MockDecision:
    """Replay a supplied action. The default preserves the existing fixture policy."""

    checks: ArtifactRef
    policy: ArtifactRef
    action: Action | None = None
    view_id: str | None = None

    def __call__(self, request: DecisionInput) -> DecisionOutput:
        if self.action is None:
            require(self.view_id is None, "a scripted view needs a capture action")
            return stage09_fixture.decision(request, self.checks, self.policy)
        unknown = Observation.unknown("Scripted decision has no measured utility")
        choice = ActionOption(
            self.action, "Scripted product test", unknown, (self.checks,), self.view_id
        )
        ranked = ()
        if self.view_id is not None:
            objectives = ViewObjectives(*(unknown for _ in range(6)))
            ranked = (RankedView(self.view_id, objectives, unknown),)
        return DecisionOutput(request.capture, self.policy, choice, (), ranked)
