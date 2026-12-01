"""Stage 05 structural evidence policy for committed reconstruction inputs."""

from ai.contracts.core import Availability
from ai.contracts.evidence import ImageEvidence, ImageOutcome
from ai.contracts.reconstruction import PreviewPhase, ReconstructionUpdate
from ai.contracts.spatial import SpatialResult
from backend.errors import Fault


def check_spatial(update: ReconstructionUpdate, result: SpatialResult) -> None:
    observation = result.observation.value
    event = update.assessment.event
    if (
        result.assessment != update.assessment
        or observation is None
        or observation.pose.value is None
        or observation.intrinsics.value is None
        or observation.pose.value.session != update.after.frame
        or observation.registered_image != event.original
        or observation.intrinsics.value.grid != event.grid
    ):
        raise Fault(422, "spatial_revision_mismatch")


def successful(record: ImageEvidence) -> bool:
    return record.outcome not in (ImageOutcome.REJECTED, ImageOutcome.FAILED)


def structurally_complete(record: ImageEvidence) -> bool:
    """Check metadata coverage. Scientific quality remains governed separately."""
    if not successful(record):
        return False
    runtime = record.resources.value
    if (
        record.screening_checks.value is None
        or record.preprocessed.availability
        not in (Availability.AVAILABLE, Availability.NOT_APPLICABLE)
        or not record.masks.value
        or record.decision.value is None
        or runtime is None
        or runtime.elapsed_s.value is None
        or runtime.peak_ram_bytes.value is None
    ):
        return False
    return record.after.value.phase is PreviewPhase.COLLECTING or (
        record.metric.value is not None and record.quality.value is not None
    )
