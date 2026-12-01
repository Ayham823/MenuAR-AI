"""Synthetic RDLS, trainer recovery and canonical policy regressions."""

import math
import secrets
import unittest
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from ai.contracts.core import ArtifactRef
from backend.access import Principal, provision
from backend.app import prepare
from backend.database import transaction
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ScopedArchive
from training.metrics import IdentityBaseline, ZeroBaseline, evaluate
from training.rdls import (
    Analysis,
    Bundle,
    DatasetRegistry,
    Entry,
    Length,
    Manifest,
    ManualFixture,
    MetricScaleTarget,
    NextViewTarget,
    Origin,
    Partition,
    ReferenceKind,
    Rights,
    Source,
    Support,
    Target,
    Unit,
    ingest_manual_fixture,
)
from training.records import ResearchError, canonical, load, save
from training.runner import (
    ALGORITHM,
    CHECKPOINT_VERSION,
    AttemptStart,
    Checkpoint,
    Config,
    Experiment,
    Runner,
)
from training.stage06_demo import fixture_entry

RUNTIME = ("fixture-commit", "a" * 64, "b" * 64, "fixture environment")


class MemoryArchive:
    scope = "test-research"

    def __init__(self):
        self.rows, self.keys, self.bindings, self.reads = {}, {}, {}, []

    def put(self, data, *, key=None):
        digest = sha256(data).hexdigest()
        if key is not None:
            return self._bind(self.keys, key, data)
        self.rows[digest] = data
        return ArtifactRef(digest, digest)

    def _bind(self, bindings, key, data):
        digest = sha256(data).hexdigest()
        pin = bindings.setdefault(key, ArtifactRef(uuid4().hex, digest))
        if pin.sha256 != digest:
            raise ResearchError("revision_conflict")
        self.rows[pin.identifier] = data
        return pin

    def bind(self, key, data):
        return self._bind(self.bindings, key, data)

    def resolve(self, key):
        return self.bindings.get(key)

    def get(self, reference):
        self.reads.append(reference)
        return self.rows[reference.identifier]


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.archive = MemoryArchive()
        self.registry = DatasetRegistry(self.archive)

    def fixtures(self, masked=False):
        rows = [
            fixture_entry(
                self.archive, index, Partition.TRAIN if index < 4 else Partition.VALIDATION
            )
            for index in range(1, 6)
        ]
        if masked:
            rows.append(
                fixture_entry(self.archive, 6, Partition.VALIDATION, manual=True, paired=False)
            )
        pin = self.registry.register(Manifest(self.archive.scope, "fixture", 1, tuple(rows)))
        analysis = save(self.archive, "analysis", Analysis(pin, self.registry.targets(pin)))
        return pin, analysis

    def experiment(self, *, masked=False, baseline=None, config=None):
        pin, analysis = self.fixtures(masked)
        baseline = baseline or IdentityBaseline()
        runner = Runner(self.archive, baseline, RUNTIME)
        record = Experiment(
            self.archive.scope,
            "fixture-run",
            pin,
            analysis,
            config or Config(23, 50, 0.2, 10, 30, 2**32, 10),
            ALGORITHM,
            baseline.key,
            *RUNTIME,
        )
        return runner, runner.register(record), record

    def read_checkpoint(self, pin):
        return load(self.archive, pin, "checkpoint", Checkpoint, version=CHECKPOINT_VERSION)

    def issue_checkpoint(self, checkpoint, start):
        save(self.archive, "attempt_start", start, binding=f"attempt-start-{start.attempt_id}")
        return save(
            self.archive,
            "checkpoint",
            checkpoint,
            binding=f"checkpoint-{checkpoint.attempt_id}-{checkpoint.epoch}",
            version=CHECKPOINT_VERSION,
        )

    def test_manifest_versions_are_immutable_and_keep_groups_across_history(self):
        first = fixture_entry(self.archive, 1, Partition.TRAIN)
        m1 = Manifest(self.archive.scope, "fixture", 1, (first,))
        pin = self.registry.register(m1)
        self.assertEqual(self.registry.register(m1), pin)
        other = fixture_entry(self.archive, 2, Partition.TRAIN)
        with self.assertRaisesRegex(ResearchError, "revision_conflict"):
            self.registry.register(replace(m1, entries=(other,)))
        m2 = Manifest(self.archive.scope, "fixture", 2, (first, other), pin)
        self.assertEqual(len(self.registry.targets(self.registry.register(m2))), 2)
        moved = replace(m2, entries=(replace(first, partition=Partition.VALIDATION),))
        with self.assertRaisesRegex(ResearchError, "dish_partition_leakage"):
            self.registry.register(moved)

    def test_group_duplication_and_locked_are_rejected_before_bundle_reads(self):
        fake = ArtifactRef("never-read", "a" * 64)
        same_group = (
            Entry("x", "dish", Partition.TRAIN, fake),
            Entry("y", "dish", Partition.VALIDATION, ArtifactRef("unset", "b" * 64)),
        )
        with self.assertRaisesRegex(ResearchError, "dish_partition_leakage"):
            Manifest(self.archive.scope, "dataset", 1, same_group)
        locked = Manifest(
            self.archive.scope, "dataset", 1, (Entry("x", "dish", Partition.LOCKED_TEST, fake),)
        )
        with self.assertRaisesRegex(ResearchError, "partition_forbidden"):
            self.registry.register(locked)
        self.assertEqual(self.archive.reads, [])

    def test_dropped_sample_cannot_be_relabelled_or_moved_in_later_revision(self):
        item = fixture_entry(self.archive, 1, Partition.TRAIN)
        r1 = self.registry.register(Manifest(self.archive.scope, "fixture", 1, (item,)))
        other = fixture_entry(self.archive, 2, Partition.TRAIN)
        r2 = self.registry.register(Manifest(self.archive.scope, "fixture", 2, (other,), r1))
        bundle = load(self.archive, item.bundle, "bundle", Bundle)

        def relabel(pin):
            source = load(self.archive, pin, "fixture_source", Source)
            return save(self.archive, "fixture_source", replace(source, dish_group="new-dish"))

        changed = save(
            self.archive,
            "bundle",
            replace(
                bundle,
                result_source=relabel(bundle.result_source),
                reference=replace(bundle.reference, source=relabel(bundle.reference.source)),
            ),
        )
        for split in (Partition.TRAIN, Partition.VALIDATION):
            with (
                self.subTest(split=split),
                self.assertRaisesRegex(ResearchError, "sample_lineage_conflict"),
            ):
                relabelled = Entry(item.sample_id, "new-dish", split, changed)
                self.registry.register(
                    Manifest(self.archive.scope, "fixture", 3, (relabelled,), r2)
                )
        self.registry.register(Manifest(self.archive.scope, "fixture", 3, (item,), r2))

    def test_reused_bundle_and_source_require_exact_pins(self):
        item = fixture_entry(self.archive, 1, Partition.TRAIN)
        first = self.registry.register(Manifest(self.archive.scope, "fixture", 1, (item,)))
        second = Manifest(self.archive.scope, "fixture", 2, (item,), first)
        alias = self.archive.put(self.archive.get(item.bundle), key="bundle-alias")
        with self.assertRaisesRegex(ResearchError, "bundle_lineage_conflict"):
            self.registry.register(replace(second, entries=(replace(item, bundle=alias),)))

        bundle = load(self.archive, item.bundle, "bundle", Bundle)
        for field in ("result", "reference"):
            with self.subTest(field=field):
                source_pin = bundle.result_source if field == "result" else bundle.reference.source
                alias = self.archive.put(self.archive.get(source_pin), key=f"{field}-alias")
                altered = (
                    replace(bundle, result_source=alias)
                    if field == "result"
                    else replace(bundle, reference=replace(bundle.reference, source=alias))
                )
                bundle_pin = save(self.archive, "bundle", altered)
                with self.assertRaisesRegex(ResearchError, "source_lineage_conflict"):
                    self.registry.register(
                        replace(second, entries=(replace(item, bundle=bundle_pin),))
                    )

        revised = save(
            self.archive,
            "bundle",
            replace(bundle, result_length=replace(bundle.result_length, value=31)),
        )
        update = self.registry.register(replace(second, entries=(replace(item, bundle=revised),)))
        self.assertEqual(self.registry.targets(update)[0].bundle, revised)

    def test_only_canonical_dataset_revisions_can_be_read_or_used_as_ancestors(self):
        item = fixture_entry(self.archive, 1, Partition.TRAIN)
        first = Manifest(self.archive.scope, "fixture", 1, (item,))
        canonical_pin = self.registry.register(first)
        raw = self.archive.put(self.archive.get(canonical_pin), key="dataset-fixture-1")
        self.assertEqual(raw.sha256, canonical_pin.sha256)
        self.assertNotEqual(raw, canonical_pin)
        with self.assertRaisesRegex(ResearchError, "unregistered_dataset_revision"):
            self.registry.targets(raw)
        bad_child = Manifest(self.archive.scope, "fixture", 2, (item,), raw)
        with self.assertRaisesRegex(ResearchError, "unregistered_dataset_revision"):
            self.registry.register(bad_child)
        # Even a trusted child binding cannot legitimize its unregistered ancestor.
        bad_child_pin = save(self.archive, "dataset", bad_child, binding="dataset-fixture-2")
        with self.assertRaisesRegex(ResearchError, "unregistered_dataset_revision"):
            self.registry.targets(bad_child_pin)

    def test_source_group_and_product_use_are_denied(self):
        item = fixture_entry(self.archive, 1, Partition.TRAIN)
        manifest = Manifest(
            self.archive.scope, "dataset", 1, (replace(item, dish_group="incorrect"),)
        )
        with self.assertRaisesRegex(ResearchError, "foreign_source"):
            self.registry.register(manifest)
        raw = load(self.archive, item.bundle, "bundle", Bundle)
        source = load(self.archive, raw.result_source, "fixture_source", Source)
        ref = save(self.archive, "fixture_source", replace(source, origin=Origin.PRODUCT))
        bundle = save(self.archive, "bundle", replace(raw, result_source=ref))
        with self.assertRaisesRegex(ResearchError, "source_purpose_forbidden"):
            self.registry.register(replace(manifest, entries=(replace(item, bundle=bundle),)))

    def test_reference_tiers_rights_unpaired_and_shape_only_mask_labels(self):
        entries = (
            fixture_entry(self.archive, 1, Partition.TRAIN, manual=True, paired=False),
            fixture_entry(
                self.archive, 2, Partition.TRAIN, manual=True, kind=ReferenceKind.TEACHER
            ),
            fixture_entry(self.archive, 3, Partition.TRAIN, kind=ReferenceKind.PHYSICAL),
            fixture_entry(self.archive, 4, Partition.TRAIN, rights=Rights.UNKNOWN),
            fixture_entry(self.archive, 5, Partition.VALIDATION, alignment="shape_only"),
            fixture_entry(self.archive, 6, Partition.VALIDATION, manual=True),
        )
        pin = self.registry.register(Manifest(self.archive.scope, "dataset", 1, entries))
        targets = self.registry.targets(pin)
        self.assertEqual(
            tuple(t.reason for t in targets),
            (
                "unpaired",
                "reference_not_eligible",
                "reference_not_eligible",
                "training_rights_unresolved",
                "metric_alignment_missing",
                None,
            ),
        )
        self.assertTrue(all(t.reference_m is None and t.error_m is None for t in targets[:-1]))
        self.assertAlmostEqual(targets[-1].reference_m, 1.1)
        self.assertEqual(targets[-1].support, Support.INFERRED)

    def test_manual_original_preserved_and_lineage_cannot_be_changed(self):
        value = ManualFixture(
            self.archive.scope,
            "item",
            "dish",
            "synthetic_fixture",
            None,
            "Synthetic export",
            "unknown",
            Rights.UNKNOWN,
            Length(20, Unit.CM, "fixture-axis", Support.INFERRED),
        )
        data = (
            canonical({"schema": "manual_fixture", "version": 1, "payload": asdict(value)}) + b"\n"
        )
        ref = ingest_manual_fixture(self.archive, data)
        source = load(self.archive, ref, "fixture_source", Source)
        self.assertEqual(self.archive.get(source.original), data)
        altered = Bundle("item", ref, None, replace(value.length, value=30), None, "identity")
        bundle = save(self.archive, "bundle", altered)
        with self.assertRaisesRegex(ResearchError, "manual_lineage_mismatch"):
            self.registry.register(
                Manifest(
                    self.archive.scope, "a", 1, (Entry("item", "dish", Partition.TRAIN, bundle),)
                )
            )
        before = len(self.archive.rows)
        for payload in (
            {**asdict(value), "purpose": "product"},
            {**asdict(value), "length": {**asdict(value.length), "support": "observed"}},
            {**asdict(value), "scope": "foreign"},
        ):
            with self.assertRaises(ResearchError):
                ingest_manual_fixture(
                    self.archive,
                    canonical({"schema": "manual_fixture", "version": 1, "payload": payload}),
                )
        self.assertEqual(len(self.archive.rows), before)

    def test_metrics_math_and_missing_behavior(self):
        ref = ArtifactRef("fixture", "a" * 64)

        def target(observable, expected):
            return Target(
                "x",
                Partition.VALIDATION,
                observable,
                expected,
                None,
                None,
                ref,
                None,
                None,
                Support.INFERRED,
            )

        a, b = evaluate(
            (target(1, 2), target(1, 4), target(1, None)),
            Partition.VALIDATION,
            IdentityBaseline().predict,
        )
        self.assertEqual((a.value, a.evaluated, a.missing, a.unit), (2, 2, 1, "m"))
        self.assertAlmostEqual(b.value, math.sqrt(5))
        self.assertIsNone(
            evaluate((target(1, None),), Partition.VALIDATION, ZeroBaseline().predict)[0].value
        )
        with self.assertRaisesRegex(ResearchError, "partition_forbidden"):
            evaluate((), Partition.LOCKED_TEST, IdentityBaseline().predict)

    def test_interrupted_resume_matches_uninterrupted_parameters_and_reports(self):
        runner, pin, _ = self.experiment()
        _, first = runner.run(pin, interrupt_after=13)
        self.assertEqual((first.status, first.epochs_completed), ("interrupted", 13))
        attempt_pin, attempt = runner.run(pin, resume=first.checkpoint)
        _, uninterrupted = runner.run(pin)
        self.assertEqual(attempt.validation, uninterrupted.validation)
        resumed = self.read_checkpoint(attempt.checkpoint)
        complete = self.read_checkpoint(uninterrupted.checkpoint)
        self.assertEqual(resumed.parameters, complete.parameters)
        self.assertLess(attempt.validation[0].value, attempt.baseline_validation[0].value)
        _, report = runner.candidate(pin, attempt_pin)
        self.assertEqual(
            (report.evidence_status, report.promotion),
            ("ready_for_review", "synthetic_only_no_promotion"),
        )

    def test_corrupt_incompatible_and_unsafe_checkpoint_rejected(self):
        runner, pin, _ = self.experiment()
        _, first = runner.run(pin, interrupt_after=10)
        checkpoint = self.read_checkpoint(first.checkpoint)
        changed = save(
            self.archive,
            "checkpoint",
            replace(checkpoint, config_sha256="f" * 64),
            version=CHECKPOINT_VERSION,
        )
        with self.assertRaisesRegex(ResearchError, "incompatible_checkpoint"):
            runner.run(pin, resume=changed)
        with self.assertRaisesRegex(ResearchError, "invalid_research_json"):
            runner.run(pin, resume=self.archive.put(b"\x80\x04unsafe"))
        self.archive.rows[first.checkpoint.identifier] = b"changed bytes"
        with self.assertRaisesRegex(ResearchError, "artifact_digest_mismatch"):
            runner.run(pin, resume=first.checkpoint)

    def test_resource_failure_and_masked_evidence_block_candidate_readiness(self):
        runner, pin, _ = self.experiment(masked=True)
        attempt_pin, attempt = runner.run(pin)
        self.assertEqual(attempt.validation[0].missing, 1)
        self.assertEqual(runner.candidate(pin, attempt_pin)[1].evidence_status, "incomplete")
        with patch("training.runner.peak_rss_bytes", return_value=2**33):
            failure_pin, failure = runner.run(pin)
        self.assertEqual((failure.status, failure.reason), ("failed", "resource_budget_exceeded"))
        self.assertEqual(runner.candidate(pin, failure_pin)[1].evidence_status, "incomplete")

    def test_checkpoint_history_is_verified_before_resume(self):
        runner, pin, _ = self.experiment()
        _, first = runner.run(pin, interrupt_after=20)
        current = self.read_checkpoint(first.checkpoint)
        self.assertIsNotNone(current.previous)
        self.archive.rows[current.previous.identifier] = b"corrupted ancestor"
        with self.assertRaisesRegex(ResearchError, "artifact_digest_mismatch"):
            runner.run(pin, resume=first.checkpoint)

    def test_structurally_valid_forged_checkpoint_does_not_resume(self):
        runner, pin, _ = self.experiment()
        _, first = runner.run(pin, interrupt_after=10)
        checkpoint = self.read_checkpoint(first.checkpoint)
        fabricated = replace(checkpoint, parameters=(3.0, 5.0))
        raw = save(self.archive, "checkpoint", fabricated, version=CHECKPOINT_VERSION)
        self.assertEqual(self.read_checkpoint(raw), fabricated)
        with self.assertRaisesRegex(ResearchError, "unregistered_checkpoint"):
            runner.run(pin, resume=raw)

        fabricated = replace(fabricated, attempt_id="fabricated")
        forged = self.issue_checkpoint(fabricated, AttemptStart("fabricated", pin, None, 10))
        with self.assertRaisesRegex(ResearchError, "checkpoint_replay_mismatch"):
            runner.run(pin, resume=forged)

    def test_registered_checkpoint_with_exact_weights_cannot_skip_scheduled_history(self):
        runner, pin, _ = self.experiment()
        _, first = runner.run(pin, interrupt_after=20)
        genuine = self.read_checkpoint(first.checkpoint)
        forged = replace(genuine, attempt_id="incomplete-chain", previous=None)
        shortened = self.issue_checkpoint(forged, AttemptStart("incomplete-chain", pin, None, 20))
        with self.assertRaisesRegex(ResearchError, "checkpoint_history_gap"):
            runner.run(pin, resume=shortened)

        wrong_start = self.issue_checkpoint(
            replace(genuine, attempt_id="wrong-start"), AttemptStart("wrong-start", pin, None, 20)
        )
        with self.assertRaisesRegex(ResearchError, "checkpoint_resume_lineage_mismatch"):
            runner.run(pin, resume=wrong_start)

    def test_fabricated_attempt_cannot_borrow_valid_scores_and_checkpoint_for_review(self):
        runner, pin, _ = self.experiment()
        actual_pin, actual = runner.run(pin)
        copied = save(self.archive, "attempt", actual)
        self.assertEqual(copied.sha256, actual_pin.sha256)
        with self.assertRaisesRegex(ResearchError, "unregistered_attempt"):
            runner.candidate(pin, copied)

        fabricated = replace(actual, attempt_id="borrowed")
        fake_pin = save(self.archive, "attempt", fabricated, binding="attempt-borrowed")
        with self.assertRaisesRegex(ResearchError, "unregistered_attempt_start"):
            runner.candidate(pin, fake_pin)
        save(
            self.archive,
            "attempt_start",
            AttemptStart("borrowed", pin, None, None),
            binding="attempt-start-borrowed",
        )
        _, candidate = runner.candidate(pin, fake_pin)
        self.assertEqual(
            (candidate.evidence_status, candidate.promotion),
            ("incomplete", "synthetic_only_no_promotion"),
        )

    def test_canonically_registered_experiment_required_for_run_and_review(self):
        runner, pin, record = self.experiment()
        actual, _ = runner.run(pin)
        copied = save(self.archive, "experiment", record)
        self.assertEqual(copied.sha256, pin.sha256)
        with self.assertRaisesRegex(ResearchError, "unregistered_experiment"):
            runner.run(copied)
        with self.assertRaisesRegex(ResearchError, "unregistered_experiment"):
            runner.candidate(copied, actual)

    def test_checkpoint_can_recover_when_attempt_receipt_was_not_published(self):
        runner, pin, _ = self.experiment()
        attempt_id = uuid4()
        bind = self.archive.bind

        def fail_receipt(key, data):
            if key == f"attempt-{attempt_id.hex}":
                raise ResearchError("simulated_attempt_write_failure")
            return bind(key, data)

        with (
            patch("training.runner.uuid4", return_value=attempt_id),
            patch.object(self.archive, "bind", side_effect=fail_receipt),
            self.assertRaisesRegex(ResearchError, "simulated_attempt_write_failure"),
        ):
            runner.run(pin, interrupt_after=13)
        checkpoint = self.archive.resolve(f"checkpoint-{attempt_id.hex}-13")
        self.assertIsNotNone(checkpoint)
        with (
            patch("training.runner.peak_rss_bytes", return_value=2**33),
            self.assertRaisesRegex(ResearchError, "verification_budget_exceeded"),
        ):
            runner.run(pin, resume=checkpoint)

        attempt_pin, recovered = runner.run(pin, resume=checkpoint)
        self.assertEqual(runner.candidate(pin, attempt_pin)[1].evidence_status, "ready_for_review")
        terminal_pin, terminal = runner.run(pin, resume=recovered.checkpoint)
        self.assertEqual(terminal.checkpoint, recovered.checkpoint)
        self.assertEqual(runner.candidate(pin, terminal_pin)[1].evidence_status, "ready_for_review")

    def test_future_target_contracts_preserve_masks_and_validate_units(self):
        ref = ArtifactRef("fixture", "a" * 64)
        target = NextViewTarget(0.1, None, None, 0.2, None, None, ref)
        self.assertIsNone(target.scale_gain)
        self.assertIsNone(target.capture_cost)
        with self.assertRaisesRegex(ResearchError, "invalid_capture_cost"):
            replace(target, capture_cost=-1)
        self.assertEqual(MetricScaleTarget(0.1, 0.2, ref).reference_m, 0.2)
        with self.assertRaisesRegex(ResearchError, "invalid_scale_target"):
            MetricScaleTarget(0.1, 0, ref)

    def test_adapter_pin_runtime_and_analysis_are_verified(self):
        runner, pin, experiment = self.experiment(baseline=ZeroBaseline())
        _, attempt = runner.run(pin)
        self.assertGreater(attempt.baseline_validation[0].value, 0)
        with self.assertRaisesRegex(ResearchError, "incompatible_baseline"):
            Runner(self.archive, IdentityBaseline(), RUNTIME).run(pin)
        with self.assertRaisesRegex(ResearchError, "incompatible_runtime"):
            Runner(self.archive, ZeroBaseline(), (*RUNTIME[:-1], "other")).run(pin)
        data = load(self.archive, experiment.analysis, "analysis", Analysis)
        altered = save(self.archive, "analysis", replace(data, targets=data.targets[:-1]))
        with self.assertRaisesRegex(ResearchError, "analysis_lineage_mismatch"):
            runner.register(replace(experiment, analysis=altered))


class CanonicalArchiveTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.settings = Settings(root)
        self.service = Service(self.settings, prepare(self.settings))

    def grant(self, audience="research", purpose="development", role="operator", scope=None):
        scope, token = scope or uuid4().hex, secrets.token_urlsafe(32)
        with transaction(self.settings.database, write=True) as connection:
            provision(connection, Principal(uuid4().hex, scope, audience, purpose, role), token)
        return token, scope

    def test_shared_stage05_storage_scope_and_origin_guards(self):
        token, scope = self.grant()
        main = ScopedArchive(self.service, token, scope)
        ref = main.put(b'{"synthetic":true}', key="version-one")
        self.assertEqual(main.put(b'{"synthetic":true}', key="version-one"), ref)
        self.assertEqual(main.get(ref), b'{"synthetic":true}')
        other_token, _ = self.grant(scope=scope)
        other_operator = ScopedArchive(self.service, other_token, scope)
        with self.assertRaisesRegex(ResearchError, "research_revision_conflict"):
            other_operator.put(b"conflicting", key="version-one")
        stranger = ScopedArchive(self.service, *self.grant())
        with self.assertRaisesRegex(ResearchError, "research_record_not_found"):
            stranger.get(ref)
        with self.assertRaises(ResearchError):
            ScopedArchive(self.service, token, stranger.scope)
        for args in (
            ("restaurant", "restaurant", "operator"),
            ("control", "locked_test", "custodian"),
        ):
            with self.assertRaises(ResearchError):
                ScopedArchive(self.service, *self.grant(*args))

        ordinary_bytes = b"ordinary product-path artifact"
        from base64 import b64encode

        command = {
            "kind": "manifest",
            "media_type": "application/json",
            "sha256": sha256(ordinary_bytes).hexdigest(),
            "content_b64": b64encode(ordinary_bytes).decode("ascii"),
        }
        row = self.service.write(
            token,
            scope,
            "ordinary-upload",
            "fixture",
            command,
            lambda records: records.upload(command),
        )
        with self.assertRaisesRegex(ResearchError, "research_record_not_found"):
            main.get(ArtifactRef(row["id"], row["sha256"]))
        (self.settings.root / "blobs" / ref.identifier).write_bytes(b"corrupted")
        with self.assertRaisesRegex(ResearchError, "artifact_unavailable"):
            main.get(ref)

    def test_registry_bindings_are_scope_local_and_separate_from_generic_keys(self):
        main = ScopedArchive(self.service, *self.grant())
        token, _ = self.grant(scope=main.scope)
        other_operator = ScopedArchive(self.service, token, main.scope)
        stranger = ScopedArchive(self.service, *self.grant())
        key = "attempt-synthetic-test"
        body = b'{"synthetic":true}'
        raw = main.put(body, key=key)
        self.assertIsNone(main.resolve(key))
        canonical_pin = main.bind(key, body)
        self.assertEqual(raw.sha256, canonical_pin.sha256)
        self.assertNotEqual(raw, canonical_pin)
        self.assertEqual(other_operator.resolve(key), canonical_pin)
        with self.assertRaisesRegex(ResearchError, "research_revision_conflict"):
            other_operator.bind(key, b'{"synthetic":false}')
        self.assertEqual(other_operator.bind(key, body), canonical_pin)
        self.assertEqual(main.get(canonical_pin), body)
        self.assertIsNone(stranger.resolve(key))

    def test_training_flow_through_canonical_storage(self):
        archive = ScopedArchive(self.service, *self.grant())
        registry = DatasetRegistry(archive)
        entries = tuple(
            fixture_entry(archive, i, Partition.TRAIN if i < 3 else Partition.VALIDATION)
            for i in range(1, 5)
        )
        dataset = registry.register(Manifest(archive.scope, "fixture", 1, entries))
        analysis = save(archive, "analysis", Analysis(dataset, registry.targets(dataset)))
        runner = Runner(archive, IdentityBaseline(), RUNTIME)
        experiment = runner.register(
            Experiment(
                archive.scope,
                "fixture-run",
                dataset,
                analysis,
                Config(17, 20, 0.2, 4, 60, 2**32, 5),
                ALGORITHM,
                "identity-v1",
                *RUNTIME,
            )
        )
        _, interrupted = runner.run(experiment, interrupt_after=7)
        pin, attempt = runner.run(experiment, resume=interrupted.checkpoint)
        candidate, report = runner.candidate(experiment, pin)
        self.assertEqual((attempt.status, report.evidence_status), ("complete", "ready_for_review"))
        self.assertTrue(archive.get(candidate))
