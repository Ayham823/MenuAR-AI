"""P02 tests use authored images, meshes, pose observations and an explicit worker double."""

import json
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from ai import stage09_fixture as fixture
from ai.contracts.capture import CaptureEvent
from ai.contracts.core import V1, ArtifactRef
from ai.contracts.spatial import (
    CameraPose,
    Frame,
    FrameKind,
    LengthUnit,
    PinholeIntrinsics,
    SpatialInput,
)
from ai.engine import CAPTURE, EngineContext, EngineExecutionError, EngineRun
from ai.registry import ComputeDevice, ConfigPin, ModelKey, ModelRegistry
from ai.sparse_geometry import PixelMatch, triangulate
from backend import stage09_demo as demo
from backend.app import create_app
from backend.artifact_formats import comparator_mesh
from backend.backup import BackupError, create_backup
from backend.errors import Fault
from backend.settings import Settings
from backend.stage09_worker import pin, upload_command
from backend.triposr_comparator import execute_release, owned_asset, owned_receipt, recover_attempt
from backend.triposr_runtime import OfflineRuntime, Release, read_release, read_runtime_approval
from backend.wire import record_packet


def mesh(index=2, height=1.0, extras=0):
    binary = pack("<9f3H2x", 0, 0, 0, 1, 0, 0, 0, height, 0, 0, 1, index)
    doc = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": 42}],
        "bufferViews": [
            {"buffer": 0, "byteLength": 36},
            {"buffer": 0, "byteOffset": 36, "byteLength": 6},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"},
            {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"},
        ],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
    }
    if extras:
        doc["extras"] = {"authored_size_fixture": "x" * extras}
    chunk = json.dumps(doc).encode()
    chunk += b" " * (-len(chunk) % 4)
    chunks = (
        pack("<I4s", len(chunk), b"JSON") + chunk + pack("<I4s", len(binary), b"BIN\x00") + binary
    )
    return pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


class ComparatorTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.root = Path(directory)
        self.settings = Settings(self.root / "state", workspace_origin="http://127.0.0.1")
        client = self.enterContext(
            TestClient(
                create_app(self.settings), base_url="http://127.0.0.1", client=("127.0.0.1", 51000)
            )
        )
        self.client = client
        self.service = client.app.state.service
        self.research = demo.fixture_grant(self.service, "research", "development")
        control = demo.fixture_grant(self.service, "control", "administration")
        self.settings = replace(
            self.settings, workspace_research=self.research.reader, workspace_control=control.reader
        )
        self.api = demo.FixtureAPI(client, self.research)
        session = self.api.request("POST", "/sessions", {"label": "Authored P02 fixture"})["id"]
        self.rgb = fixture.fixture_png(1)
        ref = pin(
            self.api.request(
                "POST", "/artifacts", upload_command(self.rgb, kind="image", mime="image/png")
            )
        )
        self.event = CaptureEvent(session, uuid4().hex, 1, datetime.now(UTC), ref, fixture.GRID)
        self.api.request(
            "POST", f"/sessions/{session}/images", record_packet("e01.input", self.event)
        )
        owner = self.service.read(self.research.operator, self.research.scope, lambda r: r.identity)
        now = datetime.now(UTC)
        self.release = Release(
            schema_id="menuar.p02.triposr-release.v1",
            scope=self.research.scope,
            operator=owner,
            session=session,
            image=self.event.image_id,
            input_sha256=ref.sha256,
            source_rights_sha256="a" * 64,
            model_rights_sha256="b" * 64,
            runtime_sha256="c" * 64,
            host_sha256="d" * 64,
            runner_sha256="e" * 64,
            reviewer="Test fixture",
            custodian="Temporary test store",
            issued_at=now - timedelta(hours=1),
            expires_at=now + timedelta(hours=1),
            retain_until=now + timedelta(days=1),
            purpose="private_research_development_comparator",
        )
        self.glb = mesh()
        self.metrics = {
            "input_sha256": ref.sha256,
            "mesh_sha256": sha256(self.glb).hexdigest(),
            "vertices": 3,
            "triangles": 1,
            "elapsed_s": 0.1,
            "cpu_s": 0.05,
            "peak_rss_bytes": 4096,
        }

    def invoke(self, release=None):
        return execute_release(
            self.service,
            self.research.operator,
            release or self.release,
            "f" * 64,
            self.root / "unused",
        )

    def test_consume_once_and_read_exact_artifacts_only_through_bound_research_view(self):
        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            runtime.return_value.run.return_value = self.glb, self.metrics
            receipt = self.invoke()
            self.assertEqual(runtime.return_value.verify.call_count, 2)
            self.assertEqual(receipt["status"], "succeeded")
            with self.assertRaisesRegex(Fault, "comparator_release_consumed"):
                self.invoke()
            self.assertEqual(runtime.return_value.run.call_count, 1)
        job = receipt["job_id"]
        with self.assertRaisesRegex(RuntimeError, "comparator_custody_required"):
            self.api.request("GET", "/artifacts/" + receipt["mesh"]["identifier"] + "/content")
        with TestClient(
            create_app(self.settings), base_url="http://127.0.0.1", client=("127.0.0.1", 51001)
        ) as client:
            page = client.get(f"/ai/studio/comparators/{job}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("Physical scale and multiview support are unavailable", page.text)
            binding = client.app.state.local_workspace.get("research")
            url = f"/api/v1/workspace/research/comparators/{job}"
            self.assertEqual(client.get(url + "/mesh").status_code, 409)
            headers = {"X-Workspace-Context": binding.context}
            current = client.get(url + "/status", headers=headers)
            self.assertEqual(current.status_code, 204)
            self.assertEqual(current.headers["cache-control"], "no-store")
            self.assertEqual(client.get(url + "/input", headers=headers).content, self.rgb)
            model = client.get(url + "/mesh", headers=headers)
            self.assertEqual(model.content, self.glb)
            self.assertEqual(model.headers["content-type"], "model/gltf-binary")
            control = client.app.state.local_workspace.get("control")
            self.assertEqual(
                client.get(
                    url + "/mesh", headers={"X-Workspace-Context": control.context}
                ).status_code,
                409,
            )
            self.assertEqual(
                client.get(
                    url + "/status", headers={"X-Workspace-Context": control.context}
                ).status_code,
                409,
            )
            with patch("backend.triposr_comparator._now", return_value=self.release.retain_until):
                self.assertEqual(client.get(url + "/status", headers=headers).status_code, 404)
                self.assertEqual(client.get(url + "/input", headers=headers).status_code, 404)

    def test_output_pin_mismatch_records_failure_without_a_mesh_or_second_run(self):
        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            runtime.return_value.run.return_value = (
                self.glb,
                self.metrics | {"mesh_sha256": "0" * 64},
            )
            receipt = self.invoke()
        self.assertEqual(receipt["reason"], "comparator_output_provenance_mismatch")
        self.assertNotIn("mesh", receipt)
        with self.assertRaisesRegex(Fault, "comparator_asset_unavailable"):
            self.service.read(
                self.research.operator,
                self.research.scope,
                lambda r: owned_asset(r, receipt["job_id"], "mesh"),
                private=True,
            )

    def test_expanded_glb_is_release_bound_and_generic_storage_stays_bounded(self):
        release = self.release.model_copy(update={"max_output_bytes": 16 * 1024**2})
        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            with self.assertRaisesRegex(Fault, "comparator_storage_profile_mismatch"):
                self.invoke(release)
            runtime.assert_not_called()
            self.settings = replace(
                self.settings,
                comparator_output_scope=self.research.scope,
                comparator_output_bytes=16 * 1024**2,
            )
            self.service.settings = self.settings
            self.assertEqual(self.settings.comparator_limit("other-scope"), 1024**2)
            self.assertEqual(self.service.store.limit, 1024**2)
            body = mesh(extras=1024**2)
            runtime.return_value.run.return_value = (
                body,
                self.metrics | {"mesh_sha256": sha256(body).hexdigest()},
            )
            receipt = self.invoke(release)
        with TestClient(
            create_app(self.settings), base_url="http://127.0.0.1", client=("127.0.0.1", 51001)
        ) as client:
            context = client.app.state.local_workspace.get("research").context
            result = client.get(
                f"/api/v1/workspace/research/comparators/{receipt['job_id']}/mesh",
                headers={"X-Workspace-Context": context},
            )
            self.assertEqual(result.content, body)
        with self.assertRaisesRegex(Fault, "comparator_storage_profile_mismatch"):
            self.service.read(
                self.research.operator,
                self.research.scope,
                lambda records: owned_asset(records, receipt["job_id"], "mesh"),
                private=True,
            )
        with self.assertRaisesRegex(RuntimeError, "invalid_request"):
            self.api.request(
                "POST",
                "/artifacts",
                upload_command(
                    self.glb,
                    kind="reconstruction",
                    mime="application/vnd.menuar.p02-comparator-glb",
                ),
            )
        with self.assertRaisesRegex(BackupError, "backup_comparator_custody_forbidden"):
            create_backup(self.settings, self.root / "synthetic-backup")

    def test_late_success_cannot_replace_a_recovered_failure(self):
        token, scope = self.research.operator, self.research.scope

        def complete_after_recovery(*_args):
            job = self.service.read(
                token,
                scope,
                lambda records: records.connection.execute("SELECT id FROM jobs").fetchone()[0],
                private=True,
            )
            later = datetime.now(UTC) + timedelta(minutes=8)
            with patch("backend.triposr_comparator._now", return_value=later):
                self.assertEqual(
                    recover_attempt(self.service, token, scope, job)["status"], "failed"
                )
            return self.glb, self.metrics

        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            runtime.return_value.run.side_effect = complete_after_recovery
            receipt = self.invoke()
        self.assertEqual(receipt["reason"], "comparator_interrupted")
        self.assertNotIn("mesh", receipt)

    def test_interrupted_claim_is_recoverable_and_release_stays_consumed(self):
        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            runtime.return_value.run.side_effect = SystemExit(137)
            with self.assertRaises(SystemExit):
                self.invoke()
            token, scope = self.research.operator, self.research.scope
            job = self.service.read(
                token,
                scope,
                lambda records: records.connection.execute("SELECT id FROM jobs").fetchone()[0],
                private=True,
            )

            def receipt():
                return self.service.read(
                    token, scope, lambda r: owned_receipt(r, job), private=True
                )

            self.assertEqual(receipt()["status"], "running")
            with self.assertRaisesRegex(Fault, "comparator_claim_active"):
                recover_attempt(self.service, token, scope, job)
            later = datetime.fromisoformat(receipt()["recover_after"]) + timedelta(seconds=1)
            with patch("backend.triposr_comparator._now", return_value=later):
                self.assertEqual(receipt()["status"], "recovery_required")
                terminal = recover_attempt(self.service, token, scope, job)
                self.assertEqual(terminal, recover_attempt(self.service, token, scope, job))
                self.assertEqual(terminal, receipt())
            self.assertEqual(
                (terminal["status"], terminal["reason"]), ("failed", "comparator_interrupted")
            )
            self.assertNotIn("mesh", terminal)
            with self.assertRaisesRegex(Fault, "comparator_release_consumed"):
                self.invoke()
            runtime.return_value.run.assert_called_once()

    def test_keyboard_interrupt_has_a_terminal_receipt(self):
        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            runtime.return_value.run.side_effect = KeyboardInterrupt()
            receipt = self.invoke()
        self.assertEqual(receipt["reason"], "comparator_interrupted")
        self.assertNotIn("mesh", receipt)

    def test_unverified_or_expired_release_cannot_invoke(self):
        path = self.root / "release.json"
        path.write_text(self.release.model_dump_json(), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "digest_required"):
            read_release(path, "")
        with self.assertRaisesRegex(ValueError, "digest_mismatch"):
            read_release(path, "0" * 64)
        good, _ = read_release(path, sha256(path.read_bytes()).hexdigest())
        self.assertEqual(good.input_sha256, self.release.input_sha256)
        past = self.release.model_copy(
            update={"expires_at": datetime.now(UTC) - timedelta(minutes=1)}
        )
        with patch("backend.triposr_comparator.OfflineRuntime") as runtime:
            with self.assertRaisesRegex(ValueError, "release_inactive"):
                self.invoke(past)
            runtime.assert_not_called()
        with patch("backend.triposr_runtime.platform.system", return_value="Windows"):
            with self.assertRaisesRegex(ValueError, "approved_native_linux"):
                OfflineRuntime(self.root / "unknown", self.release).verify()

    def test_runtime_readback_receipt_cannot_authorize_an_inference(self):
        values = self.release.model_dump(
            mode="json",
            include={
                "runtime_sha256",
                "host_sha256",
                "runner_sha256",
                "model_rights_sha256",
                "reviewer",
                "custodian",
                "issued_at",
                "expires_at",
            },
        )
        raw = json.dumps(
            values
            | {
                "schema_id": "menuar.p02.triposr-runtime-approval.v1",
                "purpose": "offline_runtime_readback_only",
            }
        ).encode()
        path = self.root / "readback.json"
        path.write_bytes(raw)
        approved = sha256(raw).hexdigest()
        self.assertEqual(
            read_runtime_approval(path, approved).runtime_sha256, self.release.runtime_sha256
        )
        with self.assertRaises(ValueError):
            read_release(path, approved)

    def test_output_geometry_bytes_reject_bad_indices_nonfinite_and_degenerate_triangles(self):
        self.assertEqual(comparator_mesh(self.glb), (3, 1))
        for data in (mesh(9), mesh(height=float("nan")), mesh(height=0.0)):
            with self.assertRaises(ValueError):
                comparator_mesh(data)

    def test_engine_run_retains_bad_registry_binding(self):
        ref = self.event.original
        ctx = EngineContext(
            "job", ModelKey("missing", "r1"), ConfigPin("test", 1, ref), ComputeDevice.CPU
        )
        run = EngineRun(ModelRegistry(()))
        adapter = fixture.FixtureAdapter(CAPTURE.engine, "stub", ref, lambda _item: None, V1)
        with self.assertRaisesRegex(EngineExecutionError, "incompatible_engine_binding"):
            run.invoke(CAPTURE, self.event, adapter, ctx, verify_output=lambda _: None)
        self.assertIsNone(run.steps[CAPTURE.engine].entry)


class SparseGeometryTests(unittest.TestCase):
    def match(self, uid, shift, pixel):
        original = ArtifactRef("original-" + uid, sha256(uid.encode()).hexdigest())
        event = CaptureEvent("scene", uid, 1, datetime.now(UTC), original, fixture.GRID)
        frame = Frame("scene", FrameKind.SESSION, LengthUnit.SCENE)
        screen = fixture.screen(event, original, original)
        spatial = fixture.spatial(SpatialInput(screen, frame, ()), original)
        old = spatial.observation.value
        camera = Frame(uid, FrameKind.CAMERA, LengthUnit.SCENE)
        pose = CameraPose(
            camera, frame, ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), (shift, 0.0, 0.0)
        )
        k = PinholeIntrinsics(fixture.GRID, 4.0, 4.0, 3.0, 2.0, original)
        observation = replace(
            old,
            pose=fixture.fixture_value(pose, original),
            intrinsics=fixture.fixture_value(k, original),
        )
        return PixelMatch(
            replace(spatial, observation=fixture.fixture_value(observation, original)), pixel
        )

    def test_two_ray_reconstruction_and_three_view_update(self):
        a = self.match("view-a", 0.0, (3.0, 2.0))
        b = self.match("view-b", 1.0, (1.0, 2.0))
        c = self.match("view-c", -1.0, (5.0, 2.0))
        first = triangulate((a, b), max_reprojection_px=1e-6)
        second = triangulate((a, b, c), max_reprojection_px=1e-6)
        for point in (first, second):
            self.assertAlmostEqual(point.position[2], 2.0)
            self.assertTrue(all(error < 1e-6 for error in point.reprojection_px))
        self.assertEqual(second.original_views[:2], first.original_views)
        with self.assertRaisesRegex(ValueError, "distinct"):
            triangulate((a, a), max_reprojection_px=0.5)
        with self.assertRaisesRegex(ValueError, "reprojection"):
            triangulate((a, b, self.match("bad", -1.0, (5.0, 4.0))), max_reprojection_px=0.1)
