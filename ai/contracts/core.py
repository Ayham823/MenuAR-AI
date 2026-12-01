"""Shared version, provenance and evidence types for the provisional AI boundary."""

import math
import re
from dataclasses import dataclass, fields, is_dataclass
from enum import StrEnum
from functools import cache
from types import NoneType, UnionType
from typing import get_args, get_origin, get_type_hints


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
    try:
        finite = type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        finite = False
    require(finite, f"{label} must be finite")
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
        require(
            type(self.sources) is tuple
            and all(type(source) is ArtifactRef for source in self.sources),
            "observation sources must be a tuple of artifact references",
        )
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
        if type(self.payload) is not payload_type:
            raise CompatibilityError("request payload type mismatch")
        try:
            validate_payload(self.payload, payload_type)
        except ContractError as error:
            raise CompatibilityError("invalid request payload") from error
        return self.payload


@cache
def _record_fields(record_type: type) -> tuple[tuple[str, object], ...]:
    annotations = get_type_hints(record_type)
    return tuple((field.name, annotations[field.name]) for field in fields(record_type))


def validate_payload(value: object, expected: type) -> None:
    """Check trusted Python contract records before they cross an engine boundary."""
    _validate_value(value, expected, expected.__name__)


def _validate_value(value: object, expected: object, label: str) -> None:
    origin, arguments = get_origin(expected), get_args(expected)
    if origin is UnionType and len(arguments) == 2 and NoneType in arguments:
        if value is not None:
            nested = next(argument for argument in arguments if argument is not NoneType)
            _validate_value(value, nested, label)
        return
    if origin is tuple:
        require(type(value) is tuple, f"{label} must be a tuple")
        if len(arguments) == 2 and arguments[1] is Ellipsis:
            element_types = (arguments[0] for _ in value)
        else:
            require(len(value) == len(arguments), f"{label} has the wrong number of elements")
            element_types = arguments
        for index, (item, item_type) in enumerate(zip(value, element_types, strict=True)):
            _validate_value(item, item_type, f"{label}[{index}]")
        return
    if expected is float:
        number(value, label)
        return

    record_type = origin if origin in (Observation, Evidence) else expected
    require(type(value) is record_type, f"{label} has the wrong type")
    if is_dataclass(record_type):
        for name, field_type in _record_fields(record_type):
            require(hasattr(value, name), f"{label}.{name} is missing")
            if origin in (Observation, Evidence) and name == "value":
                field_type = arguments[0] | None
            _validate_value(getattr(value, name), field_type, f"{label}.{name}")
        # Normal constructors already validate domain rules. Recheck after shape
        # validation because an adapter can return a record built without them.
        post_init = getattr(record_type, "__post_init__", None)
        if post_init is not None:
            post_init(value)
