"""Decision freshness: may the product still act on this research decision?

The rules are physical and administrative. A refused decision is answered with a reason and a new
request. Nothing here picks, ranks or changes a target.
"""

from __future__ import annotations

from dataclasses import dataclass

from contract import NEXT, OPEN, CameraPose, Decision, DecisionEvent, PhysicalConstraints


@dataclass(frozen=True)
class Now:
    """The capture session at this moment."""

    sessionId: str
    stateRevision: int
    capturesSha256: str
    status: str  # OperationalStatus.status
    researchVersion: str
    calibrationId: str | None = None
    constraints: PhysicalConstraints | None = None


def outside(decision: Decision, limits: PhysicalConstraints | None) -> str | None:
    """Why the phone cannot go there, or None."""
    target = decision.targetPose
    if target is None or limits is None:
        return None
    if limits.coordinateFrame != target.coordinateFrame:
        return "constraints_in_another_frame"
    e, d = limits.elevationLimits, limits.distanceLimits
    if e and not e.low <= target.elevation <= e.high:
        return "elevation_out_of_reach"
    if d and target.distance is not None and not d.low <= target.distance <= d.high:
        return "distance_out_of_reach"
    # straight above the food an azimuth means nothing
    if target.elevation < 85 and any(
        b.low <= target.azimuth <= b.high for b in limits.blockedAzimuths
    ):
        return "direction_blocked"
    return None


def refusal(decision: Decision, now: Now, ms: int, frame: str | None) -> tuple[str, str] | None:
    """(state, reason) when the decision may not be followed. ``frame`` is that of the tracker."""
    if decision.sessionId != now.sessionId:
        return "REJECTED", "other_session"
    if decision.researchVersion != now.researchVersion:
        return "REJECTED", "other_research_version"
    if now.status == "CAPTURE_PAUSED":
        return "CANCELLED", "session_paused"
    if now.status != "CAPTURING":
        return "CANCELLED", "session_ended"
    if decision.stateRevision != now.stateRevision or (
        decision.capturesSha256 != now.capturesSha256
    ):
        return "SUPERSEDED", "photos_changed"
    if decision.calibrationId != now.calibrationId:
        return "SUPERSEDED", "calibration_changed"
    if ms >= decision.validUntil:
        return "EXPIRED", "too_old"
    target = decision.targetPose
    if target and frame is not None and target.coordinateFrame != frame:
        return "REJECTED", "other_coordinate_frame"
    reason = outside(decision, now.constraints)
    return ("REJECTED", reason) if reason else None


class Execution:
    """One capture session's decisions. At most one is open; its events are kept in order."""

    def __init__(self, session: str):
        self.session = session
        self.waiting: str | None = None  # observationId of the open request
        self.decision: Decision | None = None
        self.state: str | None = None
        self.used: set[str] = set()  # decisions seen before, whatever became of them
        self.events: list[DecisionEvent] = []

    def _go(self, state, ms, reason=None, **more):
        if self.state is not None and state not in NEXT.get(self.state, ()):
            raise ValueError(f"{self.state} does not lead to {state}")
        self.state = state
        ident = self.decision.decisionId if self.decision else self.waiting
        self.events.append(
            DecisionEvent(sessionId=self.session, decisionId=ident, state=state, timestamp=ms,
                          reason=reason, **more)
        )  # fmt: skip
        return state

    def request(self, observation: str, ms: int) -> None:
        """Ask for a decision about this observation. An open decision is replaced."""
        if self.state in OPEN:
            self._go("SUPERSEDED", ms, "new_request")
        self.decision, self.state, self.waiting = None, None, observation
        self._go("REQUESTED", ms)

    def unavailable(self, observation: str, ms: int, reason: str) -> bool:
        if observation != self.waiting or self.state != "REQUESTED":
            return False
        self._go("PROVIDER_UNAVAILABLE", ms, reason)
        self.waiting = None
        return True

    def receive(self, decision: Decision, now: Now, ms: int, frame: str | None = None) -> bool:
        """True when the decision became active. Late or repeated answers change nothing."""
        if (
            self.state != "REQUESTED"
            or decision.observationId != self.waiting
            or decision.decisionId in self.used
        ):
            return False
        self.used.add(decision.decisionId)
        self.decision, self.waiting = decision, None
        self._go("RECEIVED", ms)
        if found := refusal(decision, now, ms, frame):
            self._go(found[0], ms, found[1])
            return False
        self._go("VALIDATED", ms)
        self._go("ACTIVE", ms)
        return True

    def look(self, pose: CameraPose, arrived: bool, now: Now, ms: int) -> str | None:
        """Each tracking result. Moving towards the target never ends the decision."""
        if self.state not in ("ACTIVE", "REACHED", "TRACKING_LOST"):
            return self.state
        known = pose.knowledge in ("measured", "estimated")
        if found := refusal(self.decision, now, ms, pose.coordinateFrame if known else None):
            return self._go(found[0], ms, found[1])
        if not known:
            if self.state != "TRACKING_LOST":
                self._go("TRACKING_LOST", ms, pose.reason)
            return self.state
        if self.state == "TRACKING_LOST":
            self._go("ACTIVE", ms, "tracking_found")
        if arrived and self.state == "ACTIVE":
            self._go("REACHED", ms, pose=pose)
        elif not arrived and self.state == "REACHED":
            self._go("ACTIVE", ms, "moved_away")
        return self.state

    def may_capture(self, now: Now, ms: int, frame: str | None) -> bool:
        return self.state == "REACHED" and refusal(self.decision, now, ms, frame) is None

    def executed(self, decision: str, capture: str, pose: CameraPose, before: Now, ms: int) -> bool:
        """The photo was accepted. ``before`` is the session without it. False: it does not count."""
        if self.decision is None or decision != self.decision.decisionId:
            return False
        if not self.may_capture(before, ms, pose.coordinateFrame):
            return False
        self._go("EXECUTED", ms, captureId=capture, pose=pose)
        return True

    def acknowledged(self, ms: int) -> None:
        self._go("ACKNOWLEDGED", ms)

    def end(self, now: Now, ms: int) -> None:
        """Pause, finish, cancel or a photo that the decision did not ask for."""
        if self.state not in OPEN:
            return
        if self.decision is None:
            self._go("CANCELLED", ms, "session_ended")
            self.waiting = None
        elif found := refusal(self.decision, now, ms, None):
            self._go(found[0], ms, found[1])
