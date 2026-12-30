"""Run a capture decision provider with a time limit, a safe fallback and a full record.

The product ships one provider, the screening policy. A research provider is connected by passing
another one to create_app. It needs `name` and `__call__(DecisionInput) -> DecisionOutput` and
follows ai/contracts/decision.py; no research code is imported here.
"""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Late
from dataclasses import asdict
from datetime import datetime
from enum import Enum
from hashlib import sha256
from pathlib import Path
from time import monotonic

from ai.contracts.core import ArtifactRef, ContractError, Observation
from ai.contracts.decision import Action, ActionOption, DecisionOutput
from ai.engine import AdapterFault
from backend.capture_decision import decide

SECONDS = 1.5
POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="decision")


class Screening:
    """Accept or retake by the photo alone. It never chooses a viewpoint."""

    name = "screening-v2"

    def __init__(self, code=None, last=False):
        self.code, self.last = code, last

    def __call__(self, request):
        action = (
            Action.RETAKE if self.code else Action.STOP_INCOMPLETE if self.last else Action.CORRECT
        )
        reason = self.code or ("Await reconstruction" if self.last else "Change viewpoint")
        option = ActionOption(
            action,
            reason,
            Observation.unknown("No calibrated utility"),
            (request.capture.event.original,),
        )
        policy = ArtifactRef(self.name, sha256(Path(__file__).read_bytes()).hexdigest())
        return DecisionOutput(request.capture, policy, option, (), ())


def plain(value):
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, Enum):
        return value.value
    return value.isoformat() if isinstance(value, datetime) else value


def run(request, fallback, provider=None, seconds=SECONDS):
    """(decision, record). A provider that fails or is late never stops the capture."""
    failure, started = None, monotonic()
    chosen = provider or fallback
    result = None
    if provider is not None:
        future = POOL.submit(decide, request, provider)
        try:
            result = future.result(timeout=seconds)
        except Late:
            future.cancel()
            failure = "timeout"
        except AdapterFault:
            failure = "unavailable"
        except ContractError:
            failure = "invalid_decision"
        except Exception:
            failure = "provider_error"
    if result is None:
        result = decide(request, fallback)
        chosen = fallback
    record = dict(
        format="menuar.product-decision.v1",
        provider=chosen.name,
        requestedProvider=(provider or fallback).name,
        failure=failure,
        seconds=round(monotonic() - started, 4),
        input=plain(asdict(request)),
        output=plain(asdict(result)),
    )
    return result, record


def automatic_capture(pose, action, target):
    """An automatic photo needs a measured camera position and a chosen view."""
    if pose["value"] is None or pose["knowledge"] != "measured":
        return dict(allowed=False, reason="pose_not_measured")
    if action != Action.CAPTURE.value or target is None:
        return dict(allowed=False, reason="no_target_view")
    return dict(allowed=True, reason=None)
