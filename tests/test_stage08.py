"""Stage 08 defensive, operational, resource and synthetic recovery checks."""

import asyncio
import json
import sqlite3
import unittest
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import test_stage05_api
import test_stage06
import test_stage07

import backend.backup as backup_module
from backend.access import Principal, provision
from backend.app import RequestBoundary, prepare
from backend.backup import MANIFEST, BackupError, create_backup, restore_backup
from backend.database import transaction
from backend.errors import Fault
from backend.operations import (
    EVENT_CAPACITY,
    CostRequest,
    RequestEvents,
    estimate_cost,
    require_local_cpu,
    resource_snapshot,
)
from backend.services import Service
from backend.settings import Settings
from backend.storage import ArtifactStore
from frontend.catalog import Platform
from training.records import ResearchError, save
from training.runner import Config


class IntakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_slow_body_times_out_then_next_valid_body_reaches_application(self):
        observed = []
        route = {
            "type": "http",
            "method": "POST",
            "path": "/opaque-private-fixture",
            "headers": [
                (b"content-type", b"application/json"),
                (b"authorization", b"fixture-secret"),
            ],
        }

        async def application(scope, receive, send):
            observed.append((await receive())["body"])
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        boundary = RequestBoundary(application, 1024, 0.01, RequestEvents())
        messages = []

        async def send(message):
            messages.append(message)

        async def stalled():
            await asyncio.sleep(1)

        with self.assertLogs("menuar.operations", level="INFO") as logs:
            await boundary(route, stalled, send)
        self.assertEqual(messages[0]["status"], 408)
        payload = json.loads(messages[-1]["body"])
        self.assertEqual(payload["error"]["code"], "request_timeout")
        event = json.loads(logs.records[0].getMessage())
        self.assertEqual(
            (event["request_id"], event["category"]), (payload["error"]["request_id"], "timeout")
        )
        self.assertNotIn("fixture-secret", logs.output[0])
        self.assertNotIn("opaque-private-fixture", logs.output[0])
        self.assertEqual(observed, [])

        async def received():
            return {"type": "http.request", "body": b"{}", "more_body": False}

        messages.clear()
        await boundary(route, received, send)
        self.assertEqual((messages[0]["status"], observed), (204, [b"{}"]))


class SyntheticBackupTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.settings = Settings(self.root / "source", max_committed_bytes=16)
        self.service = Service(self.settings, prepare(self.settings))
        self.scope = uuid4().hex
        self.token = uuid4().hex + uuid4().hex
        with transaction(self.settings.database, write=True) as connection:
            provision(
                connection,
                Principal(uuid4().hex, self.scope, "research", "development", "operator"),
                self.token,
            )

    def upload(self, data=b'{"test":true}', key="upload"):
        body = {
            "kind": "manifest",
            "media_type": "application/json",
            "sha256": sha256(data).hexdigest(),
            "content_b64": b64encode(data).decode("ascii"),
        }
        return self.service.write(
            self.token,
            self.scope,
            "synthetic-upload",
            key,
            body,
            lambda records: records.upload(body),
        )

    def backup(self):
        archive = self.root / "backup"
        manifest, digest = create_backup(self.settings, archive)
        return archive, manifest, digest

    def test_storage_budget_is_atomic_and_idempotent(self):
        saved = self.upload()
        self.assertEqual(self.upload()["id"], saved["id"])
        with self.assertRaises(Fault) as refused:
            self.upload(b"overflow", key="new")
        self.assertEqual(
            (refused.exception.status, refused.exception.code), (507, "storage_budget_exceeded")
        )
        self.assertEqual(
            list((self.settings.root / "blobs").iterdir()),
            [self.settings.root / "blobs" / saved["id"]],
        )
        self.assertEqual(self.upload(b"ok", key="new")["size_bytes"], 2)

    def test_concurrent_uploads_compete_for_one_remaining_budget_slot(self):
        barrier = Barrier(2)

        @contextmanager
        def compete(path, *, write=False):
            if write:
                barrier.wait(timeout=5)
            with transaction(path, write=write) as connection:
                yield connection

        def request(key, data):
            try:
                return key, self.upload(data, key=key)
            except Fault as error:
                return key, (error.status, error.code)

        contenders = {"first": b"0123456789", "second": b"abcdefghij"}
        with (
            patch("backend.services.transaction", side_effect=compete),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            pending = [pool.submit(request, key, data) for key, data in contenders.items()]
            outcomes = dict(result.result(timeout=15) for result in pending)
        accepted = [(key, value) for key, value in outcomes.items() if isinstance(value, dict)]
        self.assertEqual(len(accepted), 1)
        winner, row = accepted[0]
        loser = next(key for key in contenders if key != winner)
        self.assertEqual(outcomes[loser], (507, "storage_budget_exceeded"))
        self.assertEqual(self.upload(contenders[winner], key=winner)["id"], row["id"])
        with transaction(self.settings.database) as connection:
            self.assertEqual(
                tuple(
                    connection.execute("SELECT count(*), sum(size_bytes) FROM artifacts").fetchone()
                ),
                (1, 10),
            )
        self.assertEqual(
            [file.name for file in (self.settings.root / "blobs").iterdir()], [row["id"]]
        )
        self.assertEqual(self.upload(b"retry", key=loser)["size_bytes"], 5)

    def test_restore_matches_manifest_and_canonical_access_and_refuses_existing_destination(self):
        saved = self.upload()
        archive, manifest, digest = self.backup()
        before = self.settings.database.read_bytes()
        target = self.root / "restored"
        self.assertEqual(restore_backup(archive, target, digest), manifest)
        config = Settings(target)
        restored = Service(config, ArtifactStore(target, config.max_artifact_bytes))
        restored.require_ready()
        contents, media = restored.read(
            self.token, self.scope, lambda records: records.download(saved["id"])
        )
        self.assertEqual(
            (sha256(contents).hexdigest(), media), (saved["sha256"], "application/json")
        )
        with self.assertRaisesRegex(BackupError, "backup_destination_exists"):
            restore_backup(archive, target, digest)
        self.assertEqual(self.settings.database.read_bytes(), before)

    def test_corrupt_and_missing_artifacts_fail_without_creating_restore_destination(self):
        saved = self.upload()
        archive, manifest, digest = self.backup()
        target = self.root / "restored"
        blob = archive / "blobs" / saved["id"]
        original = blob.read_bytes()
        blob.write_bytes(b"x" * len(original))
        with self.assertRaisesRegex(BackupError, "backup_digest_mismatch"):
            restore_backup(archive, target, digest)
        self.assertFalse(target.exists())
        blob.rename(archive / "isolated-blob")
        with self.assertRaisesRegex(BackupError, "backup_file_unavailable"):
            restore_backup(archive, target, digest)
        self.assertFalse(target.exists())
        blob.write_bytes(original)
        self.assertEqual(restore_backup(archive, target, digest), manifest)

    def test_database_manifest_and_unpinned_sidecars_are_rejected(self):
        self.upload()
        archive, _, digest = self.backup()
        target = self.root / "restored"
        db = archive / "menuar.sqlite3"
        original = db.read_bytes()
        with self.assertRaisesRegex(BackupError, "manifest_digest_mismatch"):
            restore_backup(archive, target, "0" * 64)
        db.write_bytes(b"X" + original[1:])
        with self.assertRaisesRegex(BackupError, "backup_digest_mismatch"):
            restore_backup(archive, target, digest)
        db.write_bytes(original)
        (archive / "menuar.sqlite3-wal").write_bytes(b"untracked")
        with self.assertRaisesRegex(BackupError, "unexpected_database_sidecar"):
            restore_backup(archive, target, digest)
        self.assertFalse(target.exists())

    def test_manifest_rejects_unsafe_artifact_paths_even_with_matching_outer_digest(self):
        self.upload()
        archive, _, _ = self.backup()
        file = archive / MANIFEST
        packet = json.loads(file.read_bytes())
        packet["blobs"][0]["id"] = "../outside"
        altered = json.dumps(packet, separators=(",", ":")).encode("utf-8")
        file.write_bytes(altered)
        with self.assertRaisesRegex(BackupError, "invalid_backup_manifest"):
            restore_backup(archive, self.root / "restore", sha256(altered).hexdigest())

    def test_incomplete_snapshot_timeout_and_budget_do_not_publish_manifest(self):
        self.upload()
        with (
            patch("backend.backup.monotonic", side_effect=[0, 100]),
            self.assertRaisesRegex(BackupError, "backup_timeout"),
        ):
            self.backup()
        self.assertFalse((self.root / "backup" / MANIFEST).exists())
        with (
            patch("backend.backup.MAX_BYTES", 1),
            self.assertRaisesRegex(BackupError, "backup_storage_budget_exceeded"),
        ):
            create_backup(self.settings, self.root / "budget")
        self.assertFalse((self.root / "budget" / MANIFEST).exists())

    def test_late_copy_validation_and_manifest_timeout_leave_no_completion_marker(self):
        first = self.upload(b"first", key="first")["id"]
        second = self.upload(b"second", key="second")["id"]
        last = max(first, second)
        write = backup_module._write
        inventory = backup_module._database_inventory

        for phase in ("last_blob", "database_validation", "staged_manifest"):
            with self.subTest(phase=phase):
                now = 0
                target = self.root / phase

                def slow_write(path, data):
                    nonlocal now
                    write(path, data)
                    if (phase == "last_blob" and path.name == last) or (
                        phase == "staged_manifest" and path.name == f".{MANIFEST}.pending"
                    ):
                        now = backup_module.SNAPSHOT_SECONDS

                def slow_validation(path):
                    nonlocal now
                    result = inventory(path)
                    if phase == "database_validation":
                        now = backup_module.SNAPSHOT_SECONDS
                    return result

                with (
                    patch("backend.backup.monotonic", side_effect=lambda: now),
                    patch("backend.backup._write", side_effect=slow_write),
                    patch("backend.backup._database_inventory", side_effect=slow_validation),
                    self.assertRaisesRegex(BackupError, "backup_timeout"),
                ):
                    create_backup(self.settings, target)
                self.assertTrue((target / "blobs" / last).exists())
                self.assertFalse((target / MANIFEST).exists())
                with self.assertRaisesRegex(BackupError, "backup_file_unavailable"):
                    restore_backup(target, self.root / "rejected", "0" * 64)

    def test_snapshot_holds_canonical_writer_lock_during_blob_copy(self):
        self.upload()
        read = self.service.store.read
        checks = []

        def confirm_lock(store, *args):
            with closing(sqlite3.connect(self.settings.database, timeout=0)) as competitor:
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    competitor.execute("BEGIN IMMEDIATE")
            checks.append(True)
            return read(*args)

        with patch.object(ArtifactStore, "read", autospec=True, side_effect=confirm_lock):
            self.backup()
        self.assertEqual(checks, [True])

    def test_committed_corrupt_source_and_locked_purpose_fail_closed(self):
        blob = self.upload()
        (self.settings.root / "blobs" / blob["id"]).write_bytes(b"altered")
        with self.assertRaisesRegex(BackupError, "committed_artifact_unavailable"):
            self.backup()
        with transaction(self.settings.database, write=True) as connection:
            provision(
                connection,
                Principal(uuid4().hex, uuid4().hex, "control", "locked_test", "custodian"),
                uuid4().hex,
            )
        with self.assertRaisesRegex(BackupError, "backup_scope_forbidden"):
            create_backup(self.settings, self.root / "locked")


class OperationsTests(unittest.TestCase):
    def test_estimates_keep_unknown_values_and_block_all_paid_or_accelerated_requests(self):
        unknown = estimate_cost(CostRequest(compute="local_gpu"))
        self.assertIsNone(unknown.estimated_minor)
        self.assertEqual(unknown.spending, "blocked")
        paid = CostRequest(
            compute="cloud", planned_seconds=1200, hourly_rate_minor=100, currency="USD"
        )
        self.assertEqual(estimate_cost(paid).estimated_minor, 34)
        for request in (
            paid,
            CostRequest(compute="paid_api"),
            CostRequest(compute="local_cpu", hourly_rate_minor=1, currency="USD"),
        ):
            with self.assertRaisesRegex(Fault, "spending_not_authorized"):
                require_local_cpu(request)
        require_local_cpu(CostRequest(compute="local_cpu"))
        with self.assertRaises(ValueError):
            estimate_cost(CostRequest(compute="cloud", planned_seconds=1, hourly_rate_minor=1))

    def test_bounded_request_evidence_separates_scope_and_identity(self):
        events = RequestEvents()
        owner = ("one", "first")
        first = uuid4().hex
        events.record(owner, first, 204, 0.3)
        for _ in range(EVENT_CAPACITY):
            events.record(("one", "second"), uuid4().hex, 503, 1.5)
        self.assertEqual(events.recent(owner), [])
        self.assertEqual(len(events.recent(("one", "second"))), 12)
        self.assertTrue(
            all(item.category == "unavailable" for item in events.recent(("one", "second")))
        )

    def test_unknown_native_measurements_are_null(self):
        with (
            patch("backend.operations.disk_usage", side_effect=OSError),
            patch("backend.operations.peak_rss_bytes", side_effect=OSError),
            patch("backend.operations._physical_memory", return_value=None),
        ):
            observed = resource_snapshot(Path("."))
        self.assertIsNone(observed.free_storage_bytes)
        self.assertIsNone(observed.process_peak_rss_bytes)
        self.assertIsNone(observed.host_ram_bytes)
        self.assertGreaterEqual(observed.process_cpu_seconds, 0)

    def test_only_current_control_scope_and_identity_see_operational_evidence(self):
        fixture = test_stage07.WorkspaceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        writer, token = fixture.writers[Platform.CONTROL]
        owner_session = fixture.session((writer, token), "private-control-label")
        outsider = fixture.grant("control", "administration", "operator", scope=writer.scope)
        alien_token = outsider[1]
        foreign = fixture.client.post(
            f"/api/v1/scopes/{writer.scope}/sessions",
            headers={"Authorization": f"Bearer {alien_token}", "Idempotency-Key": uuid4().hex},
            json={"label": "foreign-label"},
        )
        canonical = test_stage05_api.APITests()
        canonical.actor, canonical.scope, canonical.client = (
            (writer, token),
            writer.scope,
            fixture.client,
        )
        _, _, job = canonical.pinned_job(owner_session)
        attempt = canonical.success(
            canonical.request(
                "POST", f"/jobs/{job}/attempts", body={"attempt": 1, "status": "failed"}
            )
        )
        self.assertEqual(attempt["status"], "failed")
        endpoint = "/api/v1/workspace/control/operations"
        fixture.bind(Platform.RESEARCH)
        self.assertEqual(fixture.client.get(endpoint).status_code, 409)
        fixture.bind(Platform.CONTROL)
        with patch.object(fixture.app.state.service.store, "ready", side_effect=OSError):
            failed = fixture.client.get("/api/v1/workspace/control/readiness")
            self.assertEqual(failed.status_code, 503)
            self.assertEqual(fixture.client.get(endpoint).json()["readiness"], "unavailable")
        result = fixture.client.get(endpoint)
        self.assertEqual(result.status_code, 200)
        snapshot = result.json()
        self.assertEqual(snapshot["readiness"], "ready")
        self.assertEqual(
            snapshot["jobs"],
            {"jobs": 1, "jobs_without_attempts": 0, "attempts_failed": 1, "attempts_succeeded": 0},
        )
        ids = {event["request_id"] for event in snapshot["recent_requests"]}
        self.assertIn(failed.headers["x-request-id"], ids)
        self.assertNotIn(foreign.headers["x-request-id"], ids)
        for value in ("private-control-label", "foreign-label", token, alien_token, writer.scope):
            self.assertNotIn(value, result.text)

    def test_stage06_cooperative_timeout_stays_failed_and_review_ineligible(self):
        fixture = test_stage06.ResearchTests()
        fixture.setUp()
        runner, pin, _ = fixture.experiment(
            config=replace(Config(3, 10, 0.15, 12, 10, 2**30, 5), max_seconds=0.1)
        )
        with patch("training.runner.time.monotonic", side_effect=[0.0, 1.0, 1.1]):
            attempt_pin, attempt = runner.run(pin)
        self.assertEqual(
            (attempt.status, attempt.reason, attempt.epochs_completed),
            ("failed", "resource_budget_exceeded", 0),
        )
        _, candidate = runner.candidate(pin, attempt_pin)
        self.assertEqual(candidate.evidence_status, "incomplete")

    def test_candidate_replay_is_read_only_and_rejects_a_different_digest_valid_report(self):
        fixture = test_stage06.ResearchTests()
        fixture.setUp()
        runner, pin, _ = fixture.experiment()
        attempt, _ = runner.run(pin)
        reference, expected = runner.candidate(pin, attempt)
        forged = save(fixture.archive, "candidate", replace(expected, evidence_status="incomplete"))
        with patch.object(fixture.archive, "put", side_effect=AssertionError("unexpected write")):
            self.assertEqual(runner.verify_candidate(reference), expected)
            with self.assertRaisesRegex(ResearchError, "candidate_report_mismatch"):
                runner.verify_candidate(forged)
