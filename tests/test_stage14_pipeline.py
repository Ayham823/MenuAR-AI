"""Stage 14 authored ingestion, integrity, scientific and recovery regressions."""

import json
import struct
import tempfile
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from ai.contracts.core import ArtifactRef, ContractError
from ai.contracts.evidence import DatasetPartition
from ai.contracts.spatial import DepthKind
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import create_backup, restore_backup
from backend.database import transaction
from backend.dataset_pipeline import ingest, inspect_dataset
from backend.errors import Fault
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ResearchWriter, ScopedArchive
from backend.storage import ArtifactStore
from training.blender_jobs import BlenderJob, RenderCamera
from training.dataset_fixture import INDEX, batch_bytes, fixture, generate
from training.dataset_ingest import DATASET_SCHEMA, DatasetVersion, FilePin, RuntimePins
from training.dataset_media import inspect_media
from training.dataset_split import GroupedSample, assign_groups
from training.rdls import DatasetRegistry
from training.records import ResearchError, load

SCOPE = "1" * 32
OPERATOR = "2" * 32
TOKEN = "synthetic_operator_" + "3" * 32
RUNTIME = RuntimePins("a" * 40, "b" * 64, "c" * 64)
TRAIN, VALIDATION = DatasetPartition.TRAIN, DatasetPartition.VALIDATION


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.settings = Settings(self.root / "store")
        self.service = Service(self.settings, prepare(self.settings))
        self.grant(OPERATOR, TOKEN)
        self.source = self.root / "input"
        self.batch = generate(self.source, SCOPE, "demo", seed=17)

    def grant(
        self,
        identity,
        token,
        scope=SCOPE,
        audience="research",
        purpose="development",
        role="operator",
    ):
        with transaction(self.settings.database, write=True) as connection:
            provision(connection, Principal(identity, scope, audience, purpose, role), token)

    def admit(self, directory=None, token=TOKEN, scope=SCOPE):
        return ingest(self.service, token, scope, directory or self.source, RUNTIME)

    def count(self):
        with transaction(self.settings.database) as connection:
            return connection.execute("SELECT count(*) FROM artifacts").fetchone()[0]

    def reports(self):
        return sorted((self.settings.root / "quarantine").glob("notice-*.json"))

    def test_end_to_end_annotation_and_rdls_pins(self):
        result = self.admit()
        summary = result["statistics"]
        self.assertEqual((summary["samples"], summary["split_components"]), (4, 2))
        self.assertEqual((summary["train_samples"], summary["validation_samples"]), (2, 2))
        self.assertEqual(summary["valid_depth_pixels"], summary["foreground_pixels"])
        self.assertEqual(summary["near_pairs"], 2)
        self.assertEqual(result["rdls_eligible_fixture_targets"], 4)
        detail = inspect_dataset(self.service, TOKEN, SCOPE, "demo", 1, detailed=True)
        self.assertEqual(len(detail["samples"]), 4)
        for sample in detail["samples"]:
            box = sample["foreground_box"]
            self.assertEqual((box[2] - box[0]) * (box[3] - box[1]), sample["quality"]["foreground"])
            self.assertEqual(sample["foreground"]["registered_image"], sample["rgb"])
            self.assertEqual(sample["depth"]["registered_image"], sample["rgb"])
        targets = DatasetRegistry(ScopedArchive(self.service, TOKEN, SCOPE)).targets(
            ArtifactRef(**result["rdls_manifest"])
        )
        self.assertTrue(all(target.observable_m > target.reference_m for target in targets))

    def test_replay_is_idempotent_across_authorized_operators(self):
        result = self.admit()
        count = self.count()
        other = "synthetic_other_" + "4" * 32
        self.grant("5" * 32, other)
        self.assertEqual(self.admit(), result)
        self.assertEqual(self.admit(token=other), result)
        self.assertEqual(self.count(), count)

    def test_portable_identity_matches_independent_roots(self):
        result = self.admit()
        second = Settings(self.root / "second")
        service = Service(second, prepare(second))
        with transaction(second.database, write=True) as connection:
            provision(
                connection, Principal(OPERATOR, SCOPE, "research", "development", "operator"), TOKEN
            )
        other = ingest(service, TOKEN, SCOPE, self.source, RUNTIME)
        self.assertEqual(result["portable_content_sha256"], other["portable_content_sha256"])
        self.assertEqual(result["statistics"], other["statistics"])
        self.assertNotEqual(result["manifest"]["identifier"], other["manifest"]["identifier"])

    def test_revision_keeps_previous_partition_and_parent(self):
        first = self.admit()
        second_path = self.root / "second"
        generate(
            second_path, SCOPE, "demo", seed=3, revision=2, parent=ArtifactRef(**first["manifest"])
        )
        second = self.admit(second_path)
        self.assertEqual(second["revision"], 2)
        old = inspect_dataset(self.service, TOKEN, SCOPE, "demo", 1, detailed=True)
        new = inspect_dataset(self.service, TOKEN, SCOPE, "demo", 2, detailed=True)
        self.assertEqual(
            [(s["sample_id"], s["partition"]) for s in old["samples"]],
            [(s["sample_id"], s["partition"]) for s in new["samples"]],
        )
        archive = ScopedArchive(self.service, TOKEN, SCOPE)
        saved = load(archive, ArtifactRef(**second["manifest"]), DATASET_SCHEMA, DatasetVersion)
        self.assertEqual(saved.parent, ArtifactRef(**first["manifest"]))
        self.assertEqual(inspect_dataset(self.service, TOKEN, SCOPE, "demo", 1), first)

    def test_parent_cannot_come_from_another_dataset(self):
        first = self.admit()
        second_path = self.root / "wrong-parent"
        generate(
            second_path,
            SCOPE,
            "other",
            seed=17,
            revision=2,
            parent=ArtifactRef(**first["manifest"]),
        )
        with self.assertRaisesRegex(ResearchError, "fixture_parent_mismatch"):
            self.admit(second_path)

    def test_conflicting_revision_does_not_replace_evidence(self):
        first = self.admit()
        other = self.root / "conflict"
        generate(other, SCOPE, "demo", seed=11)
        count = self.count()
        with self.assertRaisesRegex(Fault, "idempotency_conflict"):
            self.admit(other)
        self.assertEqual(inspect_dataset(self.service, TOKEN, SCOPE, "demo", 1), first)
        self.assertEqual(self.count(), count)
        self.assertEqual(len(self.reports()), 1)

    def test_pending_sources_and_unknown_versions_fail_before_payload_access(self):
        for source, version, reason in (
            ("foodkit", "10.6084/m9.figshare.31158847.v1", "dataset_permissions_pending"),
            ("menuar-authored", "pnm-planes-v2", "unsupported_source_version"),
        ):
            with self.subTest(source=source), patch("backend.dataset_pipeline._payloads") as reader:
                batch = replace(self.batch, source_id=source, source_version=version)
                (self.source / INDEX).write_bytes(batch_bytes(batch))
                with self.assertRaisesRegex(ResearchError, reason):
                    self.admit()
                reader.assert_not_called()
        self.assertEqual(self.count(), 0)

    def test_scope_and_permission_fail_before_local_file_access(self):
        cases = (
            ("control", "locked_test", "custodian"),
            ("control", "administration", "administrator"),
            ("restaurant", "restaurant", "operator"),
            ("research", "development", "reader"),
        )
        for index, (audience, purpose, role) in enumerate(cases, 6):
            identity = f"{index:032x}"
            scope = f"{100 + index:032x}"
            token = f"synthetic_fixture_grant_{index}_" + "c" * 32
            self.grant(identity, token, scope, audience, purpose, role)
            with self.subTest(purpose=purpose, role=role):
                with patch("backend.dataset_pipeline._read_file") as reader:
                    with self.assertRaises(Fault):
                        self.admit(token=token, scope=scope)
                    reader.assert_not_called()
        self.assertEqual(self.reports(), [])
        (self.source / INDEX).write_bytes(batch_bytes(replace(self.batch, scope="a" * 32)))
        with self.assertRaisesRegex(ResearchError, "fixture_scope_mismatch"):
            self.admit()
        self.assertEqual(self.count(), 0)

    def test_tampered_or_repinned_bytes_are_quarantined_without_import(self):
        pin = self.batch.samples[0].rgb
        file = self.source / f"{pin.sha256}.pnm"
        original = file.read_bytes()
        altered = original[:-1] + bytes([original[-1] ^ 1])
        file.write_bytes(altered)
        with self.assertRaisesRegex(ResearchError, "fixture_media_pin_mismatch"):
            self.admit()
        self.assertEqual(file.read_bytes(), altered)
        file.write_bytes(original)
        digest = sha256(altered).hexdigest()
        (self.source / f"{digest}.pnm").write_bytes(altered)
        first = replace(self.batch.samples[0], rgb=FilePin(digest, len(altered)))
        (self.source / INDEX).write_bytes(
            batch_bytes(replace(self.batch, samples=(first, *self.batch.samples[1:])))
        )
        with self.assertRaisesRegex(ResearchError, "authored_fixture_mismatch"):
            self.admit()
        self.assertEqual(self.count(), 0)
        self.assertEqual(
            {json.loads(path.read_bytes())["reason"] for path in self.reports()},
            {"fixture_media_pin_mismatch", "authored_fixture_mismatch"},
        )

    def test_oversized_index_rejects_without_reading_payloads(self):
        with (self.source / INDEX).open("wb") as handle:
            handle.truncate(65537)
        with self.assertRaisesRegex(ResearchError, "fixture_input_size"):
            self.admit()
        self.assertEqual(self.count(), 0)

    def test_failure_rolls_back_registry_and_recover_preserves_orphan(self):
        original = ResearchWriter.publish
        attempts = 0

        def fail(writer, *args):
            nonlocal attempts
            attempts += 1
            if attempts == 2:
                raise Fault(507, "storage_budget_exceeded")
            return original(writer, *args)

        with patch.object(ResearchWriter, "publish", fail):
            with self.assertRaisesRegex(Fault, "storage_budget_exceeded"):
                self.admit()
        self.assertEqual(self.count(), 0)
        (orphan,) = (self.settings.root / "blobs").iterdir()
        orphan_bytes = orphan.read_bytes()
        with transaction(self.settings.database, write=True) as connection:
            recovered = self.service.store.recover(connection)
            self.assertEqual(
                connection.execute("SELECT count(*) FROM idempotency").fetchone()[0], 0
            )
        self.assertEqual(recovered["quarantined"], 1)
        (retained,) = (self.settings.root / "quarantine").glob(f"*-{orphan.name}")
        self.assertEqual(retained.read_bytes(), orphan_bytes)
        self.assertEqual(self.admit()["statistics"]["samples"], 4)

    def test_restore_and_report_recheck_artifact_bytes(self):
        result = self.admit()
        snapshot = self.root / "snapshot"
        _, digest = create_backup(self.settings, snapshot)
        restored = Settings(self.root / "restored")
        restore_backup(snapshot, restored.root, digest)
        service = Service(restored, ArtifactStore(restored.root, restored.max_artifact_bytes))
        self.assertEqual(inspect_dataset(service, TOKEN, SCOPE, "demo", 1), result)
        report = inspect_dataset(service, TOKEN, SCOPE, "demo", 1, detailed=True)
        path = restored.root / "blobs" / report["samples"][0]["rgb"]["identifier"]
        path.write_bytes(b"corrupt")
        with self.assertRaisesRegex(Fault, "artifact_unavailable"):
            inspect_dataset(service, TOKEN, SCOPE, "demo", 1)

    def test_negative_grid_mask_depth_and_camera_validation(self):
        batch, data = fixture(SCOPE, "demo", seed=3)
        row = batch.samples[0]
        rgb, mask, depth, validity = (data[pin.sha256] for pin in row.files())
        with self.assertRaisesRegex(ResearchError, "fixture_media_header"):
            inspect_media(b"JPEG", mask, depth, validity, 0.001)
        wrong_grid = b"P5\n15 12\n255\n" + bytes(15 * 12)
        with self.assertRaisesRegex(ResearchError, "fixture_registration_mismatch"):
            inspect_media(rgb, wrong_grid, depth, validity, 0.001)
        with self.assertRaisesRegex(ResearchError, "fixture_mask_label"):
            inspect_media(rgb, mask[:-1] + b"\x04", depth, validity, 0.001)
        with self.assertRaisesRegex(ResearchError, "fixture_depth_validity"):
            inspect_media(rgb, mask, depth[:-2] + struct.pack(">H", 100), validity, 0.001)
        with self.assertRaisesRegex(ResearchError, "invalid_fixture_intrinsics"):
            replace(row.calibration, fx_px=-1.0)
        with self.assertRaisesRegex(ContractError, "preserve handedness"):
            replace(
                row.calibration.pose, rotation=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, -1.0))
            )

    def test_quality_flags_with_all_invalid_depth(self):
        rgb = b"P6\n9 8\n255\n" + bytes(9 * 8 * 3)
        mask = b"P5\n9 8\n255\n" + bytes(9 * 8)
        depth = b"P5\n9 8\n65535\n" + bytes(9 * 8 * 2)
        review = inspect_media(rgb, mask, depth, mask, 0.001)
        self.assertEqual(review.quality.flags, ("low_contrast", "clipped_luma", "empty_foreground"))
        self.assertIsNone(review.quality.minimum_depth_m)
        self.assertIsNone(review.foreground_box)

    def test_exact_and_near_duplicates_connect_families(self):
        rows = (
            GroupedSample("a", "x", "one", "0000000000000000"),
            GroupedSample("b", "y", "one", "0000000000000000"),
            GroupedSample("c", "z", "two", "0000000000000001"),
            GroupedSample("d", "w", "three", "ffffffffffffffff"),
        )
        result = assign_groups(rows, (), 4, 25)
        self.assertEqual(result.components, 2)
        self.assertEqual((result.exact_pairs, result.near_pairs), (1, 2))
        self.assertEqual(len(set(result.partitions[:3])), 1)
        self.assertNotEqual(result.partitions[0], result.partitions[3])

    def test_new_near_duplicate_cannot_bridge_frozen_partitions(self):
        history = (
            GroupedSample("a", "old-a", "one", "0000000000000000", TRAIN),
            GroupedSample("b", "old-b", "two", "00000000000000ff", VALIDATION),
        )
        new = (GroupedSample("c", "new", "three", "000000000000000f"),)
        with self.assertRaisesRegex(ResearchError, "fixture_partition_leakage"):
            assign_groups(new, history, 3, 25)

    def test_blender_spec_holds_out_distinct_camera_geometry_and_bounds(self):
        first, second, *_ = self.batch.samples
        pin = ArtifactRef("fixture-pin", "d" * 64)
        revealed = RenderCamera(
            "c0", first.calibration.intrinsics(pin), first.calibration.pose, False
        )
        held = RenderCamera("c1", second.calibration.intrinsics(pin), second.calibration.pose, True)
        job = BlenderJob(
            "plane", pin, pin, pin, 17, (revealed, held), DepthKind.CAMERA_Z, 1, 1024, 2048
        )
        self.assertEqual(len(job.cameras), 2)
        with self.assertRaisesRegex(ResearchError, "invalid_render_camera_sets"):
            replace(job, cameras=(revealed, replace(held, pose=revealed.pose)))
        with self.assertRaisesRegex(ResearchError, "invalid_render_limits"):
            replace(job, output_bytes=0)
