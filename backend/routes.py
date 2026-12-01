"""Versioned HTTP routes for the three scoped platform audiences."""

from dataclasses import dataclass, field
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend import repository as db
from backend.errors import Fault
from backend.operations import note_control_owner
from backend.schemas import (
    ArtifactUpload,
    AttemptCreate,
    JobCreate,
    Packet,
    PathID,
    ReleaseCreate,
    ResultCreate,
    RevisionCommit,
    SessionCreate,
    SessionStatus,
)
from backend.services import Service, public_row
from backend.wire import describe

router = APIRouter(prefix="/api/v1")
scoped = APIRouter(prefix="/scopes/{scope_id}")
bearer = HTTPBearer(auto_error=False)
Key = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")
]
Revision = Annotated[int, Path(ge=0, le=2**63 - 1)]
Attempt = Annotated[int, Path(ge=1, le=2**63 - 1)]


@dataclass(frozen=True, slots=True)
class Bound:
    service: Service
    request: Request = field(repr=False)
    token: str = field(repr=False)
    scope: str
    operation: str

    def read(self, action, *, private=False):
        def observe(records):
            note_control_owner(self.request, records.principal)
            return action(records)

        return self.service.read(self.token, self.scope, observe, private=private)

    def write(self, key, body, action, *, private=False, replay=None):
        command = body.model_dump(mode="json", by_alias=True)

        def observe(records):
            note_control_owner(self.request, records.principal)
            return action(records, command)

        def observe_replay(records, saved):
            note_control_owner(self.request, records.principal)
            return saved if replay is None else replay(records, saved)

        return self.service.write(
            self.token,
            self.scope,
            self.operation,
            key,
            command,
            observe,
            private=private,
            replay=observe_replay,
        )


def bind(
    request: Request,
    scope_id: PathID,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Bound:
    if credentials is None:
        raise Fault(401, "authentication_required")
    return Bound(
        request.app.state.service,
        request,
        credentials.credentials,
        scope_id,
        f"{request.method} {request.url.path}",
    )


Context = Annotated[Bound, Depends(bind)]


def wire_contract(name: str) -> dict:
    return {
        "externalDocs": {"description": f"{name} JSON Schema", "url": f"/api/v1/contracts/{name}"}
    }


@router.get("/contracts/{name}", tags=["contracts"])
def contract_schema(name: str):
    return describe(name)


@scoped.post("/artifacts", status_code=201, tags=["artifacts"])
def upload(context: Context, key: Key, body: ArtifactUpload):
    return context.write(key, body, lambda r, data: r.upload(data))


@scoped.get("/artifacts/{artifact_id}", tags=["artifacts"])
def artifact(context: Context, artifact_id: PathID):
    return context.read(lambda r: r.read("artifacts", artifact_id))


@scoped.get("/artifacts/{artifact_id}/content", response_class=Response, tags=["artifacts"])
def content(context: Context, artifact_id: PathID):
    data, media_type = context.read(lambda r: r.download(artifact_id))
    return Response(data, media_type=media_type, headers={"Content-Disposition": "attachment"})


@scoped.post("/sessions", status_code=201, tags=["capture"])
def create_session(context: Context, key: Key, body: SessionCreate):
    return context.write(
        key,
        body,
        lambda r, data: r.create_session(data),
        replay=lambda r, saved: r.read_session(saved["id"]),
    )


@scoped.get("/sessions/{session_id}", tags=["capture"])
def session(context: Context, session_id: PathID):
    return context.read(lambda r: r.read_session(session_id))


@scoped.patch("/sessions/{session_id}", tags=["capture"])
def close_session(context: Context, session_id: PathID, key: Key, body: SessionStatus):
    return context.write(
        key,
        body,
        lambda r, _: r.close_session(session_id),
        replay=lambda r, saved: r.read_session(saved["id"]),
    )


@scoped.post(
    "/sessions/{session_id}/images",
    status_code=201,
    tags=["capture"],
    openapi_extra=wire_contract("e01.input"),
)
def submit_image(context: Context, session_id: PathID, key: Key, body: Packet):
    return context.write(key, body, lambda r, data: r.submit_image(session_id, data))


@scoped.get("/sessions/{session_id}/images/{image_id}", tags=["capture"])
def image(context: Context, session_id: PathID, image_id: PathID):
    return context.read(lambda r: r.read_image(session_id, image_id))


@scoped.patch(
    "/sessions/{session_id}/images/{image_id}",
    tags=["capture"],
    openapi_extra=wire_contract("capture.assessment"),
)
def assess_image(context: Context, session_id: PathID, image_id: PathID, key: Key, body: Packet):
    return context.write(key, body, lambda r, data: r.assess_image(session_id, image_id, data))


@scoped.post(
    "/sessions/{session_id}/revisions",
    status_code=201,
    tags=["reconstruction"],
    openapi_extra={
        **wire_contract("e03.output"),
        "x-spatial-schema": "/api/v1/contracts/e02.output",
    },
)
def add_revision(context: Context, session_id: PathID, key: Key, body: RevisionCommit):
    return context.write(key, body, lambda r, data: r.add_revision(session_id, data), private=True)


@scoped.get(
    "/sessions/{session_id}/revisions/{revision}",
    tags=["reconstruction"],
    openapi_extra=wire_contract("reconstruction.state"),
)
def revision(context: Context, session_id: PathID, revision: Revision):
    return context.read(lambda r: r.read_revision(session_id, revision), private=True)


@scoped.post(
    "/models", status_code=201, tags=["registry"], openapi_extra=wire_contract("model.registration")
)
def register_model(context: Context, key: Key, body: Packet):
    return context.write(key, body, lambda r, data: r.register_model(data), private=True)


@scoped.get("/models/{model_id}", tags=["registry"])
def model(context: Context, model_id: PathID):
    return context.read(lambda r: r.read("model_registrations", model_id), private=True)


@scoped.post(
    "/configurations", status_code=201, tags=["registry"], openapi_extra=wire_contract("config.pin")
)
def add_config(context: Context, key: Key, body: Packet):
    return context.write(key, body, lambda r, data: r.add_config(data), private=True)


@scoped.get("/configurations/{config_id}", tags=["registry"])
def configuration(context: Context, config_id: PathID):
    return context.read(lambda r: r.read("config_versions", config_id), private=True)


@scoped.post("/jobs", status_code=201, tags=["jobs"])
def create_job(context: Context, key: Key, body: JobCreate):
    return context.write(key, body, lambda r, data: r.create_job(data), private=True)


@scoped.get("/jobs/{job_id}", tags=["jobs"])
def job(context: Context, job_id: PathID):
    return context.read(lambda r: r.read("jobs", job_id), private=True)


@scoped.post("/jobs/{job_id}/attempts", status_code=201, tags=["jobs"])
def add_attempt(context: Context, job_id: PathID, key: Key, body: AttemptCreate):
    return context.write(key, body, lambda r, data: r.add_attempt(job_id, data), private=True)


@scoped.get("/jobs/{job_id}/attempts/{attempt}", tags=["jobs"])
def attempt(context: Context, job_id: PathID, attempt: Attempt):
    return context.read(
        lambda r: public_row(db.attempt(r.connection, r.scope, job_id, attempt)), private=True
    )


@scoped.post(
    "/sessions/{session_id}/evidence",
    status_code=201,
    tags=["evidence"],
    openapi_extra=wire_contract("capture.image_evidence"),
)
def add_evidence(context: Context, session_id: PathID, key: Key, body: Packet):
    return context.write(
        key,
        body,
        lambda r, data: r.add_evidence(session_id, data),
        private=True,
        replay=lambda r, saved: r.read("evidence", saved["id"]),
    )


@scoped.get("/evidence/{evidence_id}", tags=["evidence"])
def evidence(context: Context, evidence_id: PathID):
    return context.read(lambda r: r.read("evidence", evidence_id), private=True)


@scoped.post("/results", status_code=201, tags=["results"])
def add_result(context: Context, key: Key, body: ResultCreate):
    return context.write(
        key,
        body,
        lambda r, data: r.add_result(data),
        private=True,
        replay=lambda r, saved: r.result(saved["id"]),
    )


@scoped.get("/results/{result_id}", tags=["results"])
def result(context: Context, result_id: PathID):
    return context.read(lambda r: r.read("results", result_id))


@scoped.post("/releases", status_code=201, tags=["results"])
def add_release(context: Context, key: Key, body: ReleaseCreate):
    return context.write(
        key,
        body,
        lambda r, data: r.add_release(data),
        private=True,
        replay=lambda r, saved: r.release(saved["id"], require_complete=True),
    )


@scoped.get("/releases/{release_id}", tags=["results"])
def release(context: Context, release_id: PathID):
    return context.read(lambda r: r.read("releases", release_id))


router.include_router(scoped)
