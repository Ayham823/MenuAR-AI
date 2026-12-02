"""Versioned allowlisted projections of the disposable integration run."""

import json
from typing import Annotated, Literal

from pydantic import Field, ValidationError, model_validator

from ai.contracts.core import ArtifactRef
from backend.errors import Fault
from backend.schemas import Command, Digest, IDField
from backend.services import Records, Service
from backend.stage09_worker import pin, upload_command
from backend.wire import canonical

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


class StoredProjection(Command):
    view: IntegrationView
    projected_source_sha256: Digest | None = None


def _publish(
    service: Service,
    token: str,
    scope: str,
    projection: StoredProjection,
) -> ArtifactRef:
    body = projection.model_dump(mode="json")

    def write(records: Records) -> dict:
        principal = records.principal
        view = projection.view
        is_control = (principal.audience, principal.purpose) == ("control", "administration")
        if principal.role != "operator" or (
            not is_control
            and (principal.audience, principal.purpose) != ("research", "development")
        ):
            raise Fault(403, "fixture_workspace_forbidden")
        if is_control:
            if view.research is not None or (
                view.evaluation is not None
                and (
                    view.evaluation_source != "authorized_synthetic_projection"
                    or projection.projected_source_sha256 is None
                )
            ):
                raise Fault(403, "fixture_projection_forbidden")
        elif (
            projection.projected_source_sha256 is not None
            or view.evaluation_source != "research_scope"
        ):
            raise Fault(403, "fixture_projection_forbidden")
        _check_view(records, view)
        return records.upload(upload_command(canonical(body).encode("ascii")))

    return pin(service.write(token, scope, OPERATION, "registered", body, write, private=True))


def publish_research(
    service: Service, token: str, scope: str, view: IntegrationView
) -> ArtifactRef:
    if view.evaluation_source != "research_scope":
        raise Fault(403, "fixture_projection_forbidden")
    return _publish(service, token, scope, StoredProjection(view=view))


def publish_control(
    service: Service, token: str, scope: str, capture: CaptureView
) -> IntegrationView:
    view = IntegrationView(capture=capture)
    _publish(service, token, scope, StoredProjection(view=view))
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
        stored = read_projection_record(records)
        if stored is None:
            raise Fault(404, "not_found")
        saved, digest = stored
        if saved.view.evaluation is None or saved.view.evaluation_source != "research_scope":
            raise Fault(403, "fixture_projection_forbidden")
        return saved.view.evaluation, digest

    evaluation, digest = service.read(*source, export, private=True)
    view = IntegrationView(
        capture=capture,
        evaluation=evaluation,
        evaluation_source="authorized_synthetic_projection",
    )
    _publish(service, *destination, StoredProjection(view=view, projected_source_sha256=digest))
    return view


def _check_capture(records: Records, capture: CaptureView) -> None:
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
                  e.attempt, json_extract(e.record_json, '$.payload.outcome')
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
        [(*row[:4], *row[5:]) for row in rows] != expected
        or rows[1]["job_id"] != capture.job_id
        or result["revision"] != 2
        or model["model_key"] != capture.adapter
        or config["profile_id"] != capture.adapter
    ):
        raise Fault(422, "fixture_workspace_lineage_mismatch")


def _check_view(records: Records, view: IntegrationView) -> None:
    _check_capture(records, view.capture)
    if view.research is not None:
        for identifier in (
            view.research.dataset_id,
            view.research.experiment_id,
            view.research.candidate_id,
        ):
            records.download(identifier)


def read_projection_record(records: Records) -> tuple[StoredProjection, str] | None:
    stored = records.connection.execute(
        """SELECT response_json FROM idempotency WHERE scope_id=? AND identity_id=? AND operation=? AND key='registered'""",
        (records.scope, records.identity, OPERATION),
    ).fetchone()
    if stored is None:
        return None
    identifier = json.loads(stored[0])["id"]
    data, _ = records.download(identifier)
    digest = records.read("artifacts", identifier)["sha256"]
    try:
        stored_view = StoredProjection.model_validate_json(data)
    except ValidationError as error:
        raise Fault(503, "fixture_workspace_unavailable") from error
    view = stored_view.view
    is_control = records.principal.audience == "control"
    if (is_control and view.research is not None) or (
        not is_control and view.evaluation_source != "research_scope"
    ):
        raise Fault(403, "fixture_projection_forbidden")
    _check_view(records, view)
    return stored_view, digest


def projection(records: Records) -> IntegrationView | None:
    stored = read_projection_record(records)
    return None if stored is None else stored[0].view
