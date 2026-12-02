"""Build and restore the bounded Stage 09 capture, RDLS and workspace fixture."""

import argparse
import json
import secrets
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from time import monotonic
from uuid import uuid4

from ai import stage09_fixture as fixture
from ai.contracts.capture import CaptureEvent
from ai.contracts.core import V1, ArtifactRef
from ai.engine import AdapterFault
from ai.registry import ComputeDevice, ConfigPin, EngineId, ModelKey, RegistryEntry
from backend import stage09_learning
from backend.access import Principal, provision
from backend.app import create_app
from backend.backup import create_backup, restore_backup
from backend.database import transaction
from backend.operations import resource_snapshot
from backend.services import Service
from backend.settings import Settings, WorkspaceGrant
from backend.stage06_archive import ScopedArchive
from backend.stage09_records import (
    CaptureView,
    EvaluationView,
    ImageView,
    IntegrationView,
    ResearchPins,
    project_to_control,
    publish_control,
    publish_research,
    read_projection_record,
)
from backend.stage09_worker import (
    ENGINE_IDS,
    LocalWorker,
    adapter_name,
    config_document,
    environment_document,
    implementation_document,
    pin,
    upload_command,
)
from backend.storage import ArtifactStore
from backend.wire import canonical, record_packet
from training.records import load
from training.runner import Attempt
from training.stage06_demo import provenance

FIXTURE_BYTES = 4 * 1024**2


@dataclass(frozen=True, slots=True)
class FixtureGrant:
    scope: str
    operator: str = field(repr=False)
    reader: WorkspaceGrant = field(repr=False)


def fixture_grant(service: Service, audience: str, purpose: str) -> FixtureGrant:
    scope, identity = uuid4().hex, uuid4().hex
    operator, reader = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with transaction(service.settings.database, write=True) as connection:
        provision(connection, Principal(identity, scope, audience, purpose, "operator"), operator)
        provision(connection, Principal(identity, scope, audience, purpose, "reader"), reader)
    return FixtureGrant(scope, operator, WorkspaceGrant(scope, reader))


@dataclass(frozen=True, slots=True)
class FixtureAPI:
    client: object
    grant: FixtureGrant

    def request(self, method: str, route: str, body: dict | None = None, *, key: str | None = None):
        headers = {"Authorization": f"Bearer {self.grant.operator}"}
        if body is not None:
            headers["Idempotency-Key"] = key or uuid4().hex
        response = self.client.request(
            method, f"/api/v1/scopes/{self.grant.scope}{route}", json=body, headers=headers
        )
        if not response.is_success:
            error = response.json().get("error", {}).get("code", "unexpected_response")
            raise RuntimeError(
                f"Canonical fixture request failed with {response.status_code} {error}"
            )
        return response.json()

    def artifact(self, value: dict) -> ArtifactRef:
        return pin(
            self.request("POST", "/artifacts", upload_command(canonical(value).encode("ascii")))
        )


@dataclass(frozen=True, slots=True)
class CaptureSetup:
    session: str
    config: str
    models: dict[EngineId, str]
    environment: ArtifactRef
    code_revision: str


def configure(api: FixtureAPI, profile: str) -> CaptureSetup:
    session = api.request("POST", "/sessions", {"label": "Stage 09 synthetic workflow"})["id"]
    impl = api.artifact(implementation_document())
    card = api.artifact({"purpose": "authored_synthetic", "weights": [], "quality_claim": None})
    terms = api.artifact({"rights": "project-authored fixture", "physical_ground_truth": False})
    model_ids = {}
    for engine in ENGINE_IDS:
        name = adapter_name(engine, profile)
        entry = RegistryEntry(
            ModelKey(name, "fixture-v1"), engine, name, V1, impl, card, terms, (ComputeDevice.CPU,)
        )
        row = api.request("POST", "/models", record_packet("model.registration", entry))
        model_ids[engine] = row["id"]
    config = ConfigPin(profile, 1, api.artifact(config_document(model_ids, profile)))
    row = api.request("POST", "/configurations", record_packet("config.pin", config))
    runtime = provenance()
    return CaptureSetup(
        session, row["id"], model_ids, api.artifact(environment_document(runtime)), runtime[0]
    )


def submit(api: FixtureAPI, setup: CaptureSetup, sequence: int) -> tuple[str, str]:
    route = f"/sessions/{setup.session}/images"
    command = upload_command(fixture.fixture_png(sequence), kind="image", mime="image/png")
    original = pin(api.request("POST", "/artifacts", command))
    event = CaptureEvent(
        setup.session,
        uuid4().hex,
        sequence,
        datetime(2026, 1, 1, tzinfo=UTC),
        original,
        fixture.GRID,
    )
    payload = record_packet("e01.input", event)
    image = api.request("POST", route, payload, key=event.image_id)
    if api.request("POST", route, payload, key=event.image_id) != image:
        raise RuntimeError("Duplicate canonical capture changed the registered image")
    job = api.request(
        "POST",
        "/jobs",
        {
            "session_id": setup.session,
            "model_id": setup.models[EngineId.RECONSTRUCTION],
            "config_id": setup.config,
        },
    )
    return image["id"], job["id"]


def worker_command(setup: CaptureSetup, image: str, job: str, revision: int, attempt: int):
    return dict(
        session=setup.session,
        image=image,
        job=job,
        revision=revision,
        attempt=attempt,
        environment=setup.environment,
        code_revision=setup.code_revision,
    )


def _interrupt(*_):
    raise AdapterFault("fixture_interruption", retryable=True)


def capture(service: Service, api: FixtureAPI, profile: str, *, interrupt: bool) -> CaptureView:
    setup = configure(api, profile)
    views, revision = [], 0
    main_job = None
    for sequence in range(1, fixture.FIXTURE_VIEWS + 1):
        image, job = submit(api, setup, sequence)
        attempt = 1
        if interrupt and sequence == 2:
            interrupted = LocalWorker(service, reconstruct=_interrupt).run(
                api.grant.operator,
                api.grant.scope,
                **worker_command(setup, image, job, revision, 1),
            )
            if interrupted["status"] != "interrupted":
                raise RuntimeError("Fixture worker interruption was not recorded")
            attempt += 1
        worker = LocalWorker(service)
        command = worker_command(setup, image, job, revision, attempt)
        received = worker.run(api.grant.operator, api.grant.scope, **command)
        if received != worker.run(api.grant.operator, api.grant.scope, **command):
            raise RuntimeError("Worker replay did not reproduce its canonical receipt")
        evidence = api.request("GET", "/evidence/" + received["evidence_id"])
        status = "accepted" if received["status"] == "applied" else "rejected"
        revision = received["revision"]
        views.append(
            ImageView(
                sequence=sequence,
                revision=revision if status == "accepted" else None,
                disposition=status,
                outcome=evidence["record"]["payload"]["outcome"],
                evidence_status=evidence["completeness"],
                attempts=attempt,
            )
        )
        if sequence == 2:
            main_job = job
    revision_row = api.request("GET", f"/sessions/{setup.session}/revisions/{revision}")
    result = api.request(
        "POST",
        "/results",
        {
            "session_id": setup.session,
            "revision": revision,
            "artifact_id": revision_row["geometry_id"],
        },
    )
    closed = api.request("PATCH", f"/sessions/{setup.session}", {"status": "closed"})
    if (
        closed["processing_status"] != "complete"
        or result["evidence_status"] != "evidence_complete"
    ):
        raise RuntimeError("Synthetic capture evidence is incomplete")
    return CaptureView(
        session_id=setup.session,
        model_id=setup.models[EngineId.RECONSTRUCTION],
        config_id=setup.config,
        result_id=result["id"],
        job_id=main_job,
        adapter=profile,
        images=views,
    )


@dataclass(frozen=True, slots=True)
class BuiltFixture:
    research: FixtureGrant
    control: FixtureGrant
    link: ArtifactRef
    research_projection: ArtifactRef
    research_view: IntegrationView
    control_view: IntegrationView


def build(settings: Settings, *, project_evaluation: bool = False) -> BuiltFixture:
    from fastapi.testclient import TestClient

    if settings.root.exists() or settings.root.is_symlink() or not settings.root.parent.is_dir():
        raise ValueError("Stage 09 requires a fresh fixture root")
    with TestClient(create_app(settings)) as client:
        service = client.app.state.service
        research = fixture_grant(service, "research", "development")
        control = fixture_grant(service, "control", "administration")
        capture_view = capture(
            service, FixtureAPI(client, research), "stage09-prism", interrupt=True
        )
        trained = stage09_learning.train(
            service, research.operator, research.scope, capture_view.result_id
        )
        link = ArtifactRef(**trained["link"])
        verified = stage09_learning.verify(service, research.operator, research.scope, link)
        attempt = trained["attempt"]
        interrupted = load(
            ScopedArchive(service, research.operator, research.scope),
            ArtifactRef(**trained["interrupted_attempt"]),
            "attempt",
            Attempt,
        )
        evaluation = EvaluationView(
            dataset_revision=2,
            train_samples=verified["training_targets"],
            validation_samples=verified["validation_targets"],
            interrupted_epoch=interrupted.epochs_completed,
            completed_epoch=attempt["epochs_completed"],
            validation_mae_m=attempt["validation"][0]["value"],
            baseline_mae_m=attempt["baseline_validation"][0]["value"],
            evidence=verified["candidate"]["evidence_status"],
            promotion=verified["candidate"]["promotion"],
        )
        research_view = IntegrationView(
            capture=capture_view,
            evaluation=evaluation,
            evaluation_source="research_scope",
            research=ResearchPins(
                dataset_id=trained["dataset"]["identifier"],
                experiment_id=trained["experiment"]["identifier"],
                candidate_id=trained["candidate_reference"]["identifier"],
            ),
        )
        research_pin = publish_research(service, research.operator, research.scope, research_view)
        control_capture = capture(
            service, FixtureAPI(client, control), "stage09-wide-prism", interrupt=False
        )
        if project_evaluation:
            control_view = project_to_control(
                service,
                source=(research.operator, research.scope),
                destination=(control.operator, control.scope),
                capture=control_capture,
                allow_synthetic_projection=True,
            )
        else:
            control_view = publish_control(
                service, control.operator, control.scope, control_capture
            )
    return BuiltFixture(research, control, link, research_pin, research_view, control_view)


def drill(root: Path) -> dict:
    started = monotonic()
    root.mkdir()
    settings = Settings(root / "source", max_committed_bytes=FIXTURE_BYTES)
    built = build(settings, project_evaluation=True)
    manifest, digest = create_backup(settings, root / "backup")
    restored = Settings(root / "restored", max_committed_bytes=FIXTURE_BYTES)
    restored_manifest = restore_backup(root / "backup", restored.root, digest)
    service = Service(restored, ArtifactStore(restored.root, restored.max_artifact_bytes))
    verified = stage09_learning.verify(
        service, built.research.reader.token, built.research.scope, built.link
    )
    for grant, expected in (
        (built.research, built.research_view),
        (built.control, built.control_view),
    ):
        stored = service.read(grant.reader.token, grant.scope, read_projection_record, private=True)
        if stored is None or stored[0].view != expected:
            raise RuntimeError("Restored scoped workspace projection differs")
        if (
            grant is built.control
            and stored[0].projected_source_sha256 != built.research_projection.sha256
        ):
            raise RuntimeError("Restored projection lost its research source digest")
        if grant is built.research and stored[1] != built.research_projection.sha256:
            raise RuntimeError("Restored research projection lost its exact artifact")
    if (
        manifest != restored_manifest
        or sha256(restored.database.read_bytes()).hexdigest() != manifest.database.sha256
    ):
        raise RuntimeError("Restored database or snapshot manifest differs")
    return {
        "run_id": uuid4().hex,
        "code_revision": provenance()[0],
        "source": "authored_synthetic",
        "elapsed_seconds": round(monotonic() - started, 6),
        "resources": resource_snapshot(root).model_dump(),
        "backup_manifest_sha256": digest,
        "restored_database_sha256": manifest.database.sha256,
        "restored_artifacts": len(manifest.blobs),
        "restored_bytes": manifest.bytes,
        "restored_semantics": verified,
        "restored_projection_lineage": True,
        "research": built.research_view.model_dump(mode="json"),
        "control": built.control_view.model_dump(mode="json"),
        "training_link": asdict(built.link),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="fresh fixture path under an existing directory")
    args = parser.parse_args()
    print(json.dumps(drill(args.root.absolute()), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
