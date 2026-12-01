"""Shared version, provenance and evidence types for the provisional AI boundary."""

import math
import re
from dataclasses import dataclass
from enum import StrEnum


class ContractError(ValueError):
    """A payload violates the Stage 04 contract."""


class CompatibilityError(ContractError):
    """A schema, version or binding is incompatible."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractError(message)


def text(value: object, label: str) -> None:
    require(isinstance(value, str) and bool(value.strip()), f"{label} must be nonempty")


def number(value: float, label: str, *, minimum: float | None = None) -> None:
    require(type(value) in (int, float) and math.isfinite(value), f"{label} must be finite")
    if minimum is not None:
        require(value >= minimum, f"{label} must be at least {minimum}")


def count(value: int, label: str, *, minimum: int = 0) -> None:
    require(type(value) is int and value >= minimum, f"{label} must be an integer >= {minimum}")


@dataclass(frozen=True, slots=True)
class ContractVersion:
    major: int
    minor: int

    def __post_init__(self) -> None:
        count(self.major, "major version", minimum=1)
        count(self.minor, "minor version")


V1 = ContractVersion(1, 0)


@dataclass(frozen=True, slots=True)
class ArtifactRef:
    identifier: str
    sha256: str

    def __post_init__(self) -> None:
        text(self.identifier, "artifact identifier")
        require(
            isinstance(self.sha256, str) and re.fullmatch("[a-f0-9]{64}", self.sha256) is not None,
            "artifact digest must be a lowercase SHA-256",
        )


class Knowledge(StrEnum):
    MEASURED = "measured"
    ESTIMATED = "estimated"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class Observation[T]:
    knowledge: Knowledge
    value: T | None
    method_or_reason: str
    sources: tuple[ArtifactRef, ...] = ()

    def __post_init__(self) -> None:
        require(isinstance(self.knowledge, Knowledge), "invalid knowledge classification")
        text(self.method_or_reason, "method or unavailable reason")
        if self.knowledge is Knowledge.UNKNOWN:
            require(self.value is None, "unknown observations cannot contain values")
        else:
            require(self.value is not None and bool(self.sources), "known values require sources")

    @classmethod
    def unknown(cls, reason: str) -> "Observation[T]":
        return cls(Knowledge.UNKNOWN, None, reason)


class Availability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    NOT_APPLICABLE = "not_applicable"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class Evidence[T]:
    availability: Availability
    value: T | None
    reason: str | None = None

    def __post_init__(self) -> None:
        require(isinstance(self.availability, Availability), "invalid evidence availability")
        if self.availability is Availability.AVAILABLE:
            require(
                self.value is not None and self.reason is None, "available evidence needs a value"
            )
        else:
            require(self.value is None, "missing evidence cannot contain a value")
            text(self.reason, "missing evidence reason")

    @classmethod
    def available(cls, value: T) -> "Evidence[T]":
        return cls(Availability.AVAILABLE, value)

    @classmethod
    def unavailable(cls, reason: str) -> "Evidence[T]":
        return cls(Availability.UNAVAILABLE, None, reason)


@dataclass(frozen=True, slots=True)
class Envelope[T]:
    schema: str
    version: ContractVersion
    payload: T

    def __post_init__(self) -> None:
        text(self.schema, "schema name")
        require(isinstance(self.version, ContractVersion), "expected a contract version")

    def expect[Payload](
        self, schema: str, version: ContractVersion, payload_type: type[Payload]
    ) -> Payload:
        if self.schema != schema or self.version != version:
            raise CompatibilityError("request schema or version mismatch")
        if not isinstance(self.payload, payload_type):
            raise CompatibilityError("request payload type mismatch")
        return self.payload
