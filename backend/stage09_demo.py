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
from backend.stage09_records import (
    CaptureView,
    ImageView,
    IntegrationView,
    project_to_control,
    publish_control,
    publish_research,
    read_projection_record,
)
from backend.stage09_worker import (
    ENGINE_IDS,
    FIXTURE_CARD,
    FIXTURE_TERMS,
    LocalWorker,
    adapter_name,
    config_document,
    environment_document,
    implementation_document,
    pin,
    read_attempt,
    upload_command,
)
from backend.storage import ArtifactStore
from backend.wire import canonical, record_packet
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
    card = api.artifact(FIXTURE_CARD)
    terms = api.artifact(FIXTURE_TERMS)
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
        research_view, research_pin = publish_research(
            service, research.operator, research.scope, capture_view, link
        )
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
    job = built.research_view.capture.job_id

    def receipts(service):
        return service.read(
            built.research.reader.token,
            built.research.scope,
            lambda records: tuple(
                read_attempt(records, job, attempt)["execution_receipt"] for attempt in (1, 2)
            ),
            private=True,
        )

    source_attempts = receipts(
        Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
    )
    manifest, manifest_digest = create_backup(settings, root / "backup")
    restored = Settings(root / "restored", max_committed_bytes=FIXTURE_BYTES)
    restored_manifest = restore_backup(root / "backup", restored.root, manifest_digest)
    service = Service(restored, ArtifactStore(restored.root, restored.max_artifact_bytes))
    restored_attempts = receipts(service)
    if restored_attempts != source_attempts:
        raise RuntimeError("Restored engine receipts differ")
    verified = stage09_learning.verify(
        service, built.research.reader.token, built.research.scope, built.link
    )
    restored_views = {}
    for grant, expected in (
        (built.research, built.research_view),
        (built.control, built.control_view),
    ):
        stored = service.read(
            grant.reader.token,
            grant.scope,
            lambda records: read_projection_record(records, built.research.reader),
            private=True,
        )
        if stored is None or stored[0].view != expected:
            raise RuntimeError("Restored scoped workspace projection differs")
        entry, projection_digest = stored
        if grant is built.control:
            source = entry.projected_source
            if source is None or source.projection.reference() != built.research_projection:
                raise RuntimeError("Restored projection lost its exact research source")
            restored_views["control"] = entry.view
        else:
            if projection_digest != built.research_projection.sha256:
                raise RuntimeError("Restored research projection lost its exact artifact")
            restored_views["research"] = entry.view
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
        "backup_manifest_sha256": manifest_digest,
        "restored_database_sha256": manifest.database.sha256,
        "restored_artifacts": len(manifest.blobs),
        "restored_bytes": manifest.bytes,
        "restored_semantics": verified,
        "restored_projection_lineage": True,
        "restored_engine_attempts": [
            {
                "attempt": row["attempt"],
                "status": row["status"],
                "engine_status": {step["engine"]: step["status"] for step in row["engine_steps"]},
            }
            for row in restored_attempts
        ],
        "restored_evaluation_recomputed": True,
        "research": restored_views["research"].model_dump(mode="json"),
        "control": restored_views["control"].model_dump(mode="json"),
        "training_link": asdict(built.link),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="fresh fixture path under an existing directory")
    args = parser.parse_args()
    print(json.dumps(drill(args.root.absolute()), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
