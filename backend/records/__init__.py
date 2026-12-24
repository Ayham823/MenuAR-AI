"""The records of one scope inside one transaction, grouped by responsibility."""

from backend.records.artifacts import ArtifactRecords
from backend.records.base import public_row
from backend.records.capture import CaptureRecords
from backend.records.evidence import EvidenceRecords
from backend.records.reconstruction import ReconstructionRecords
from backend.records.registry import RegistryRecords
from backend.records.results import ResultRecords


class Records(
    ArtifactRecords,
    CaptureRecords,
    ReconstructionRecords,
    RegistryRecords,
    EvidenceRecords,
    ResultRecords,
):
    """Every use case that a route or worker can run in a transaction."""


__all__ = ["Records", "public_row"]
