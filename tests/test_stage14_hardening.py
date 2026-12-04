"""Checks that valid individual pins cannot disguise inconsistent Stage 14 evidence."""

import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from ai.contracts.core import ArtifactRef
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import create_backup, restore_backup
from backend.database import transaction
from backend.dataset_cli import demo, runtime_pins
from backend.dataset_pipeline import LINEAGE_SCHEMA, ingest, inspect_dataset
from backend.services import Records, Service
from backend.settings import Settings
from backend.stage06_archive import REGISTRY, ResearchWriter, ScopedArchive
from backend.storage import ArtifactStore
from backend.wire import canonical
from training import rdls
from training.dataset_fixture import generate
from training.dataset_ingest import (
    CAMERA_SCHEMA,
    DATASET_SCHEMA,
    SAMPLE_SCHEMA,
    Calibration,
    DatasetVersion,
    RuntimePins,
    Sample,
)
from training.records import ResearchError, load, save

SCOPE = "1" * 32
ACTOR = "2" * 32
TOKEN = "fixture_operator_" + "3" * 32
RUNTIME = RuntimePins("a" * 40, "b" * 64, "c" * 64)


class Stage14LineageTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.settings = Settings(self.root / "store")
        self.service = Service(self.settings, prepare(self.settings))
        with transaction(self.settings.database, write=True) as connection:
            provision(
                connection, Principal(ACTOR, SCOPE, "research", "development", "operator"), TOKEN
            )
        self.archive = ScopedArchive(self.service, TOKEN, SCOPE)

    def add(self, name="demo", revision=1, parent=None):
        path = self.root / f"input-{name}-{revision}"
        generate(path, SCOPE, name, seed=17, revision=revision, parent=parent)
        receipt = ingest(self.service, TOKEN, SCOPE, path, RUNTIME)
        pin = ArtifactRef(**receipt["manifest"])
        return pin, load(self.archive, pin, DATASET_SCHEMA, DatasetVersion)

    def report(self, name="demo", revision=1, *, service=None, detailed=False):
        return inspect_dataset(
            service or self.service, TOKEN, SCOPE, name, revision, detailed=detailed
        )

    def substitute(self, records, key, pin):
        # Model an authenticated store with valid, individually hash-pinned but wrongly linked rows.
        result = records.connection.execute(
            "UPDATE idempotency SET response_json = ? WHERE scope_id = ? AND operation = ? AND key = ?",
            (canonical({"id": pin.identifier}), SCOPE, REGISTRY, key),
        )
        self.assertEqual(result.rowcount, 1)

    def rewrite(self, original, transform, *, replace_lineage=True):
        with transaction(self.settings.database, write=True) as connection:
            records = Records(
                connection,
                Principal(ACTOR, SCOPE, "research", "development", "operator"),
                self.service.store,
                self.settings.max_committed_bytes,
            )
            archive = ResearchWriter(records)
            version = transform(records, archive, original)
            pin = save(archive, DATASET_SCHEMA, version)
            suffix = f"{original.dataset_id}-{original.revision}"
            self.substitute(records, f"stage14-{suffix}", pin)
            if replace_lineage:
                link = save(archive, LINEAGE_SCHEMA, pin)
                self.substitute(records, f"stage14-lineage-{suffix}", link)
            return pin

    def test_rejects_other_dataset_rdls_manifest_with_identical_sample_ids_and_partitions(self):
        _, version = self.add()
        _, other = self.add("other")
        registry = rdls.DatasetRegistry(self.archive)

        def signature(row):
            return row.sample_id, row.partition

        self.assertEqual(
            list(map(signature, registry.targets(version.rdls_manifest))),
            list(map(signature, registry.targets(other.rdls_manifest))),
        )
        self.rewrite(version, lambda _, __, row: replace(row, rdls_manifest=other.rdls_manifest))
        with self.assertRaisesRegex(ResearchError, "fixture_rdls_manifest_mismatch"):
            self.report()

    def test_rejects_rdls_parent_from_previous_revision_even_when_rows_match(self):
        first_pin, first = self.add()
        _, second = self.add(revision=2, parent=first_pin)
        self.rewrite(second, lambda _, __, row: replace(row, rdls_manifest=first.rdls_manifest))
        with self.assertRaisesRegex(ResearchError, "fixture_rdls_manifest_mismatch"):
            self.report(revision=2)

    def test_rejects_rich_parent_from_another_dataset(self):
        first_pin, _ = self.add()
        _, second = self.add(revision=2, parent=first_pin)
        other_pin, _ = self.add("other")
        self.rewrite(second, lambda _, __, row: replace(row, parent=other_pin))
        with self.assertRaisesRegex(ResearchError, "fixture_parent_mismatch"):
            self.report(revision=2)

    def test_rejects_wrong_rdls_parent_even_with_correct_rich_parent(self):
        first_pin, _ = self.add()
        _, second = self.add(revision=2, parent=first_pin)
        _, other = self.add("other")

        def change_parent(records, archive, row):
            manifest = load(archive, row.rdls_manifest, "dataset", rdls.Manifest)
            altered = save(archive, "dataset", replace(manifest, parent=other.rdls_manifest))
            self.substitute(records, "dataset-s14-demo-2", altered)
            return replace(row, rdls_manifest=altered)

        self.rewrite(second, change_parent)
        with self.assertRaisesRegex(ResearchError, "fixture_rdls_manifest_mismatch"):
            self.report(revision=2)

    def test_rejects_equivalent_metrics_from_bundle_for_another_normalized_sample(self):
        _, version = self.add()
        _, other = self.add("other")
        other_manifest = load(self.archive, other.rdls_manifest, "dataset", rdls.Manifest)

        def swap(records, archive, row):
            manifest = load(archive, row.rdls_manifest, "dataset", rdls.Manifest)
            entry = replace(manifest.entries[0], bundle=other_manifest.entries[0].bundle)
            amended = save(
                archive, "dataset", replace(manifest, entries=(entry, *manifest.entries[1:]))
            )
            self.substitute(records, "dataset-s14-demo-1", amended)
            self.assertEqual(len(rdls.DatasetRegistry(archive).targets(amended)), 4)
            return replace(row, rdls_manifest=amended)

        self.rewrite(version, swap)
        with self.assertRaisesRegex(ResearchError, "fixture_rdls_bundle_mismatch"):
            self.report()

    def test_valid_bundle_with_changed_reference_fails_after_restore(self):
        _, version = self.add()

        def change(records, archive, row):
            manifest = load(archive, row.rdls_manifest, "dataset", rdls.Manifest)
            entry = manifest.entries[0]
            bundle = load(archive, entry.bundle, "bundle", rdls.Bundle)
            reference = replace(
                bundle.reference, length=replace(bundle.reference.length, value=0.2)
            )
            bundle_pin = save(archive, "bundle", replace(bundle, reference=reference))
            entry = replace(entry, bundle=bundle_pin)
            amended = save(
                archive, "dataset", replace(manifest, entries=(entry, *manifest.entries[1:]))
            )
            self.substitute(records, "dataset-s14-demo-1", amended)
            self.assertEqual(rdls.DatasetRegistry(archive).targets(amended)[0].reference_m, 0.2)
            return replace(row, rdls_manifest=amended)

        self.rewrite(version, change)
        snapshot = self.root / "snapshot"
        _, digest = create_backup(self.settings, snapshot)
        restored = Settings(self.root / "restored")
        restore_backup(snapshot, restored.root, digest)
        service = Service(restored, ArtifactStore(restored.root, restored.max_artifact_bytes))
        with self.assertRaisesRegex(ResearchError, "fixture_rdls_bundle_mismatch"):
            self.report(service=service)

    def test_original_non_reprojective_fixture_keeps_its_content_identity(self):
        self.add()
        report = self.report(detailed=True)
        self.assertEqual(
            report["portable_content_sha256"],
            "cb93e2be11936b8762f1e6a6061f1d54e7b3c920b26149dd3afb853812ebfd2e",
        )
        left, right = report["samples"][:2]
        self.assertEqual(right["foreground_box"][0] - left["foreground_box"][0], 1)
        dx = right["pose"]["translation"][0] - left["pose"]["translation"][0]
        projected_shift = -left["intrinsics"]["fx_px"] * dx / left["quality"]["minimum_depth_m"]
        self.assertAlmostEqual(projected_shift, -0.5)

    def test_derived_manifest_fields_are_recomputed(self):
        _, version = self.add()
        for change, reason in (
            ({"input_sha256": "2" * 64}, "fixture_input_digest_mismatch"),
            ({"portable_content_sha256": "3" * 64}, "fixture_portable_digest_mismatch"),
            (
                {"statistics": replace(version.statistics, near_pairs=999)},
                "fixture_statistics_mismatch",
            ),
        ):
            with self.subTest(field=next(iter(change))):
                self.rewrite(version, lambda _, __, row: replace(row, **change))
                with self.assertRaisesRegex(ResearchError, reason):
                    self.report()

    def test_rejects_valid_but_wrong_normalized_sample_calibration_and_media(self):
        _, version = self.add()

        def replace_sample(archive, row, sample):
            entry = replace(row.entries[0], normalized=save(archive, SAMPLE_SCHEMA, sample))
            return replace(row, entries=(entry, *row.entries[1:]))

        def wrong_camera(archive, sample):
            calibration = load(archive, sample.intrinsics.calibration, CAMERA_SCHEMA, Calibration)
            moved = replace(calibration, fx_px=calibration.fx_px + 1)
            return replace(sample, intrinsics=moved.intrinsics(save(archive, CAMERA_SCHEMA, moved)))

        def wrong_depth(archive, sample):
            other = load(archive, version.entries[-1].normalized, SAMPLE_SCHEMA, Sample)
            return replace(sample, depth=replace(sample.depth, raster=other.depth.raster))

        for alter, reason in (
            (
                lambda _, s: replace(s, quality=replace(s.quality, foreground=0)),
                "fixture_normalized_sample_mismatch",
            ),
            (lambda _, s: replace(s, authored_width_m=0.2), "fixture_normalized_sample_mismatch"),
            (lambda _, s: replace(s, observable_width_m=0.2), "fixture_normalized_sample_mismatch"),
            (wrong_camera, "fixture_calibration_lineage_mismatch"),
            (wrong_depth, "fixture_media_lineage_mismatch"),
        ):
            with self.subTest(alter=alter):

                def alter_manifest(_, archive, row):
                    old = load(archive, row.entries[0].normalized, SAMPLE_SCHEMA, Sample)
                    return replace_sample(archive, row, alter(archive, old))

                self.rewrite(version, alter_manifest)
                with self.assertRaisesRegex(ResearchError, reason):
                    self.report()

    def test_same_bytes_with_different_media_identity_do_not_replace_a_binding(self):
        _, version = self.add()

        def alias_depth(records, archive, row):
            entry = row.entries[0]
            sample = load(archive, entry.normalized, SAMPLE_SCHEMA, Sample)
            original = sample.depth.raster
            data, mime = records.download(original.identifier)
            alias = archive.publish("test-media-alias", None, data, "evidence", mime)
            self.assertEqual(alias.sha256, original.sha256)
            self.assertNotEqual(alias.identifier, original.identifier)
            amended = replace(sample, depth=replace(sample.depth, raster=alias))
            entry = replace(entry, normalized=save(archive, SAMPLE_SCHEMA, amended))
            return replace(row, entries=(entry, *row.entries[1:]))

        self.rewrite(version, alias_depth)
        with self.assertRaisesRegex(ResearchError, "fixture_media_lineage_mismatch"):
            self.report()

    def test_replay_rechecks_normalized_evidence(self):
        _, version = self.add()
        self.rewrite(version, lambda _, __, row: replace(row, portable_content_sha256="4" * 64))
        with self.assertRaisesRegex(ResearchError, "fixture_portable_digest_mismatch"):
            ingest(self.service, TOKEN, SCOPE, self.root / "input-demo-1", RUNTIME)

    def test_lineage_binding_must_match_rich_manifest(self):
        _, version = self.add()
        self.rewrite(
            version,
            lambda _, __, row: replace(row, portable_content_sha256="4" * 64),
            replace_lineage=False,
        )
        with self.assertRaisesRegex(ResearchError, "fixture_lineage_manifest_mismatch"):
            self.report()

    def test_legacy_receipt_reads_separately_and_can_parent_a_new_revision(self):
        _, version = self.add()

        def legacy(records, archive, row):
            manifest = load(archive, row.rdls_manifest, "dataset", rdls.Manifest)
            entries = []
            for entry in manifest.entries:
                bundle = load(archive, entry.bundle, "bundle", rdls.Bundle)
                reference = replace(bundle.reference, pairing=entry.sample_id)
                legacy_bundle = replace(bundle, pairing=entry.sample_id, reference=reference)
                entries.append(replace(entry, bundle=save(archive, "bundle", legacy_bundle)))
            amended = save(archive, "dataset", replace(manifest, entries=tuple(entries)))
            self.substitute(records, "dataset-s14-demo-1", amended)
            records.connection.execute(
                "DELETE FROM idempotency WHERE scope_id = ? AND operation = ? AND key = ?",
                (SCOPE, REGISTRY, "stage14-lineage-demo-1"),
            )
            return replace(row, rdls_manifest=amended)

        prior = self.rewrite(version, legacy, replace_lineage=False)
        self.assertEqual(self.report()["lineage_profile"], "legacy_sample_id")
        self.add(revision=2, parent=prior)
        report = self.report(revision=2, detailed=True)
        self.assertEqual(report["lineage_profile"], "exact_normalized_sample")
        self.assertEqual(report["legacy_lineage_revisions"], [1])
        self.assertEqual(report["samples"][0]["rdls_target"]["reference_m"], 0.097)

    def test_runtime_mismatch_before_commit_leaves_no_visible_revision(self):
        path = self.root / "input"
        generate(path, SCOPE, "demo", seed=17)
        guard = Mock(side_effect=[None, ResearchError("fixture_runtime_identity_changed")])
        with self.assertRaisesRegex(ResearchError, "fixture_runtime_identity_changed"):
            ingest(self.service, TOKEN, SCOPE, path, RUNTIME, verify_runtime=guard)
        self.assertEqual(guard.call_count, 2)
        with self.assertRaisesRegex(ResearchError, "fixture_dataset_not_found"):
            self.report()
        with transaction(self.settings.database, write=True) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM artifacts").fetchone()[0], 0)
            recovered = self.service.store.recover(connection)
        self.assertGreater(recovered["quarantined"], 0)


class Stage14RuntimeTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        (self.root / "frontend").mkdir()
        (self.root / "training").mkdir()
        (self.root / "uv.lock").write_bytes(b"locked-python\n")
        (self.root / "frontend/package-lock.json").write_bytes(b"locked-browser\n")
        (self.root / "training/fixture.py").write_bytes(b"fixture = 1\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git(
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        )

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.root, stderr=subprocess.PIPE)

    def test_pins_read_committed_and_checkout_lock_bytes(self):
        pinned = runtime_pins(self.root)
        (self.root / "uv.lock").write_bytes(b"altered-python\n")
        original = subprocess.check_output

        def stale_status(args, **kwargs):
            return b"" if args[1] == "status" else original(args, **kwargs)

        # The direct lock check still works if a clean status observation is stale.
        with patch("backend.dataset_cli.subprocess.check_output", side_effect=stale_status):
            with self.assertRaisesRegex(ResearchError, "fixture_runtime_lock_changed"):
                runtime_pins(self.root)
        self.assertEqual(pinned.code_revision, self.git("rev-parse", "HEAD").decode().strip())

    def test_rejects_index_flags_that_hide_checkout_changes(self):
        self.git("update-index", "--assume-unchanged", "training/fixture.py")
        (self.root / "training/fixture.py").write_bytes(b"fixture = 2\n")
        with self.assertRaisesRegex(ResearchError, "fixture_runtime_unverified_index"):
            runtime_pins(self.root)

    def test_rejects_head_changed_during_capture(self):
        original = subprocess.check_output
        reads = 0

        def moved(args, **kwargs):
            nonlocal reads
            if args[1] == "rev-parse":
                reads += 1
                if reads == 2:
                    return b"f" * 40 + b"\n"
            return original(args, **kwargs)

        with patch("backend.dataset_cli.subprocess.check_output", side_effect=moved):
            with self.assertRaisesRegex(ResearchError, "fixture_runtime_identity_changed"):
                runtime_pins(self.root)

    def test_demo_final_check_detects_change_after_restored_inspection(self):
        changed = replace(RUNTIME, code_revision="d" * 40)
        with patch("backend.dataset_cli.runtime_pins", side_effect=[RUNTIME] * 5 + [changed]):
            with self.assertRaisesRegex(ResearchError, "fixture_runtime_identity_changed"):
                demo(self.root / "demo", RUNTIME)
        self.assertTrue((self.root / "demo/restored/menuar.sqlite3").is_file())
