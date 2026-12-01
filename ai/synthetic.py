"""An in-memory E01 adapter fixture exercising the public engine boundary."""

from dataclasses import dataclass

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureEvent,
    CaptureGate,
    CaptureScreen,
)
from ai.contracts.core import V1, ArtifactRef, ContractVersion, Observation
from ai.engine import EngineContext
from ai.registry import EngineId


@dataclass(frozen=True, slots=True)
class SyntheticCaptureAdapter:
    adapter_id: str
    implementation: ArtifactRef
    allow: bool
    engine: EngineId = EngineId.CAPTURE
    contract_version: ContractVersion = V1

    def process(self, payload: CaptureEvent, context: EngineContext) -> CaptureScreen:
        assessment = CaptureAssessment(
            payload,
            CaptureGate.SCREENING,
            CaptureDisposition.ACCEPTED if self.allow else CaptureDisposition.REJECTED,
            "Synthetic admission" if self.allow else "Synthetic rejection",
        )
        return CaptureScreen(
            assessment,
            Observation.unknown("Fixture does not process pixels"),
            Observation.unknown("Fixture does not generate a mask"),
            Observation.unknown("Fixture does not measure image quality"),
        )
