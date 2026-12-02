"""End-to-end synthetic foundation tests across canonical ports."""

import json
import secrets
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from ai.contracts.core import ArtifactRef
from ai.engine import AdapterFault
from ai.registry import EngineId
from backend import stage09_demo as demo
from backend import stage09_learning as learning
from backend.access import Principal, provision
from backend.app import create_app
from backend.backup import BackupError, create_backup
from backend.database import transaction
from backend.errors import Fault
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ScopedArchive
from backend.stage09_records import project_to_control, projection
from backend.stage09_worker import LocalWorker
from backend.storage import ArtifactStore
from training.records import ResearchError, load, save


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
        third = self.execute(attempt=3)
        self.assertEqual(third["status"], "applied")
        self.assertEqual(self.execute(attempt=3), third)
        state = self.http.request("GET", f"/sessions/{self.setup.session}/revisions/1")["state"]
        self.assertEqual(state["payload"]["phase"], "collecting")
        self.assertIsNone(state["payload"]["geometry"]["value"])
        self.assertEqual(
            self.http.request("GET", f"/jobs/{self.job}/attempts/3")["status"], "succeeded"
        )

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
    def test_disposable_restore_replays_both_views_and_training_lineage(self):
        with TemporaryDirectory() as directory:
            result = demo.drill(Path(directory) / "drill")
        self.assertGreater(result["restored_artifacts"], 60)
        self.assertTrue(result["restored_semantics"]["checkpoint_replayed"])
        self.assertTrue(result["restored_projection_lineage"])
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


if __name__ == "__main__":
    unittest.main()
