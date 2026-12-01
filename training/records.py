"""Bounded JSON records and the storage port for synthetic research."""

import json
import math
from dataclasses import asdict, fields, is_dataclass
from enum import StrEnum
from functools import cache
from hashlib import sha256
from types import NoneType, UnionType
from typing import Protocol, get_args, get_origin, get_type_hints

from ai.contracts.core import ArtifactRef

MAX_RECORD_BYTES = 64 * 1024


class ResearchError(ValueError):
    """A rejected research input, policy decision or incompatible checkpoint."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ResearchError(reason)


def finite(value: float) -> bool:
    return type(value) in (float, int) and abs(value) <= 1e12 and math.isfinite(value)


class Archive(Protocol):
    @property
    def scope(self) -> str: ...

    def put(self, data: bytes, *, key: str | None = None) -> ArtifactRef: ...

    def bind(self, key: str, data: bytes) -> ArtifactRef: ...

    def resolve(self, key: str) -> ArtifactRef | None: ...

    def get(self, reference: ArtifactRef) -> bytes: ...


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def fingerprint(record: object) -> str:
    return sha256(canonical(asdict(record))).hexdigest()


def save(
    archive: Archive, schema: str, record: object, *, binding: str | None = None, version: int = 1
) -> ArtifactRef:
    data = canonical({"schema": schema, "version": version, "payload": asdict(record)})
    require(len(data) <= MAX_RECORD_BYTES, "record_too_large")
    return archive.put(data) if binding is None else archive.bind(binding, data)


def _unique(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_field")
        result[key] = value
    return result


def _nonfinite(value: str):
    raise ResearchError("nonfinite_json")


def load[T](
    archive: Archive, reference: ArtifactRef, schema: str, record_type: type[T], *, version: int = 1
) -> T:
    data = archive.get(reference)
    require(sha256(data).hexdigest() == reference.sha256, "artifact_digest_mismatch")
    return decode(data, schema, record_type, version=version)


def decode[T](data: bytes, schema: str, record_type: type[T], *, version: int = 1) -> T:
    require(type(data) is bytes and len(data) <= MAX_RECORD_BYTES, "record_too_large")
    try:
        packet = json.loads(
            data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite
        )
    except (ValueError, RecursionError) as error:
        raise ResearchError("invalid_research_json") from error
    require(
        type(packet) is dict and packet.keys() == {"schema", "version", "payload"},
        "invalid_research_envelope",
    )
    require(
        packet["schema"] == schema
        and type(packet["version"]) is int
        and packet["version"] == version,
        "incompatible_research_record",
    )
    try:
        return _decode(packet["payload"], record_type)
    except ResearchError:
        raise
    except (ValueError, TypeError, OverflowError, RecursionError) as error:
        raise ResearchError("invalid_research_payload") from error


@cache
def _shape(record_type: type) -> dict:
    hints = get_type_hints(record_type)
    return {field.name: hints[field.name] for field in fields(record_type)}


def _decode(value, expected):
    origin, args = get_origin(expected), get_args(expected)
    if origin is UnionType and NoneType in args:
        return None if value is None else _decode(value, next(x for x in args if x is not NoneType))
    if origin is tuple:
        require(type(value) is list and len(value) <= 128, "invalid_record_sequence")
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_decode(item, args[0]) for item in value)
        require(len(args) == len(value), "invalid_record_sequence")
        return tuple(_decode(item, kind) for item, kind in zip(value, args, strict=True))
    if is_dataclass(expected):
        shape = _shape(expected)
        require(type(value) is dict and value.keys() == shape.keys(), "invalid_record_fields")
        return expected(**{name: _decode(value[name], kind) for name, kind in shape.items()})
    if isinstance(expected, type) and issubclass(expected, StrEnum):
        require(type(value) is str, "invalid_record_enum")
        return expected(value)
    if expected is float:
        require(finite(value), "invalid_number")
        return float(value)
    require(expected in (str, int, bool) and type(value) is expected, "invalid_record_value")
    return value
