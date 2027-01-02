"""The product's side of a research provider, and the client for the pinned PoC-01 release.

A later FA-MONBV release gets its own class with the same methods and tells in ``capabilities`` what
it can do. The product asks for nothing that is not listed there.

The release chooses only from a set of views that somebody hands it. This client hands it the set
that the release itself was published with, and makes no view of its own. It cannot read limits
either, so the product checks each answer: a target the phone cannot reach goes back with the reason,
and research chooses again without that view. Missing in research: its own candidate views for a
real scene, limits as input, coverage, budget and stopping.
"""

from __future__ import annotations

import json
import os
import time
from http.client import HTTPConnection, HTTPException
from typing import Protocol

from contract import (
    Capabilities,
    Decision,
    DecisionEvent,
    Observation,
    PhysicalConstraints,
    ReconstructionEvidence,
    TargetPose,
)  # fmt: skip
from execution import outside

PORT = 5196
VALID_MS = 120_000  # a person needs up to a minute to walk round the table


class Unavailable(Exception):
    """No decision. The text is a short reason. The product then guides nobody by itself."""


class ResearchProvider(Protocol):
    def capabilities(self) -> Capabilities: ...
    def version(self) -> str: ...
    def start_session(self, session: str) -> None: ...
    def submit_observation(self, observation: Observation) -> None: ...
    def submit_constraints(self, session: str, limits: PhysicalConstraints) -> None: ...
    def request_decision(self, session: str, strategy: str) -> Decision: ...
    def request_updated_decision(
        self, session: str, refused: Decision, reason: str
    ) -> Decision: ...  # the observation must be there already
    def acknowledge_decision(self, event: DecisionEvent) -> bool: ...
    def submit_execution_result(self, event: DecisionEvent) -> bool: ...
    def submit_reconstruction_evidence(self, evidence: ReconstructionEvidence) -> bool: ...
    def close_session(self, session: str) -> None: ...


def http(method: str, path: str, body=None, *, port=PORT, timeout=0.5) -> dict:
    connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        data = None if body is None else json.dumps(body, allow_nan=False)
        connection.request(method, path, data, {"Content-Type": "application/json"})
        answer = connection.getresponse()
        raw = answer.read(262_144)
        if answer.status != 200:
            raise Unavailable("provider_refused")
        return json.loads(raw)
    except (HTTPException, OSError, ValueError) as error:
        raise Unavailable("provider_unreachable") from error
    finally:
        connection.close()


class PinnedRelease:
    """PoC-01 behind ``bridge.py``. It keeps no state, so the sessions are kept here."""

    def __init__(self, pin: str, call=http, clock=lambda: int(time.time() * 1000), retries=1):
        self.pin, self.call, self.clock, self.retries = pin, call, clock, retries
        self.known: tuple[Capabilities, dict] | None = None
        self.sessions: dict[str, dict] = {}

    def _ask(self, *request) -> dict:
        if os.getenv("MENUAR_E06") != "1":
            raise Unavailable("research_disabled")
        for left in range(self.retries, -1, -1):
            try:
                return self.call(*request)
            except Unavailable as error:
                if not left or str(error) != "provider_unreachable":
                    raise

    def _load(self):
        if self.known is None:
            found = self._ask("GET", "/e06/capabilities")
            try:
                views = {v["id"]: (v["az"], v["el"]) for v in found.pop("views")}
                listed = Capabilities(**found)
            except (KeyError, TypeError, ValueError) as error:
                raise Unavailable("provider_answer_unreadable") from error
            if listed.researchVersion != self.pin:
                raise Unavailable("other_research_version")
            self.known = listed, views
        return self.known

    def capabilities(self) -> Capabilities:
        return self._load()[0]

    def version(self) -> str:
        return self._load()[0].researchVersion

    def start_session(self, session: str) -> None:
        self.sessions.setdefault(session, dict(seen=None, limits=None, refused={}, blocked={}))

    def submit_observation(self, observation: Observation) -> None:
        self.start_session(observation.sessionId)
        s = self.sessions[observation.sessionId]
        if s["seen"] and observation.stateRevision < s["seen"].stateRevision:
            raise ValueError("An older observation than the last one")
        s["seen"] = observation
        if observation.physicalConstraints:
            self.submit_constraints(observation.sessionId, observation.physicalConstraints)

    def submit_constraints(self, session: str, limits: PhysicalConstraints) -> None:
        s = self.sessions[session]
        s["limits"] = limits
        s["refused"].clear()  # a limit that has gone must not keep a view away

    def request_decision(self, session: str, strategy: str) -> Decision:
        """The release's choice. Views it chose that the phone cannot reach were sent back."""
        s = self.sessions[session]
        for _ in range(len(self._load()[1]) + 1):
            decision = self._decide(session, strategy)
            reason = outside(decision, s["limits"])
            if reason is None:
                return decision
            s["refused"][decision.targetId] = reason
        raise Unavailable("no_reachable_view")

    def request_updated_decision(self, session: str, refused: Decision, reason: str) -> Decision:
        """A person or the table was in the way. That view stays out until the session ends."""
        self.start_session(session)
        self.sessions[session]["blocked"][refused.targetId] = reason
        return self.request_decision(session, refused.strategy)

    def _decide(self, session: str, strategy: str) -> Decision:
        listed, views = self._load()
        s = self.sessions[session]
        seen: Observation | None = s["seen"]
        if strategy not in listed.strategies:
            raise Unavailable("strategy_not_published")
        if seen is None:
            raise Unavailable("no_observation")
        placed = [c.pose for c in seen.acceptedCaptures if c.pose.knowledge != "unknown"]
        if not placed:
            raise Unavailable("no_photo_with_position")
        frames = {p.coordinateFrame for p in placed}
        if len(frames) != 1:
            raise Unavailable("positions_in_different_frames")
        past = [
            dict(id=f"p{i}", az=p.azimuth, el=p.elevation)
            for i, p in enumerate(placed)
            # the release refuses two equal directions, and a repeated one tells it nothing
            if (p.azimuth, p.elevation) not in {(q.azimuth, q.elevation) for q in placed[:i]}
        ]
        taken = {(p["az"], p["el"]) for p in past}
        free = [
            dict(id=i, az=az, el=el)
            for i, (az, el) in views.items()
            if i not in s["refused"] and i not in s["blocked"] and (az, el) not in taken
        ]
        if not free:
            raise Unavailable("no_reachable_view")
        answer = self._ask(
            "POST",
            "/e06/compare",
            dict(source="shadow", frame="object_z_up_degrees", poses=past + free,
                 history=[p["id"] for p in past]),
        )  # fmt: skip
        issued = self.clock()
        try:
            if answer["pin"] != self.pin or not answer["advisoryOnly"]:
                raise Unavailable("other_research_version")
            chosen = answer["options"][strategy]
            ident = chosen["target"]["id"]
            if ident not in {v["id"] for v in free}:
                raise Unavailable("provider_answer_unreadable")
            notes = []
            if strategy == "shape" and answer["shapeFallback"]:
                notes.append("no food outline, so Shape equals Support")
            if missing := len(seen.acceptedCaptures) - len(placed):
                notes.append(f"{missing} photos without a position were left out")
            return Decision(
                sessionId=session,
                decisionId=f"d{seen.stateRevision}-{issued}-{answer['inputSha256'][:12]}-{strategy}",
                observationId=seen.observationId,
                stateRevision=seen.stateRevision,
                capturesSha256=seen.capturesSha256,
                calibrationId=seen.calibration and seen.calibration.calibrationId,
                provider=listed.provider,
                researchVersion=self.pin,
                strategy=strategy,
                action="MOVE_TO_TARGET",
                targetPose=TargetPose(
                    coordinateFrame=frames.pop(), azimuth=views[ident][0], elevation=views[ident][1]
                ),
                targetId=ident,
                score=chosen["score"],
                explanation="; ".join(notes) or None,
                issuedAt=issued,
                validUntil=issued + VALID_MS,
            )
        except (KeyError, TypeError, ValueError) as error:
            raise Unavailable("provider_answer_unreadable") from error

    # The release takes no feedback. False says so; the product's own log keeps the event.
    def acknowledge_decision(self, event: DecisionEvent) -> bool:
        return False

    def submit_execution_result(self, event: DecisionEvent) -> bool:
        return False

    def submit_reconstruction_evidence(self, evidence: ReconstructionEvidence) -> bool:
        return False

    def close_session(self, session: str) -> None:
        self.sessions.pop(session, None)
