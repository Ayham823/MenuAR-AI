"""Tests for authored geometry and CPU-only oracle doubles. These tests never launch Blender."""

import json
import struct
import tempfile
import unittest
import zlib
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from ai.contracts.evidence import DatasetPartition
from backend import blender_runtime
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import create_backup, restore_backup
from backend.blender_pilot import pilot
from backend.database import transaction
from backend.dataset_pipeline import ingest, inspect_dataset
from backend.errors import Fault
from backend.services import Service
from backend.settings import Settings
from backend.storage import ArtifactStore
from training.blender_adapter import AuthoredBlender, make_batch
from training.blender_evidence import (
    LAYERS,
    PROOF_LAYERS,
    FamilyProof,
    RendererProfile,
    job_bytes,
    verify_view,
)
from training.blender_geometry import (
    IMAGE_SIZE,
    MEMORY_LIMIT,
    SCENES,
    VIEW_TIMEOUT,
    build_job,
    mesh_for,
    project,
    projection_anchors,
    ray_hit,
    scene_for,
    verify_mesh,
)
from training.dataset_fixture import INDEX, batch_bytes
from training.dataset_ingest import RuntimePins
from training.records import ResearchError, canonical

TEST_PROFILE = RendererProfile("4.5.1", "b" * 64, "c" * 64)
TEST_RUNTIME = RuntimePins("a" * 40, "b" * 64, "c" * 64)
SCOPE, TOKEN = "1" * 32, "synthetic_blender_test_" + "2" * 32


def _pnm(kind, depth, data):
    size = IMAGE_SIZE
    return f"{kind}\n{size} {size}\n{depth}\n".encode("ascii") + data


@cache
def _oracle_view(family, index):
    """An in-memory contract test double, never emitted as a rendered example."""
    scene = scene_for(family)
    camera = build_job(family, 17, asdict(TEST_PROFILE)).cameras[index]
    side = IMAGE_SIZE
    rgb, label, sem, depth = bytearray(), bytearray(), bytearray(), bytearray()
    for y in range(side):
        for x in range(side):
            instance, z = ray_hit(scene, camera, x, y)
            label.append(instance)
            sem.append(255 if instance else 0)
            depth.extend(round(z * 1000).to_bytes(2, "big"))
            rgb.extend((160, 80, 50) if instance else (45, 45, 45))
    observed = canonical(
        {
            "version": TEST_PROFILE.version,
            "engine": "CYCLES",
            "device": "CPU",
            "threads": 1,
            "origin": camera.pose.translation,
            "axes": tuple(zip(*camera.pose.rotation, strict=True)),
            "projections": tuple(project(camera, point) for point in projection_anchors(scene)),
            "meshes": tuple(asdict(mesh) for mesh in mesh_for(scene)),
        }
    )

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    raw = b"".join(b"\x00" + rgb[i : i + side * 3] for i in range(0, len(rgb), side * 3))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    data = {
        "rgb.ppm": _pnm("P6", 255, rgb),
        "semantic.pgm": _pnm("P5", 255, sem),
        "depth.pgm": _pnm("P5", 65535, depth),
        "validity.pgm": _pnm("P5", 255, sem),
        "instances.pgm": _pnm("P5", 255, label),
        "observed.json": observed,
        "preview.png": png,
    }
    return scene, camera, data


class GeometryTests(unittest.TestCase):
    def test_four_authored_families_have_closed_metric_boundary_meshes(self):
        independent_volumes = (
            0.28 * 0.18 * 0.22,
            0.38 * 0.024 * 0.26,
            0.2 * 0.135 * 0.19 + 0.165 * 0.093 * 0.21,
            0.36 * 0.109 * 0.13 + 0.133 * 0.109 * 0.19,
        )
        for scene, expected in zip(SCENES, independent_volumes, strict=True):
            with self.subTest(family=scene.family):
                meshes = mesh_for(scene)
                report = verify_mesh(scene, meshes)
                self.assertAlmostEqual(report["mesh_volume_m3"], expected)
                damaged = (replace(meshes[0], quads=meshes[0].quads[1:]), *meshes[1:])
                with self.assertRaisesRegex(ResearchError, "blender_mesh_open"):
                    verify_mesh(scene, damaged)
        self.assertEqual(len(mesh_for(scene_for("multiple"))), 2)

    def test_axes_and_projection_match_independent_known_geometry(self):
        job = build_job("convex", 17, asdict(TEST_PROFILE))
        pose = replace(
            job.cameras[0].pose,
            rotation=((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, -1.0)),
            translation=(0.0, 0.0, 1.0),
        )
        camera = replace(job.cameras[0], pose=pose)
        self.assertEqual(project(camera, (0.1, 0.05, 0.0)), (157.5, 112.5, 1.0))
        instance, z = ray_hit(scene_for("convex"), camera, 127, 127)
        self.assertEqual(instance, 1)
        self.assertAlmostEqual(z, 0.89)
        notch = replace(
            camera,
            pose=replace(
                pose,
                translation=(0.10, 1.0, 0.08),
                rotation=((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)),
            ),
        )
        self.assertEqual(ray_hit(scene_for("concave"), notch, 127, 127)[0], 0)

    def test_seed_and_holdout_schedule_reproduce(self):
        a = build_job("convex", 17, asdict(TEST_PROFILE))
        self.assertEqual(job_bytes(a), job_bytes(build_job("convex", 17, asdict(TEST_PROFILE))))
        self.assertNotEqual(job_bytes(a), job_bytes(build_job("convex", 18, asdict(TEST_PROFILE))))
        self.assertEqual([cam.held for cam in a.cameras], [False] * 6 + [True] * 2)
        self.assertEqual(len({cam.viewpoint() for cam in a.cameras}), 8)

    def test_every_planned_pose_has_visible_analytic_probe_coverage(self):
        for scene in SCENES:
            job = build_job(scene.family, 17, asdict(TEST_PROFILE))
            for camera in job.cameras:
                with self.subTest(camera=camera.camera_id):
                    self.assertGreaterEqual(
                        sum(
                            bool(ray_hit(scene, camera, x, y)[0])
                            for y in range(3, IMAGE_SIZE, 8)
                            for x in range(3, IMAGE_SIZE, 8)
                        ),
                        4,
                    )
                    self.assertTrue(
                        all(project(camera, point)[2] > 0 for point in projection_anchors(scene))
                    )

    def test_corrupted_depth_and_misaligned_instance_are_rejected(self):
        scene, camera, data = _oracle_view("convex", 0)
        proof, _ = verify_view(scene, camera, TEST_PROFILE, data)
        self.assertEqual(proof.checked_pixels, 1024)
        self.assertAlmostEqual(proof.evaluated_volume_m3, 0.011088)
        index = 123 * IMAGE_SIZE + 123
        prefix, raw = data["depth.pgm"].rsplit(b"65535\n", 1)
        altered = raw[: index * 2] + struct.pack(">H", 2000) + raw[index * 2 + 2 :]
        with self.assertRaisesRegex(ResearchError, "blender_analytic_depth_mismatch"):
            verify_view(
                scene, camera, TEST_PROFILE, {**data, "depth.pgm": prefix + b"65535\n" + altered}
            )
        with self.assertRaisesRegex(ResearchError, "blender_segmentation_registration"):
            verify_view(
                scene,
                camera,
                TEST_PROFILE,
                {**data, "instances.pgm": _pnm("P5", 255, bytes(IMAGE_SIZE**2))},
            )

    def test_valid_png_must_match_exact_ppm_rgb_bytes(self):
        scene, camera, data = _oracle_view("convex", 0)
        rgb = data["rgb.ppm"]
        modified = rgb[:-1] + bytes((rgb[-1] ^ 1,))
        with self.assertRaisesRegex(ResearchError, "blender_rgb_mismatch"):
            verify_view(scene, camera, TEST_PROFILE, {**data, "rgb.ppm": modified})

    def test_camera_projection_and_worker_profile_forgery_fail(self):
        scene, camera, data = _oracle_view("convex", 0)
        for key, change, reason in (
            ("axes", lambda a: [[-v for v in a[0]], *a[1:]], "blender_camera_transform"),
            ("device", lambda _: "GPU", "blender_observed_runtime"),
            (
                "projections",
                lambda a: [[a[0][0] + 1, *a[0][1:]], *a[1:]],
                "blender_projection_mismatch",
            ),
        ):
            with self.subTest(key=key):
                observed = json.loads(data["observed.json"])
                observed[key] = change(observed[key])
                with self.assertRaisesRegex(ResearchError, reason):
                    verify_view(
                        scene, camera, TEST_PROFILE, {**data, "observed.json": canonical(observed)}
                    )


class AdapterTests(unittest.TestCase):
    def test_disclosed_ingest_replays_and_restores_with_zero_rdls_targets(self):
        views, media, support = [], {}, {}
        for index in range(6):
            scene, camera, data = _oracle_view("convex", index)
            proof, _ = verify_view(scene, camera, TEST_PROFILE, data)
            views.append(proof)
            for names, destination, offset in (
                (LAYERS, media, 0),
                (PROOF_LAYERS, support, len(LAYERS)),
            ):
                for name, pin in zip(names, proof.files[offset : offset + len(names)], strict=True):
                    destination[pin.sha256] = data[name]
        job = build_job("convex", 17, asdict(TEST_PROFILE))
        receipt = FamilyProof(
            "convex", 17, TEST_PROFILE, sha256(job_bytes(job)).hexdigest(), "d" * 64, tuple(views)
        )
        invalid = replace(
            receipt, disclosed=(replace(views[0], camera_id=job.cameras[-1].camera_id), *views[1:])
        )
        with self.assertRaisesRegex(ResearchError, "blender_disclosed_camera_scope"):
            make_batch(invalid, SCOPE, "convex", 1, None)
        batch = make_batch(receipt, SCOPE, "convex", 1, None)
        adapter = AuthoredBlender(receipt, support)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings(root / "store")
            service = Service(settings, prepare(settings))
            with transaction(settings.database, write=True) as con:
                provision(
                    con, Principal("3" * 32, SCOPE, "research", "development", "operator"), TOKEN
                )
            input_root = root / "input"
            input_root.mkdir()
            (input_root / INDEX).write_bytes(batch_bytes(batch))
            for digest, raw in media.items():
                (input_root / f"{digest}.pnm").write_bytes(raw)
            with self.assertRaisesRegex(ResearchError, "blender_verified_run_required"):
                ingest(service, TOKEN, SCOPE, input_root, TEST_RUNTIME)
            with patch(
                "backend.dataset_pipeline.publish_support",
                side_effect=Fault(507, "synthetic_support_failure"),
            ):
                with self.assertRaisesRegex(Fault, "synthetic_support_failure"):
                    ingest(service, TOKEN, SCOPE, input_root, TEST_RUNTIME, blender=adapter)
            with transaction(settings.database, write=True) as connection:
                self.assertEqual(
                    connection.execute("SELECT count(*) FROM artifacts").fetchone()[0], 0
                )
                recovery = service.store.recover(connection)
            self.assertGreater(recovery["quarantined"], 0)
            first = ingest(service, TOKEN, SCOPE, input_root, TEST_RUNTIME, blender=adapter)
            self.assertEqual(
                first, ingest(service, TOKEN, SCOPE, input_root, TEST_RUNTIME, blender=adapter)
            )
            self.assertEqual(first["statistics"]["samples"], 6)
            self.assertEqual(
                [row["partition"] for row in first["dataset_pins"]], [DatasetPartition.DEVELOPMENT]
            )
            self.assertIsNone(first["rdls_manifest"])
            self.assertEqual(first["blender_evidence_class"], "simulated_oracle")
            self.assertEqual(first["rdls_eligible_fixture_targets"], 0)
            with self.assertRaisesRegex(Fault, "idempotency_conflict"):
                ingest(
                    service,
                    TOKEN,
                    SCOPE,
                    input_root,
                    replace(TEST_RUNTIME, code_revision="f" * 40),
                    blender=adapter,
                )
            backup = root / "backup"
            _, digest = create_backup(settings, backup)
            restored = Settings(root / "restored")
            restore_backup(backup, restored.root, digest)
            fresh = Service(restored, ArtifactStore(restored.root, restored.max_artifact_bytes))
            self.assertEqual(first, inspect_dataset(fresh, TOKEN, SCOPE, "convex", 1))
            detailed = inspect_dataset(fresh, TOKEN, SCOPE, "convex", 1, detailed=True)
            self.assertEqual(len(detailed["samples"]), 6)
            self.assertTrue(all(row["rdls_target"] is None for row in detailed["samples"]))


class WorkerLimitsTests(unittest.TestCase):
    def test_runtime_unavailable_stops_before_creating_pilot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pilot"
            with self.assertRaisesRegex(ResearchError, "blender_runtime_unavailable"):
                pilot(root, Path(tmp) / "missing/blender.exe", 17, True)
            self.assertFalse(root.exists())

    def test_missing_approval_prevents_run_root_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pilot"
            with patch("backend.blender_pilot.discover", return_value=Path(tmp) / "blender.exe"):
                with self.assertRaisesRegex(ResearchError, "blender_official_approval_required"):
                    pilot(root, None, 17, True)
            self.assertFalse(root.exists())

    def test_first_family_failure_stops_expand(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pilot"
            with (
                patch("backend.blender_pilot.discover", return_value=Path(tmp) / "blender.exe"),
                patch("backend.blender_pilot.capacity", return_value={}),
                patch(
                    "backend.blender_pilot.Approval",
                    return_value=SimpleNamespace(
                        profile=TEST_PROFILE, ledger=Path(tmp) / "ledger.sqlite3"
                    ),
                ),
                patch("backend.blender_pilot.verify_private"),
                patch("backend.blender_pilot.runtime_pins", return_value=TEST_RUNTIME),
                patch("backend.blender_pilot._verify_runtime"),
                patch(
                    "backend.blender_pilot._family",
                    side_effect=ResearchError("first_family_failed"),
                ) as run,
            ):
                with self.assertRaisesRegex(ResearchError, "first_family_failed"):
                    pilot(root, None, 17, True, receipt=Path(tmp) / "approval.json")
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[2], "convex")
            self.assertTrue((root / "failure.json").exists())
            self.assertFalse((root / "pilot.json").exists())

    def test_retained_budget_and_free_disk_block_before_child_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work, retained = root / "work", root / "retained"
            work.mkdir()
            retained.mkdir()
            with (
                patch.object(blender_runtime.subprocess, "Popen") as spawn,
                patch.object(
                    blender_runtime, "tree_bytes", return_value=blender_runtime.OUTPUT_LIMIT
                ),
            ):
                with self.assertRaisesRegex(ResearchError, "blender_retained_limit"):
                    blender_runtime.run_view(Path("blender"), root / "spec", work, retained, root)
                spawn.assert_not_called()
            with (
                patch.object(blender_runtime.subprocess, "Popen") as spawn,
                patch.object(
                    blender_runtime.shutil, "disk_usage", return_value=SimpleNamespace(free=0)
                ),
            ):
                with self.assertRaisesRegex(ResearchError, "blender_insufficient_disk"):
                    blender_runtime.run_view(Path("blender"), root / "spec", work, retained, root)
                spawn.assert_not_called()

    def test_worker_is_terminated_if_budget_fails(self):
        for label, usage, times in (
            ("blender_worker_memory_limit", (MEMORY_LIMIT + 1, 1), [0]),
            ("blender_worker_timeout", (1, 1), [0, VIEW_TIMEOUT + 1]),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                work, retained = root / "work", root / "retained"
                work.mkdir()
                retained.mkdir()
                child = MagicMock()
                child.poll.return_value = None
                child.__enter__.return_value = child
                monitor = MagicMock()
                monitor.sample.return_value = usage
                with (
                    patch.object(blender_runtime.subprocess, "Popen", return_value=child),
                    patch.object(blender_runtime, "_Monitor", return_value=monitor),
                    patch.object(blender_runtime, "monotonic", side_effect=times),
                    patch.object(
                        blender_runtime.shutil,
                        "disk_usage",
                        return_value=SimpleNamespace(free=20 * 1024**3),
                    ),
                ):
                    with self.assertRaisesRegex(ResearchError, label):
                        blender_runtime.run_view(
                            Path("blender"), root / "spec", work, retained, root
                        )
                child.kill.assert_called_once()
                child.wait.assert_called_once()
                monitor.close.assert_called_once()
