"""End-to-end synthetic foundation tests across canonical ports."""

import json
import secrets
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from ai import stage09_fixture as fixture
from ai.contracts.core import V1, ArtifactRef
from ai.engine import AdapterFault
from ai.registry import EngineId
from backend import stage09_demo as demo
from backend import stage09_learning as learning
from backend import stage09_worker as worker_module
from backend.access import Principal, provision
from backend.app import create_app
from backend.backup import BackupError, create_backup, restore_backup
from backend.database import transaction
from backend.errors import Fault
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ScopedArchive
from backend.stage09_records import (
    OPERATION,
    _check_research_projection,
    project_to_control,
    projection,
    publish_research,
    read_projection_record,
)
from backend.stage09_worker import LocalWorker, upload_command
from backend.storage import ArtifactStore
from backend.wire import canonical, decode_packet
from frontend.catalog import Platform
from training.records import ResearchError, load, save
from training.runner import CHECKPOINT_VERSION, Attempt, Candidate, Checkpoint


class WorkerTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "source"
        client = self.enterContext(TestClient(create_app(Settings(self.root))))
        self.service = client.app.state.service
        self.grant = demo.fixture_grant(self.service, "research", "development")
        self.http = demo.FixtureAPI(client, self.grant)
        self.setup = demo.configure(self.http, "stage09-prism")
        self.image, self.job = demo.submit(self.http, self.setup, 1)
        self.command = demo.worker_command(self.setup, self.image, self.job, 0, 1)

    def execute(self, worker=None, **changes):
        return (worker or LocalWorker(self.service)).run(
            self.grant.operator, self.grant.scope, **{**self.command, **changes}
        )

    def test_decision_timeout_replays_without_advancing_revision(self):
        with patch.object(
            worker_module.capture_decision.MockDecision, "__call__", side_effect=TimeoutError
        ) as provider:
            failed = self.execute()
            self.assertEqual(failed["status"], "interrupted")
            step = next(s for s in failed["engine_steps"] if s["engine"] == "E06")
            self.assertEqual(step["reason"], "decision_unavailable")
            self.assertTrue(step["retryable"])
            self.assertEqual(self.execute(), failed)
            provider.assert_called_once()
        image = self.http.request("GET", f"/sessions/{self.setup.session}/images/{self.image}")
        self.assertEqual(image["status"], "pending")
        recovered = self.execute(attempt=2)
        self.assertEqual(recovered["status"], "applied")
        self.assertEqual(self.execute(attempt=2), recovered)

    def test_durable_failure_receipt_then_interruption_and_safe_retry(self):
        failure = LocalWorker(self.service, reconstruct=lambda *_: {"untrusted": True})
        first = self.execute(failure)
        self.assertEqual(first["status"], "adapter_failure")
        self.assertEqual(self.execute(), first)
        row = self.http.request("GET", f"/sessions/{self.setup.session}/images/{self.image}")
        self.assertEqual(row["status"], "pending")
        with self.assertRaisesRegex(RuntimeError, "pending_images"):
            self.http.request("PATCH", f"/sessions/{self.setup.session}", {"status": "closed"})

        def interrupt(*_):
            raise AdapterFault("fixture_stop", retryable=True)

        second = self.execute(LocalWorker(self.service, reconstruct=interrupt), attempt=2)
        self.assertEqual(second["status"], "interrupted")
        self.assertTrue(second["fault_injected"])
        third = self.execute(attempt=3)
        self.assertEqual(third["status"], "applied")
        self.assertEqual(self.execute(attempt=3), third)
        state = self.http.request("GET", f"/sessions/{self.setup.session}/revisions/1")["state"]
        self.assertEqual(state["payload"]["phase"], "collecting")
        self.assertIsNone(state["payload"]["geometry"]["value"])
        self.assertEqual(
            self.http.request("GET", f"/jobs/{self.job}/attempts/3")["status"], "succeeded"
        )

    def test_engine_receipt_carries_pins_and_rejection_skips_only_dependent_stages(self):
        self.execute()
        second, second_job = demo.submit(self.http, self.setup, 2)
        preview = self.execute(image=second, job=second_job, revision=1)
        self.assertEqual(preview["evidence_class"], "authored_synthetic")
        self.assertEqual(preview["configuration_id"], self.setup.config)
        self.assertEqual(preview["device"], "cpu")
        steps = {step["engine"]: step for step in preview["engine_steps"]}
        self.assertEqual(set(steps), {engine.value for engine in EngineId})
        self.assertEqual(
            [key for key, step in steps.items() if step["status"] == "succeeded"],
            ["E01", "E02", "E03", "E04", "E05", "E06"],
        )
        lineage = self.http.request("GET", "/evidence/" + preview["evidence_id"])["record"][
            "payload"
        ]["lineage"]
        self.assertEqual(
            steps["E03"]["registration_id"], self.setup.models[EngineId.RECONSTRUCTION]
        )
        self.assertEqual(steps["E03"]["implementation"], lineage["models"][2]["implementation"])
        self.assertEqual(steps["E03"]["model"], lineage["models"][2]["model"])
        self.assertEqual(steps["E03"]["weights"], [])
        self.assertEqual(steps["E07"]["reason"], "fixture_provider_unavailable")

        third, third_job = demo.submit(self.http, self.setup, 3)
        rejected = self.execute(image=third, job=third_job, revision=2)
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["revision"], 2)
        self.assertEqual(
            [step["engine"] for step in rejected["engine_steps"] if step["status"] == "succeeded"],
            ["E01", "E06"],
        )
        self.assertEqual(rejected["engine_steps"][1]["reason"], "capture_rejected")
        saved = self.http.request("GET", f"/jobs/{third_job}/attempts/1")["execution_receipt"]
        self.assertEqual(saved, rejected)

    def test_valid_artifact_digest_with_wrong_checkpoint_content_fails_before_revision(self):
        prepare = worker_module._prepared

        def substitute(records, command, configuration):
            refs = prepare(records, command, configuration)
            refs["checkpoint"] = {
                "id": (
                    pin := worker_module._put(
                        records, {"schema": "menuar.synthetic-revision.v1", "revision": 17}
                    )
                ).identifier,
                "sha256": pin.sha256,
            }
            return refs

        with patch("backend.stage09_worker._prepared", side_effect=substitute):
            failed = self.execute()
        self.assertEqual(failed["status"], "adapter_failure")
        self.assertNotIn("evidence_id", failed)
        self.assertEqual(failed["engine_steps"][2]["status"], "failed")
        self.assertEqual(failed["engine_steps"][2]["reason"], "fixture_artifact_content_mismatch")
        self.assertFalse(failed["engine_steps"][2]["retryable"])
        self.assertEqual(failed["engine_steps"][3]["reason"], "upstream_failure")
        self.assertEqual(
            self.http.request("GET", f"/jobs/{self.job}/attempts/1")["execution_receipt"],
            failed,
        )
        self.assertEqual(self.execute(), failed)
        self.assertEqual(
            self.http.request("GET", f"/sessions/{self.setup.session}/images/{self.image}")[
                "status"
            ],
            "pending",
        )

    def test_engine_receipt_stays_with_the_job_owner(self):
        self.execute()
        key = secrets.token_urlsafe(32)
        with transaction(self.service.settings.database, write=True) as connection:
            provision(
                connection,
                Principal(uuid4().hex, self.grant.scope, "research", "development", "reader"),
                key,
            )
        response = self.http.client.get(
            f"/api/v1/scopes/{self.grant.scope}/jobs/{self.job}/attempts/1",
            headers={"Authorization": f"Bearer {key}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("execution_receipt", response.json())

    def test_model_terms_are_bound_before_execution(self):
        with patch("backend.stage09_worker.FIXTURE_TERMS", {"rights": "substituted"}):
            with self.assertRaisesRegex(Fault, "fixture_model_provenance_mismatch"):
                self.execute()
        self.assertEqual(self.execute()["status"], "applied")

    def test_fault_hook_cannot_publish_success_under_real_adapter_identity(self):
        first = self.execute(LocalWorker(self.service, reconstruct=fixture.reconstruct))
        self.assertEqual(first["status"], "adapter_failure")
        self.assertTrue(first["fault_injected"])
        self.assertNotIn("evidence_id", first)
        self.assertEqual(self.execute(attempt=2)["status"], "applied")

    def test_wire_client_cannot_claim_worker_execution(self):
        applied = self.execute()
        evidence = self.http.request("GET", f"/evidence/{applied['evidence_id']}")["record"]
        self.assertIsNotNone(evidence["payload"]["lineage"]["execution"])
        with self.assertRaisesRegex(RuntimeError, "worker_execution_evidence_required"):
            self.http.request("POST", f"/sessions/{self.setup.session}/evidence", evidence)

    def test_stale_revision_and_job_binding_leave_canonical_state_intact(self):
        other_image, job = demo.submit(self.http, self.setup, 2)
        first = self.execute()
        with self.assertRaisesRegex(Fault, "revision_conflict"):
            self.execute(image=other_image, job=job)
        second = self.execute(image=other_image, job=job, revision=1)
        self.assertEqual([first["revision"], second["revision"]], [1, 2])
        with self.assertRaisesRegex(Fault, "idempotency_conflict"):
            self.execute(image=other_image, revision=1)
        with self.assertRaisesRegex(Fault, "fixture_code_revision_mismatch"):
            self.execute(code_revision="0" * 40)

    def test_missing_and_corrupt_original_fail_then_exact_bytes_allow_retry(self):
        row = self.http.request("GET", f"/sessions/{self.setup.session}/images/{self.image}")
        original = self.root / "blobs" / row["original_id"]
        held = original.with_name("held-test-original")
        original.rename(held)
        with self.assertRaisesRegex(Fault, "artifact_unavailable"):
            self.execute()
        original.write_bytes(b"corrupt")
        with self.assertRaisesRegex(Fault, "artifact_unavailable"):
            self.execute()
        original.write_bytes(held.read_bytes())
        self.assertEqual(self.execute()["status"], "applied")

    def test_corrupt_preview_pin_rejects_idempotent_replay_and_backup(self):
        self.execute()
        image, job = demo.submit(self.http, self.setup, 2)
        completed = self.execute(image=image, job=job, revision=1)
        self.assertEqual(completed["revision"], 2)
        row = self.http.request("GET", f"/sessions/{self.setup.session}/revisions/2")
        path = self.root / "blobs" / row["geometry_id"]
        path.write_bytes(b"corrupt")
        with self.assertRaisesRegex(Fault, "artifact_unavailable"):
            self.execute(image=image, job=job, revision=1)
        with self.assertRaisesRegex(BackupError, "committed_artifact_unavailable"):
            create_backup(Settings(self.root), self.root.parent / "backup")
        self.assertFalse((self.root.parent / "backup" / "manifest.json").exists())

    def test_invalid_wire_payload_and_non_fixture_capture_are_refused(self):
        with self.assertRaisesRegex(RuntimeError, "422"):
            self.http.request(
                "POST",
                f"/sessions/{self.setup.session}/images",
                {
                    "schema": "e01.input",
                    "version": {"major": 2, "minor": 0},
                    "payload": {},
                },
            )
        self.execute()
        row = self.http.request("GET", f"/sessions/{self.setup.session}/images/{self.image}")
        # This is valid Stage 05 wire input, but Stage 09 only processes authored fixture bytes.
        packet = row["event"]
        packet["payload"].update(sequence=2, image_id=uuid4().hex)
        foreign = self.http.request("POST", f"/sessions/{self.setup.session}/images", packet)
        job = self.http.request(
            "POST",
            "/jobs",
            {
                "session_id": self.setup.session,
                "model_id": self.setup.models[EngineId.RECONSTRUCTION],
                "config_id": self.setup.config,
            },
        )
        with self.assertRaisesRegex(Fault, "unsupported_fixture_input"):
            self.execute(image=foreign["id"], job=job["id"], revision=1)
        self.assertEqual(
            self.http.request("GET", f"/sessions/{self.setup.session}/images/{foreign['id']}")[
                "status"
            ],
            "pending",
        )

    def test_resource_budget_refuses_work_and_retry_can_use_original_budget(self):
        with patch("backend.stage09_worker.peak_rss_bytes", return_value=1024**3):
            with self.assertRaisesRegex(Fault, "fixture_worker_memory_budget"):
                self.execute()
        limited = Service(Settings(self.root, max_committed_bytes=1), self.service.store)
        with self.assertRaises(Fault) as detected:
            self.execute(LocalWorker(limited))
        self.assertEqual(
            (detected.exception.status, detected.exception.code), (507, "storage_budget_exceeded")
        )
        with self.assertRaisesRegex(RuntimeError, "not_found"):
            self.http.request("GET", f"/jobs/{self.job}/attempts/1")
        self.assertEqual(self.execute()["status"], "applied")

    def test_foreign_purposes_and_mismatched_model_have_no_attempt_side_effects(self):
        alternate_job = self.http.request(
            "POST",
            "/jobs",
            {
                "session_id": self.setup.session,
                "model_id": self.setup.models[EngineId.CAPTURE],
                "config_id": self.setup.config,
            },
        )
        with self.assertRaisesRegex(Fault, "fixture_config_mismatch"):
            self.execute(job=alternate_job["id"])
        with self.assertRaisesRegex(Fault, "not_found"):
            worker = LocalWorker(self.service)
            worker.run(self.grant.operator, uuid4().hex, **self.command)
        # Empty synthetic custody scope exercises policy without reading any Locked Test data.
        scope, identity, token = uuid4().hex, uuid4().hex, secrets.token_urlsafe(32)
        with transaction(self.service.settings.database, write=True) as connection:
            provision(
                connection, Principal(identity, scope, "control", "locked_test", "custodian"), token
            )
        with self.assertRaisesRegex(Fault, "fixture_worker_scope_forbidden"):
            LocalWorker(self.service).run(token, scope, **self.command)
        with self.assertRaisesRegex(Fault, "forbidden"):
            LocalWorker(self.service).run(self.grant.reader.token, self.grant.scope, **self.command)


class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = cls.enterClassContext(TemporaryDirectory())
        cls.drill_root = Path(directory) / "drill"
        cls.drill_result = demo.drill(cls.drill_root)

    def test_backup_report_digest_matches_manifest_and_excludes_projections(self):
        manifest = self.drill_root / "backup" / "manifest.json"
        reported = self.drill_result["backup_manifest_sha256"]
        self.assertEqual(reported, sha256(manifest.read_bytes()).hexdigest())

        with transaction(Settings(self.drill_root / "restored").database) as connection:
            projections = connection.execute(
                """SELECT artifacts.sha256 FROM idempotency
                   JOIN artifacts ON artifacts.scope_id=idempotency.scope_id
                     AND artifacts.id=json_extract(idempotency.response_json, '$.id')
                   WHERE operation=? AND key='registered'""",
                (OPERATION,),
            ).fetchall()
        self.assertEqual(len(projections), 2)
        self.assertNotIn(reported, [row["sha256"] for row in projections])

    def test_disposable_restore_replays_both_views_and_training_lineage(self):
        result = self.drill_result
        self.assertGreater(result["restored_artifacts"], 60)
        self.assertTrue(result["restored_semantics"]["checkpoint_replayed"])
        self.assertTrue(result["restored_projection_lineage"])
        self.assertTrue(result["restored_evaluation_recomputed"])
        research, control = result["research"], result["control"]
        self.assertEqual([v["revision"] for v in research["capture"]["images"]], [1, 2, None])
        self.assertEqual([v["attempts"] for v in research["capture"]["images"]], [1, 2, 1])
        self.assertNotEqual(research["capture"]["adapter"], control["capture"]["adapter"])
        self.assertNotEqual(research["capture"]["session_id"], control["capture"]["session_id"])
        self.assertEqual(research["evaluation"]["train_samples"], 8)
        self.assertEqual(research["evaluation"]["validation_samples"], 4)
        self.assertEqual(research["evaluation"]["dataset_revision"], 2)
        self.assertEqual(research["evaluation"]["interrupted_epoch"], 80)
        self.assertEqual(research["evaluation"]["completed_epoch"], 240)
        self.assertEqual(research["evaluation"]["promotion"], "synthetic_only_no_promotion")
        self.assertEqual(research["evaluation"], control["evaluation"])
        self.assertIsNone(control["research"])
        for identifier in research["research"].values():
            self.assertNotIn(identifier, json.dumps(control))

    def test_missing_projection_grant_and_forged_learning_link_fail_closed(self):
        with TemporaryDirectory() as temporary:
            settings = Settings(Path(temporary) / "source")
            built = demo.build(settings)
            service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
            view = service.read(built.control.reader.token, built.control.scope, projection)
            self.assertIsNone(view.evaluation)
            source = (built.research.operator, built.research.scope)
            destination = (built.control.operator, built.control.scope)
            with self.assertRaisesRegex(Fault, "fixture_projection_forbidden"):
                project_to_control(
                    service,
                    source=source,
                    destination=destination,
                    capture=view.capture,
                    allow_synthetic_projection=False,
                )
            with self.assertRaisesRegex(Fault, "fixture_projection_forbidden"):
                project_to_control(
                    service,
                    source=(built.research.reader.token, built.research.scope),
                    destination=destination,
                    capture=view.capture,
                    allow_synthetic_projection=True,
                )
            with self.assertRaisesRegex(ResearchError, "research_purpose_required"):
                learning.verify(service, *destination, built.link)
            archive = ScopedArchive(service, *source)
            valid = load(archive, built.link, "stage09_training", learning.TrainingLink)
            altered = save(
                archive,
                "stage09_training",
                replace(valid, origin=replace(valid.origin, revision=1)),
            )
            self.assertIsInstance(altered, ArtifactRef)
            with self.assertRaisesRegex(ResearchError, "integration_result_lineage_mismatch"):
                learning.verify(service, *source, altered)


class ProjectionIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = cls.enterClassContext(TemporaryDirectory())
        cls.settings = Settings(Path(folder) / "source")
        cls.built = demo.build(cls.settings, project_evaluation=True)
        cls.service = Service(
            cls.settings, ArtifactStore(cls.settings.root, cls.settings.max_artifact_bytes)
        )
        cls.research = cls.built.research
        cls.control = cls.built.control

    def read(self, grant, action, *, service=None):
        return (service or self.service).read(grant.reader.token, grant.scope, action, private=True)

    def stored(self, grant):
        return self.read(
            grant, lambda records: read_projection_record(records, self.research.reader)
        )[0]

    def replace_registered_fixture(self, grant, record, *, service=None, cleanup=True):
        # Rebuild an internally hash-valid but semantically inconsistent disposable fixture.
        service = service or self.service
        body = upload_command(canonical(record.model_dump(mode="json")).encode("ascii"))
        artifact = service.write(
            grant.operator,
            grant.scope,
            "test-fixture-packet",
            uuid4().hex,
            body,
            lambda records: records.upload(body),
            private=True,
        )
        identity = self.read(grant, lambda records: records.identity, service=service)
        key = (grant.scope, identity, OPERATION, "registered")
        with transaction(service.settings.database, write=True) as connection:
            previous = connection.execute(
                """SELECT response_json FROM idempotency
                   WHERE scope_id=? AND identity_id=? AND operation=? AND key=?""",
                key,
            ).fetchone()[0]
            self.write_binding(connection, key, canonical(artifact))

        def restore():
            with transaction(service.settings.database, write=True) as connection:
                self.write_binding(connection, key, previous)

        if cleanup:
            self.addCleanup(restore)

    @staticmethod
    def write_binding(connection, key, value):
        connection.execute(
            """UPDATE idempotency SET response_json=?
               WHERE scope_id=? AND identity_id=? AND operation=? AND key=?""",
            (value, *key),
        )

    def test_unrelated_artifact_link_and_unregistered_duplicate_are_rejected_at_publication(self):
        view = self.built.research_view
        archive = ScopedArchive(self.service, self.research.operator, self.research.scope)
        good = load(archive, self.built.link, "stage09_training", learning.TrainingLink)
        duplicate = save(archive, "stage09_training", good)  # same bytes, distinct registration
        self.assertEqual(duplicate.sha256, self.built.link.sha256)
        self.assertNotEqual(duplicate.identifier, self.built.link.identifier)
        for incorrect in (duplicate, good.dataset, good.candidate):
            with self.subTest(pin=incorrect.identifier):
                with self.assertRaisesRegex(Fault, "fixture_evaluation_evidence_invalid"):
                    publish_research(
                        self.service,
                        self.research.operator,
                        self.research.scope,
                        view.capture,
                        incorrect,
                    )
        forged = save(archive, "stage09_training", replace(good, candidate=good.dataset))
        with self.assertRaisesRegex(ResearchError, "unregistered_training_link"):
            learning.verify(self.service, self.research.operator, self.research.scope, forged)

    def test_wrong_scores_and_counts_cannot_be_read_or_exported(self):
        stored = self.stored(self.research)
        view = stored.view
        false_evaluation = view.evaluation.model_copy(
            update={"train_samples": 9, "validation_mae_m": 1.0}
        )
        forged = stored.model_copy(
            update={"view": view.model_copy(update={"evaluation": false_evaluation})}
        )
        self.replace_registered_fixture(self.research, forged)
        with self.assertRaisesRegex(Fault, "fixture_projection_mismatch"):
            self.read(self.research, projection)
        with self.assertRaisesRegex(Fault, "fixture_projection_mismatch"):
            project_to_control(
                self.service,
                source=(self.research.operator, self.research.scope),
                destination=(self.control.operator, self.control.scope),
                capture=self.built.control_view.capture,
                allow_synthetic_projection=True,
            )
        with self.assertRaises(Fault):
            self.read(self.control, lambda records: projection(records, self.research.reader))

    def test_fixed_workspace_route_returns_verified_views_and_denies_missing_source(self):
        origin = "http://127.0.0.1:8290"
        settings = replace(
            self.settings,
            workspace_origin=origin,
            workspace_research=self.research.reader,
            workspace_control=self.control.reader,
        )
        with TestClient(
            create_app(settings), base_url=origin, client=("127.0.0.1", 65000)
        ) as client:
            workspace = client.app.state.local_workspace
            for platform, expected in (
                (Platform.RESEARCH, self.built.research_view),
                (Platform.CONTROL, self.built.control_view),
            ):
                headers = {"X-Workspace-Context": workspace.get(platform).context}
                response = client.get(f"/api/v1/workspace/{platform}/integration", headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), expected.model_dump(mode="json"))
            workspace.invalidate(Platform.RESEARCH)
            denied = client.get("/api/v1/workspace/control/integration", headers=headers)
            self.assertEqual(denied.status_code, 403)
            self.assertNotIn("evaluation", denied.json())

    def test_control_aggregate_is_recomputed_and_a_forged_restored_summary_fails(self):
        with TemporaryDirectory() as temporary:
            settings = Settings(Path(temporary) / "source")
            copytree(self.settings.root, settings.root)
            service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
            stored = self.stored(self.control)
            view = stored.view
            forged = stored.model_copy(
                update={
                    "view": view.model_copy(
                        update={
                            "evaluation": view.evaluation.model_copy(
                                update={"baseline_mae_m": 0.0}
                            ),
                        }
                    )
                }
            )
            with self.assertRaisesRegex(Fault, "fixture_projection_forbidden"):
                self.read(self.control, projection, service=service)
            original = self.stored(self.research)
            bad_ids = original.view.research.model_copy(
                update={"candidate_id": original.view.capture.model_id}
            )
            counterfeit = original.model_copy(
                update={"view": original.view.model_copy(update={"research": bad_ids})}
            )
            # Apparent source bytes and an authorized grant cannot certify forged material.
            self.assertEqual(
                stored.projected_source.projection.sha256, self.built.research_projection.sha256
            )
            self.replace_registered_fixture(self.control, forged, service=service, cleanup=False)
            manifest, digest = create_backup(settings, Path(temporary) / "backup")
            restored = Settings(Path(temporary) / "restored")
            self.assertEqual(
                restore_backup(Path(temporary) / "backup", restored.root, digest), manifest
            )
            restored_service = Service(
                restored, ArtifactStore(restored.root, restored.max_artifact_bytes)
            )
            with self.assertRaisesRegex(Fault, "fixture_projection_mismatch"):
                self.read(
                    self.control,
                    lambda records: projection(records, self.research.reader),
                    service=restored_service,
                )
            with self.assertRaisesRegex(Fault, "fixture_projection_mismatch"):
                self.read(
                    self.research, lambda records: _check_research_projection(records, counterfeit)
                )

    def test_missing_or_corrupt_links_and_training_dependencies_fail_closed(self):
        archive = ScopedArchive(self.service, self.research.operator, self.research.scope)
        link = load(archive, self.built.link, "stage09_training", learning.TrainingLink)
        candidate = load(archive, link.candidate, "candidate", Candidate)
        attempt = load(archive, candidate.attempt, "attempt", Attempt)
        checkpoint = load(
            archive, attempt.resumed_from, "checkpoint", Checkpoint, version=CHECKPOINT_VERSION
        )
        interrupted = archive.resolve(f"attempt-{checkpoint.attempt_id}")
        for pin in (
            self.built.link,
            link.dataset,
            candidate.experiment,
            link.candidate,
            candidate.attempt,
            interrupted,
            attempt.resumed_from,
            candidate.checkpoint,
        ):
            with self.subTest(pin=pin.identifier):
                path = self.settings.root / "blobs" / pin.identifier
                original = path.read_bytes()
                try:
                    path.write_bytes(b"corrupted synthetic dependency")
                    with self.assertRaises(Fault):
                        self.read(self.research, projection)
                    with self.assertRaises(Fault):
                        self.read(
                            self.control, lambda records: projection(records, self.research.reader)
                        )
                finally:
                    path.write_bytes(original)
        path = self.settings.root / "blobs" / interrupted.identifier
        held = path.with_name("held-test-interruption")
        path.rename(held)
        try:
            with self.assertRaises(Fault):
                self.read(self.control, lambda records: projection(records, self.research.reader))
        finally:
            held.rename(path)
        self.assertEqual(
            self.stored(self.control).view.evaluation, self.stored(self.research).view.evaluation
        )

    def test_registered_candidate_for_another_result_cannot_be_published(self):
        with TemporaryDirectory() as folder:
            settings = Settings(Path(folder) / "source")
            copytree(self.settings.root, settings.root)
            view = self.built.research_view.capture
            with TestClient(create_app(settings)) as client:
                service = client.app.state.service
                http = demo.FixtureAPI(client, self.research)
                config_row = http.request("GET", f"/configurations/{view.config_id}")
                config = decode_packet("config.pin", config_row["record"])
                body = self.read(
                    self.research,
                    lambda records: records.download(config.manifest.identifier)[0],
                    service=service,
                )
                evidence = self.capture_evidence(self.research)[0]
                session = http.request(
                    "POST", "/sessions", {"label": "Independent authored fixture"}
                )
                setup = demo.CaptureSetup(
                    session["id"],
                    view.config_id,
                    json.loads(body)["models"],
                    evidence.lineage.environment,
                    evidence.lineage.code_revision,
                )
                with patch("backend.stage09_demo.configure", return_value=setup):
                    authored = demo.capture(service, http, view.adapter, interrupt=True)
                trained = learning.train(
                    service, self.research.operator, self.research.scope, authored.result_id
                )
                other = ArtifactRef(**trained["link"])
                with self.assertRaisesRegex(Fault, "fixture_evaluation_result_mismatch"):
                    publish_research(
                        service, self.research.operator, self.research.scope, view, other
                    )

    def capture_evidence(self, grant):
        def read(records):
            rows = records.connection.execute(
                """SELECT e.record_json FROM evidence e JOIN images i
                   ON i.scope_id=e.scope_id AND i.session_id=e.session_id AND i.id=e.image_id
                   WHERE e.scope_id=? ORDER BY i.sequence""",
                (records.scope,),
            ).fetchall()
            return [decode_packet("capture.image_evidence", json.loads(row[0])) for row in rows]

        return self.read(grant, read)

    def test_per_image_executed_engines_and_pins_match_canonical_registrations(self):
        for grant, view in (
            (self.research, self.built.research_view),
            (self.control, self.built.control_view),
        ):
            for record, expected in zip(
                self.capture_evidence(grant),
                (("E01", "E02", "E03", "E04", "E05", "E06"),) * 2 + (("E01", "E06"),),
                strict=True,
            ):
                trace = record.lineage.execution
                self.assertEqual(tuple(row.engine.value for row in trace.engines), expected)
                self.assertEqual(trace.configuration_id, view.capture.config_id)
                plan = self.read(
                    grant,
                    lambda records: json.loads(
                        records.download(record.lineage.configuration.manifest.identifier)[0]
                    ),
                )
                for execution, usage in zip(trace.engines, record.lineage.models, strict=True):
                    self.assertEqual(plan["models"][execution.engine], execution.registration_id)
                    row = self.read(
                        grant,
                        lambda records: records.read(
                            "model_registrations", execution.registration_id
                        ),
                    )
                    entry = decode_packet("model.registration", row["record"])
                    self.assertEqual(
                        (entry.key, entry.implementation), (usage.model, usage.implementation)
                    )
                    self.assertEqual(entry.adapter_id, execution.adapter_id)
                    self.assertEqual(execution.contract_version, V1)


if __name__ == "__main__":
    unittest.main()
