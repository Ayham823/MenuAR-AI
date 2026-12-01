"""Registry metadata and pinned configuration for replaceable engine adapters."""

from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.core import ArtifactRef, CompatibilityError, ContractVersion, count, require, text


class EngineId(StrEnum):
    CAPTURE = "E01"
    SPATIAL = "E02"
    RECONSTRUCTION = "E03"
    METRIC = "E04"
    QUALITY = "E05"
    DECISION = "E06"
    FINALIZATION = "E07"
    AR = "E08"


class ComputeDevice(StrEnum):
    CPU = "cpu"
    GPU = "gpu"


@dataclass(frozen=True, slots=True)
class ModelKey:
    identifier: str
    revision: str

    def __post_init__(self) -> None:
        text(self.identifier, "model ID")
        text(self.revision, "model revision")


@dataclass(frozen=True, slots=True)
class RegistryEntry:
    key: ModelKey
    engine: EngineId
    adapter_id: str
    contract_version: ContractVersion
    implementation: ArtifactRef
    card: ArtifactRef
    usage_terms: ArtifactRef
    devices: tuple[ComputeDevice, ...]
    weights: tuple[ArtifactRef, ...] = ()

    def __post_init__(self) -> None:
        require(isinstance(self.engine, EngineId), "unknown registry engine")
        require(
            isinstance(self.contract_version, ContractVersion), "model contract version required"
        )
        text(self.adapter_id, "adapter ID")
        require(
            bool(self.devices)
            and all(isinstance(device, ComputeDevice) for device in self.devices),
            "registry entry requires valid declared compute devices",
        )


class ModelRegistry:
    """A read-only in-memory snapshot of exact model revisions."""

    def __init__(self, entries: tuple[RegistryEntry, ...]) -> None:
        self._entries = {entry.key: entry for entry in entries}
        require(len(self._entries) == len(entries), "duplicate model revision")

    def resolve(self, key: ModelKey) -> RegistryEntry:
        try:
            return self._entries[key]
        except KeyError as error:
            raise CompatibilityError(f"unregistered model revision: {key}") from error


@dataclass(frozen=True, slots=True)
class ConfigPin:
    profile_id: str
    revision: int
    manifest: ArtifactRef

    def __post_init__(self) -> None:
        text(self.profile_id, "config profile ID")
        count(self.revision, "config revision", minimum=1)
