"""Decode allowlisted JSON records into Stage 04 Python contracts and describe the wire shapes."""

import json
import math
from collections.abc import Iterator
from dataclasses import MISSING, asdict, fields, is_dataclass
from datetime import datetime
from enum import StrEnum
from functools import cache, lru_cache
from types import NoneType, UnionType
from typing import get_args, get_origin, get_type_hints

from ai.contracts.capture import CaptureAssessment, CaptureEvent
from ai.contracts.core import V1, ArtifactRef, ContractError, Envelope, Evidence, Observation
from ai.contracts.evidence import IMAGE_EVIDENCE_SCHEMA, ImageEvidence
from ai.contracts.reconstruction import ReconstructionState, ReconstructionUpdate
from ai.contracts.spatial import SpatialResult
from ai.registry import ConfigPin, RegistryEntry
from backend.errors import Fault

CONTRACTS = {
    "e01.input": CaptureEvent,
    "capture.assessment": CaptureAssessment,
    "e02.output": SpatialResult,
    "e03.output": ReconstructionUpdate,
    "reconstruction.state": ReconstructionState,
    IMAGE_EVIDENCE_SCHEMA: ImageEvidence,
    "model.registration": RegistryEntry,
    "config.pin": ConfigPin,
}
MAX_INTEGER = 2**63 - 1


def canonical(value: object) -> str:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def record_packet(schema: str, record: object) -> dict:
    payload = asdict(record, dict_factory=dict)
    return {
        "schema": schema,
        "version": {"major": V1.major, "minor": V1.minor},
        "payload": json.loads(json.dumps(payload, default=_encode_date, allow_nan=False)),
    }


def _encode_date(value: datetime) -> str:
    if type(value) is not datetime:
        raise TypeError("wire values must be JSON compatible")
    return value.isoformat()


def decode_packet(schema: str, packet: dict):
    if packet["schema"] != schema or packet["version"] != {"major": V1.major, "minor": V1.minor}:
        raise Fault(422, "incompatible_contract")
    record_type = CONTRACTS[schema]
    try:
        record = _decode(packet["payload"], record_type)
        return Envelope(schema, V1, record).expect(schema, V1, record_type)
    except (ValueError, TypeError, AttributeError, OverflowError, RecursionError) as error:
        raise Fault(422, "invalid_contract") from error


@lru_cache(maxsize=512)
def saved_refs(schema: str, saved: str) -> tuple[ArtifactRef, ...]:
    """The artifacts that a saved record names, after full validation of the record.

    The key is the complete saved text, so a changed record is always decoded again. The files
    themselves are not covered: callers still have to verify them.
    """
    return tuple(dict.fromkeys(artifact_refs(decode_packet(schema, json.loads(saved)))))


@cache
def _record_fields(annotation):
    origin = get_origin(annotation)
    record = origin or annotation
    hints = get_type_hints(record)
    return tuple(
        (
            field.name,
            get_args(annotation)[0] | None
            if origin in (Observation, Evidence) and field.name == "value"
            else hints[field.name],
            field.default is MISSING and field.default_factory is MISSING,
        )
        for field in fields(record)
    )


def _decode(value, expected):
    origin, args = get_origin(expected), get_args(expected)
    if origin is UnionType and NoneType in args:
        return None if value is None else _decode(value, next(t for t in args if t is not NoneType))
    if origin is tuple:
        if type(value) is not list:
            raise ContractError("expected array")
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_decode(item, args[0]) for item in value)
        if len(value) != len(args):
            raise ContractError("unexpected array length")
        return tuple(_decode(item, kind) for item, kind in zip(value, args, strict=True))

    record = origin or expected
    if is_dataclass(record):
        if type(value) is not dict:
            raise ContractError("expected object")
        specs = _record_fields(expected)
        known = {name for name, _, _ in specs}
        if value.keys() - known or any(
            required and name not in value for name, _, required in specs
        ):
            raise ContractError("unknown or missing fields")
        return record(
            **{name: _decode(value[name], kind) for name, kind, _ in specs if name in value}
        )
    if isinstance(record, type) and issubclass(record, StrEnum) and type(value) is str:
        return record(value)
    if record is datetime and type(value) is str:
        # Enforce a complete date/time with an explicit offset rather than accepting dates.
        if "T" not in value or len(value) > 40:
            raise ContractError("invalid timestamp")
        return datetime.fromisoformat(value)
    if record is float and type(value) in (int, float) and math.isfinite(value):
        return float(value)
    if record is int and type(value) is int and -MAX_INTEGER <= value <= MAX_INTEGER:
        return value
    if record in (bool, str) and type(value) is record:
        return value
    raise ContractError("wire type mismatch")


def artifact_refs(value: object) -> Iterator[ArtifactRef]:
    if type(value) is ArtifactRef:
        yield value
    elif is_dataclass(value):
        for field in fields(value):
            yield from artifact_refs(getattr(value, field.name))
    elif type(value) is tuple:
        for item in value:
            yield from artifact_refs(item)


def describe(name: str) -> dict:
    if name not in CONTRACTS:
        raise Fault(404, "not_found")
    definitions = {}
    seen = {}

    def schema(expected):
        origin, args = get_origin(expected), get_args(expected)
        if origin is UnionType and NoneType in args:
            return {
                "anyOf": [
                    schema(next(kind for kind in args if kind is not NoneType)),
                    {"type": "null"},
                ]
            }
        if origin is tuple:
            if len(args) == 2 and args[1] is Ellipsis:
                return {"type": "array", "items": schema(args[0])}
            return {
                "type": "array",
                "prefixItems": [schema(kind) for kind in args],
                "minItems": len(args),
                "maxItems": len(args),
            }
        record = origin or expected
        if is_dataclass(record):
            if expected not in seen:
                key = f"{record.__name__}_{len(seen) + 1}"
                seen[expected] = key
                specs = _record_fields(expected)
                definitions[key] = {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {field: schema(kind) for field, kind, _ in specs},
                    "required": [field for field, _, required in specs if required],
                }
            return {"$ref": "#/$defs/" + seen[expected]}
        if issubclass(record, StrEnum):
            return {"type": "string", "enum": [member.value for member in record]}
        if record is datetime:
            return {"type": "string", "format": "date-time"}
        return {"type": {bool: "boolean", int: "integer", float: "number", str: "string"}[record]}

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": name,
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "schema": {"const": name},
            "version": {
                "type": "object",
                "additionalProperties": False,
                "required": ["major", "minor"],
                "properties": {
                    "major": {"type": "integer", "const": V1.major},
                    "minor": {"type": "integer", "const": V1.minor},
                },
            },
            "payload": schema(CONTRACTS[name]),
        },
        "required": ["schema", "version", "payload"],
        "$defs": definitions,
    }
