"""Version 1 browser projections of allowlisted canonical development records."""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from backend import repository
from backend.errors import Fault
from backend.schemas import Command, IDField
from backend.services import Records
from frontend.catalog import Platform


class RecordKind(StrEnum):
    SESSION = "session"
    MODEL = "model"
    CONFIGURATION = "configuration"
    JOB = "job"
    RESULT = "result"


Revision = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,18}$")]


class SessionView(Command):
    kind: Literal["session"] = "session"
    id: IDField
    label: str
    status: Literal["open", "closed"]
    processing_status: Literal["capture_only", "awaiting_capture", "incomplete", "complete"]


class ModelView(Command):
    kind: Literal["model"] = "model"
    id: IDField
    model_key: str
    model_revision: str


class ConfigurationView(Command):
    kind: Literal["configuration"] = "configuration"
    id: IDField
    profile_id: str
    revision: Revision


class JobView(Command):
    kind: Literal["job"] = "job"
    id: IDField
    session_id: IDField
    model_id: IDField
    config_id: IDField


class ResultView(Command):
    kind: Literal["result"] = "result"
    id: IDField
    session_id: IDField
    revision: Revision
    evidence_status: Literal["staged", "incomplete", "evidence_complete"]


type RecordView = Annotated[
    SessionView | ModelView | ConfigurationView | JobView | ResultView,
    Field(discriminator="kind"),
]


class Overview(Command):
    source: Literal["scoped_development"] = "scoped_development"
    sessions: Annotated[list[SessionView], Field(max_length=6)]


def _session(row: dict) -> SessionView:
    return SessionView(
        id=row["id"],
        label=row["label"],
        status=row["status"],
        processing_status=row["processing_status"],
    )


def overview(records: Records) -> Overview:
    rows = records.connection.execute(
        """SELECT id FROM sessions WHERE scope_id = ? AND (? = 'administrator' OR created_by = ?)
           ORDER BY created_at DESC, id DESC LIMIT 6""",
        (records.scope, records.principal.role, records.identity),
    ).fetchall()
    return Overview(sessions=[_session(records.read_session(row[0])) for row in rows])


def record(records: Records, platform: Platform, kind: RecordKind, identifier: str) -> RecordView:
    if kind is RecordKind.SESSION:
        records.session(identifier, for_write=True)
        return _session(records.read_session(identifier))
    if platform is not Platform.CONTROL:
        raise Fault(403, "workspace_record_forbidden")
    if kind is RecordKind.MODEL:
        row = records.read("model_registrations", identifier)
        return ModelView(
            id=row["id"], model_key=row["model_key"], model_revision=row["model_revision"]
        )
    if kind is RecordKind.CONFIGURATION:
        row = records.read("config_versions", identifier)
        return ConfigurationView(
            id=row["id"], profile_id=row["profile_id"], revision=str(row["revision"])
        )
    if kind is RecordKind.JOB:
        row = records.read("jobs", identifier)
        records.principal.own(row["created_by"])
        records.session(row["session_id"], for_write=True)
        return JobView(
            id=row["id"],
            session_id=row["session_id"],
            model_id=row["model_id"],
            config_id=row["config_id"],
        )

    if kind is RecordKind.RESULT:
        row = repository.find(records.connection, "results", records.scope, identifier)
        records.session(row["session_id"], for_write=True)
        row = records.result(identifier)
        return ResultView(
            id=row["id"],
            session_id=row["session_id"],
            revision=str(row["revision"]),
            evidence_status=row["evidence_status"],
        )
    raise Fault(404, "not_found")
