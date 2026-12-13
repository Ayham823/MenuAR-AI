"""Single-view comparator evidence separate from E03 multi-view revisions."""

from dataclasses import dataclass

from ai.contracts.capture import CaptureEvent
from ai.contracts.core import count
from ai.engine import EngineContract
from ai.registry import EngineId


@dataclass(frozen=True, slots=True)
class ComparatorOutput:
    capture: CaptureEvent
    mesh: bytes
    vertices: int
    triangles: int

    def __post_init__(self) -> None:
        count(self.vertices, "mesh vertices", minimum=3)
        count(self.triangles, "mesh triangles", minimum=1)


COMPARATOR = EngineContract(
    EngineId.RECONSTRUCTION,
    CaptureEvent,
    ComparatorOutput,
    lambda event, output: event == output.capture,
    operation="single_view_comparator",
)
