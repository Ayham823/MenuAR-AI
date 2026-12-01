"""Strict HTTP command models and typed route identifiers."""

from typing import Annotated, Literal

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

HEX_ID = r"^[a-f0-9]{32}$"
IDField = Annotated[str, Field(pattern=HEX_ID)]
PathID = Annotated[str, Path(pattern=HEX_ID)]
Label = Annotated[str, Field(min_length=1, max_length=120, pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Positive = Annotated[int, Field(ge=1, le=2**63 - 1)]


class Command(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class ErrorDetail(Command):
    code: str
    request_id: str


class ErrorResponse(Command):
    error: ErrorDetail


class Version(Command):
    major: Positive
    minor: int


class Packet(Command):
    schema_name: Annotated[str, Field(alias="schema", min_length=1, max_length=64)]
    version: Version
    payload: dict


class RevisionCommit(Command):
    update: Packet
    spatial: Packet


class ArtifactUpload(Command):
    kind: Literal["image", "reconstruction", "manifest", "evidence"]
    media_type: Literal[
        "image/png",
        "image/jpeg",
        "application/json",
        "application/octet-stream",
        "model/gltf-binary",
    ]
    sha256: Digest
    content_b64: Annotated[str, Field(min_length=1)]


class SessionCreate(Command):
    label: Label


class SessionStatus(Command):
    status: Literal["closed"]


class JobCreate(Command):
    session_id: IDField
    model_id: IDField
    config_id: IDField


class AttemptCreate(Command):
    attempt: Positive
    status: Literal["failed", "succeeded"]


class ResultCreate(Command):
    session_id: IDField
    revision: Positive
    artifact_id: IDField


class ReleaseCreate(Command):
    result_id: IDField
    label: Label
