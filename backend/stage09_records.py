"""Versioned allowlisted projections of the disposable integration run."""

import json
from base64 import b64encode
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, ValidationError, model_validator

from ai.contracts.core import ArtifactRef
from ai.stage09_fixture import fixture_png
from backend.access import authenticate
from backend.errors import Fault
from backend.schemas import Command, Digest, IDField
from backend.services import Records, Service
from backend.settings import WorkspaceGrant
from backend.stage09_learning import verify_evaluation
from backend.stage09_worker import pin, upload_command, verify_executions
from backend.wire import canonical, decode_packet
from training.records import ResearchError

OPERATION = "stage09.workspace.v1"
Source = Literal["authored_synthetic"]


class ImageView(Command):
    sequence: Annotated[int, Field(ge=1, le=3)]
    revision: Annotated[int, Field(ge=1, le=2)] | None
    disposition: Literal["accepted", "rejected"]
    outcome: Literal["collected", "unchanged", "rejected"]
    evidence_status: Literal["complete", "incomplete"]
    attempts: Annotated[int, Field(ge=1, le=3)]


class CaptureView(Command):
    session_id: IDField
    result_id: IDField
    model_id: IDField
    adapter: Literal["stage09-prism", "stage09-wide-prism"]
    config_id: IDField
    job_id: IDField
    images: Annotated[list[ImageView], Field(min_length=3, max_length=3)]
    preview: Literal["authored_synthetic"] = "authored_synthetic"
    physical_scale: Literal["unavailable"] = "unavailable"
    final_reconstruction: Literal["unavailable"] = "unavailable"
    ar: Literal["unavailable"] = "unavailable"


class EvaluationView(Command):
    dataset_revision: Annotated[int, Field(ge=1, le=128)]
    train_samples: Annotated[int, Field(ge=1, le=128)]
    validation_samples: Annotated[int, Field(ge=1, le=128)]
    interrupted_epoch: Annotated[int, Field(ge=1, le=240)]
    completed_epoch: Annotated[int, Field(ge=1, le=240)]
    validation_mae_m: Annotated[float, Field(ge=0)]
    baseline_mae_m: Annotated[float, Field(ge=0)]
    evidence: Literal["ready_for_review"]
    promotion: Literal["synthetic_only_no_promotion"]


class ResearchPins(Command):
    dataset_id: IDField
    experiment_id: IDField
    candidate_id: IDField


class IntegrationView(Command):
    version: Literal[1] = 1
    source: Source = "authored_synthetic"
    capture: CaptureView
    evaluation: EvaluationView | None = None
    evaluation_source: Literal["research_scope", "authorized_synthetic_projection"] | None = None
    research: ResearchPins | None = None

    @model_validator(mode="after")
    def check_audience_shape(self):
        if ((self.evaluation is None) != (self.evaluation_source is None)) or (
            (self.research is not None) != (self.evaluation_source == "research_scope")
        ):
            raise ValueError("invalid integration projection shape")
        return self


class ArtifactPin(Command):
    identifier: IDField
    sha256: Digest

    @classmethod
    def from_ref(cls, ref: ArtifactRef) -> "ArtifactPin":
        return cls(identifier=ref.identifier, sha256=ref.sha256)

    def reference(self) -> ArtifactRef:
        return ArtifactRef(self.identifier, self.sha256)


class ProjectionSource(Command):
    scope_id: IDField
    identity_id: IDField
    projection: ArtifactPin


class StoredProjection(Command):
    version: Literal[2]
    view: IntegrationView
    training_link: ArtifactPin | None = None
    projected_source: ProjectionSource | None = None


def _research_view(records: Records, capture: CaptureView, link: ArtifactPin) -> IntegrationView:
    try:
        verified = verify_evaluation(records, link.reference())
    except ResearchError as error:
        raise Fault(422, "fixture_evaluation_evidence_invalid") from error
    origin = verified.link.origin
    if (capture.session_id, capture.result_id) != (origin.session_id, origin.result_id):
        raise Fault(422, "fixture_evaluation_result_mismatch")

    def mae(scores):
        return next(score.value for score in scores if score.metric == "mae")

    return IntegrationView(
        capture=capture,
        evaluation=EvaluationView(
            dataset_revision=verified.dataset_revision,
            train_samples=verified.training_targets,
            validation_samples=verified.validation_targets,
            interrupted_epoch=verified.interrupted.epochs_completed,
            completed_epoch=verified.completed.epochs_completed,
            validation_mae_m=mae(verified.completed.validation),
            baseline_mae_m=mae(verified.completed.baseline_validation),
            evidence=verified.candidate.evidence_status,
            promotion=verified.candidate.promotion,
        ),
        evaluation_source="research_scope",
        research=ResearchPins(
            dataset_id=verified.link.dataset.identifier,
            experiment_id=verified.candidate.experiment.identifier,
            candidate_id=verified.link.candidate.identifier,
        ),
    )


def _publish(
    service: Service,
    token: str,
    scope: str,
    record: StoredProjection,
    *,
    source_grant: WorkspaceGrant | None = None,
) -> ArtifactRef:
    body = record.model_dump(mode="json")

    def check(records: Records):
        if records.principal.role != "operator":
            raise Fault(403, "fixture_workspace_forbidden")
        _check_projection(records, record, source_grant)

    def write(records: Records) -> dict:
        check(records)
        return records.upload(upload_command(canonical(body).encode("ascii")))

    def replay(records: Records, saved: dict) -> dict:
        check(records)
        stored, ref = _read_registered(records)
        if stored != record or ref != pin(saved):
            raise Fault(422, "fixture_projection_mismatch")
        return saved

    return pin(
        service.write(
            token, scope, OPERATION, "registered", body, write, private=True, replay=replay
        )
    )


def publish_research(
    service: Service, token: str, scope: str, capture: CaptureView, training_link: ArtifactRef
) -> tuple[IntegrationView, ArtifactRef]:
    link = ArtifactPin.from_ref(training_link)
    view = service.read(
        token, scope, lambda records: _research_view(records, capture, link), private=True
    )
    ref = _publish(
        service, token, scope, StoredProjection(version=2, view=view, training_link=link)
    )
    return view, ref


def publish_control(
    service: Service, token: str, scope: str, capture: CaptureView
) -> IntegrationView:
    view = IntegrationView(capture=capture)
    _publish(service, token, scope, StoredProjection(version=2, view=view))
    return view


def project_to_control(
    service: Service,
    *,
    source: tuple[str, str],
    destination: tuple[str, str],
    capture: CaptureView,
    allow_synthetic_projection: bool,
) -> IntegrationView:
    """Explicit local operator grant for this fixture's aggregate evidence only."""
    if allow_synthetic_projection is not True or source[1] == destination[1]:
        raise Fault(403, "fixture_projection_forbidden")

    def export(records: Records):
        p = records.principal
        if (p.audience, p.purpose, p.role) != ("research", "development", "operator"):
            raise Fault(403, "fixture_projection_forbidden")
        loaded = _read_registered(records)
        if loaded is None:
            raise Fault(404, "not_found")
        saved, ref = loaded
        _check_research_projection(records, saved)
        return saved.view.evaluation, ProjectionSource(
            scope_id=records.scope,
            identity_id=records.identity,
            projection=ArtifactPin.from_ref(ref),
        )

    evaluation, origin = service.read(*source, export, private=True)
    view = IntegrationView(
        capture=capture,
        evaluation=evaluation,
        evaluation_source="authorized_synthetic_projection",
    )
    _publish(
        service,
        *destination,
        StoredProjection(version=2, view=view, projected_source=origin),
        source_grant=WorkspaceGrant(source[1], source[0]),
    )
    return view


def _check_capture(records: Records, capture: CaptureView, *, verify_engines: bool = True) -> None:
    records.session(capture.session_id, for_write=True)
    job = records.read("jobs", capture.job_id)
    result = records.result(capture.result_id)
    if (
        job["created_by"] != records.identity
        or job["session_id"] != capture.session_id
        or result["session_id"] != capture.session_id
        or job["model_id"] != capture.model_id
        or job["config_id"] != capture.config_id
    ):
        raise Fault(422, "fixture_workspace_lineage_mismatch")
    records.download(result["artifact_id"])
    if result["evidence_status"] != "evidence_complete":
        raise Fault(409, "fixture_evidence_unavailable")
    model = records.read("model_registrations", capture.model_id)
    config = records.read("config_versions", capture.config_id)
    rows = records.connection.execute(
        """SELECT i.sequence, i.status, e.after_revision, e.completeness, e.job_id,
                  e.attempt, json_extract(e.record_json, '$.payload.outcome'), e.record_json
           FROM images i JOIN evidence e
             ON e.scope_id=i.scope_id AND e.session_id=i.session_id AND e.image_id=i.id
           WHERE i.scope_id=? AND i.session_id=? ORDER BY i.sequence LIMIT 4""",
        (records.scope, capture.session_id),
    ).fetchall()
    expected = [
        (
            image.sequence,
            image.disposition,
            image.revision,
            image.evidence_status,
            image.attempts,
            image.outcome,
        )
        for image in capture.images
    ]
    if (
        [(*row[:4], *row[5:7]) for row in rows] != expected
        or rows[1]["job_id"] != capture.job_id
        or result["revision"] != 2
        or model["model_key"] != capture.adapter
        or config["profile_id"] != capture.adapter
    ):
        raise Fault(422, "fixture_workspace_lineage_mismatch")
    if verify_engines:
        verify_executions(
            records,
            tuple(
                decode_packet("capture.image_evidence", json.loads(row["record_json"]))
                for row in rows
            ),
        )


def _read_registered(records: Records) -> tuple[StoredProjection, ArtifactRef] | None:
    stored = records.connection.execute(
        """SELECT response_json FROM idempotency WHERE scope_id=? AND identity_id=? AND operation=? AND key='registered'""",
        (records.scope, records.identity, OPERATION),
    ).fetchone()
    if stored is None:
        return None
    ref = pin(json.loads(stored[0]))
    data, _ = records.download(ref.identifier)
    if records.read("artifacts", ref.identifier)["sha256"] != ref.sha256:
        raise Fault(422, "fixture_projection_mismatch")
    try:
        return StoredProjection.model_validate_json(data), ref
    except ValidationError as error:
        raise Fault(503, "fixture_workspace_unavailable") from error


def _check_research_projection(records: Records, stored: StoredProjection) -> None:
    if stored.training_link is None or stored.projected_source is not None:
        raise Fault(422, "fixture_projection_mismatch")
    _check_capture(records, stored.view.capture, verify_engines=False)
    expected = _research_view(records, stored.view.capture, stored.training_link)
    if stored.view != expected:
        raise Fault(422, "fixture_projection_mismatch")


def _check_projection(
    records: Records, stored: StoredProjection, source_grant: WorkspaceGrant | None
) -> None:
    audience = (records.principal.audience, records.principal.purpose)
    if audience == ("research", "development"):
        _check_research_projection(records, stored)
        return
    if audience != ("control", "administration"):
        raise Fault(403, "fixture_workspace_forbidden")
    view, origin = stored.view, stored.projected_source
    if stored.training_link is not None or view.research is not None:
        raise Fault(403, "fixture_projection_forbidden")
    _check_capture(records, view.capture)
    if origin is None:
        if view.evaluation is not None:
            raise Fault(422, "fixture_projection_mismatch")
        return
    # Use a separate server-held research grant only to reverify the exact authorized
    # source. The Control principal and the browser receive no research records.
    if (
        source_grant is None
        or origin.scope_id == records.scope
        or source_grant.scope != origin.scope_id
    ):
        raise Fault(403, "fixture_projection_forbidden")
    principal = authenticate(records.connection, source_grant.token, origin.scope_id)
    if (
        (principal.audience, principal.purpose) != ("research", "development")
        or principal.identity != origin.identity_id
        or principal.role not in ("reader", "operator")
    ):
        raise Fault(403, "fixture_projection_forbidden")
    source = Records(records.connection, principal, records.store, records.max_committed_bytes)
    loaded = _read_registered(source)
    if loaded is None or loaded[1] != origin.projection.reference():
        raise Fault(422, "fixture_projection_mismatch")
    _check_research_projection(source, loaded[0])
    if (
        view.evaluation_source != "authorized_synthetic_projection"
        or view.evaluation != loaded[0].view.evaluation
    ):
        raise Fault(422, "fixture_projection_mismatch")


def read_projection_record(
    records: Records, source_grant: WorkspaceGrant | None = None
) -> tuple[StoredProjection, str] | None:
    registered = _read_registered(records)
    if registered is None:
        return None
    stored, ref = registered
    _check_projection(records, stored, source_grant)
    return stored, ref.sha256


def projection(
    records: Records, source_grant: WorkspaceGrant | None = None
) -> IntegrationView | None:
    stored = read_projection_record(records, source_grant)
    return None if stored is None else stored[0].view


def fixture_thumbnails(records: Records, session_id: str) -> dict[int, str]:
    """Return exact authored originals from the current Research fixture only."""
    if (records.principal.audience, records.principal.purpose) != ("research", "development"):
        raise Fault(403, "fixture_workspace_forbidden")
    view = projection(records)
    if (
        view is None
        or view.capture.session_id != session_id
        or view.capture.adapter != "stage09-prism"
    ):
        raise Fault(404, "fixture_thumbnails_unavailable")
    rows = records.connection.execute(
        """SELECT sequence, original_id FROM images
           WHERE scope_id=? AND session_id=? AND sequence BETWEEN 1 AND 3
           ORDER BY sequence""",
        (records.scope, session_id),
    )
    thumbnails = {}
    for sequence, identifier in rows:
        expected = fixture_png(sequence)
        try:
            artifact = records.read("artifacts", identifier)
            if (
                artifact["kind"],
                artifact["media_type"],
                artifact["sha256"],
                artifact["size_bytes"],
            ) != ("image", "image/png", sha256(expected).hexdigest(), len(expected)):
                continue
            body, _ = records.download(identifier)
        except Fault as error:
            if error.status not in (404, 409):
                raise
            continue
        if body == expected:
            thumbnails[sequence] = b64encode(body).decode("ascii")
    return thumbnails
