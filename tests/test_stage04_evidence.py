"""Measure, decision, export and per-image evidence contract fixtures."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

from stage04_fixtures import SESSION, UNKNOWN, artifact, estimated, event, spatial, update

from ai.contracts.capture import CaptureDisposition
from ai.contracts.core import V1, Availability, ContractError, Envelope, Evidence, Knowledge
from ai.contracts.decision import (
    Action,
    ActionOption,
    DecisionInput,
    DecisionOutput,
    RankedView,
    ViewObjectives,
)
from ai.contracts.delivery import (
    ARAsset,
    ARManifest,
    ARTarget,
    DeviceCheck,
    DeviceCheckApproval,
    ExportFormat,
    FinalizationInput,
    MeshManifest,
)
from ai.contracts.evidence import (
    IMAGE_EVIDENCE_SCHEMA,
    DatasetPartition,
    DatasetPin,
    ImageEvidence,
    ImageOutcome,
    RunLineage,
)
from ai.contracts.reconstruction import (
    ConfidenceDimensions,
    MetricAssessment,
    MetricInput,
    MetricStatus,
    PhysicalScaleReference,
    QualityInput,
    QualityReport,
    ReconstructionInput,
    RegionEvidence,
    RegionSupport,
    ScaleSource,
    ScaleSourceKind,
)
from ai.contracts.spatial import SpatialInput
from ai.engine import (
    AR,
    CAPTURE,
    DECISION,
    FINALIZATION,
    METRIC,
    QUALITY,
    RECONSTRUCTION,
    SPATIAL,
    EngineContext,
    EngineExecutionError,
    execute,
)
from ai.registry import ComputeDevice, ConfigPin, ModelKey, ModelRegistry, RegistryEntry
from ai.synthetic import SyntheticCaptureAdapter

UNAVAILABLE = Evidence.unavailable("Synthetic fixture has no artifact for this stage")


def metric(reference=None):
    state = update(sequence=2, preview=True).after
    if reference is None:
        reference = PhysicalScaleReference(
            ScaleSourceKind.KNOWN_REFERENCE, artifact("measured-marker")
        )
    source = ScaleSource(reference.kind, estimated(0.1, reference.artifact), reference)
    return MetricAssessment(
        state,
        MetricStatus.VERIFIED,
        (source,),
        estimated(0.1, reference.artifact),
        estimated(0.7),
        estimated(artifact("agreement"), reference.artifact),
        estimated((0.12, 0.1, 0.03)),
        UNKNOWN,
    )


def evidence():
    transition = update()
    lineage = RunLineage(
        "job-1",
        1,
        "synthetic-version",
        artifact("env"),
        ConfigPin("development", 1, artifact("config")),
        (),
        Evidence.available(DatasetPin(artifact("dataset"), DatasetPartition.SYNTHETIC_FIXTURE)),
        Evidence.available("experiment"),
    )
    return ImageEvidence(
        assessment=transition.assessment,
        lineage=lineage,
        outcome=ImageOutcome.COLLECTED,
        outcome_reason="Gathering consistent views",
        screening_checks=UNAVAILABLE,
        preprocessed=UNAVAILABLE,
        masks=UNAVAILABLE,
        spatial=Evidence.available(spatial().observation.value),
        angle_deg=UNKNOWN,
        before=Evidence.available(transition.before),
        after=Evidence.available(transition.after),
        metric=UNAVAILABLE,
        quality=UNAVAILABLE,
        material=UNAVAILABLE,
        decision=UNAVAILABLE,
        resources=UNAVAILABLE,
    )


class EvidenceTests(unittest.TestCase):
    def invoke(self, spec, payload, reply=None):
        config = ConfigPin("fixture", 1, artifact("configuration"))
        implementation = artifact(f"fixture-{spec.engine}")
        if spec is CAPTURE:
            adapter = SyntheticCaptureAdapter("fixture", implementation, True)
        else:
            adapter = Mock(
                adapter_id="fixture",
                engine=spec.engine,
                contract_version=V1,
                implementation=implementation,
            )
            adapter.process.return_value = reply
        key = ModelKey(f"fixture-{spec.engine}", "1")
        entry = RegistryEntry(
            key,
            spec.engine,
            "fixture",
            V1,
            implementation,
            artifact("card"),
            artifact("terms"),
            (ComputeDevice.CPU,),
        )
        context = EngineContext(f"job-{spec.engine}", key, config, ComputeDevice.CPU)
        result = execute(
            spec,
            Envelope(spec.input_schema, V1, payload),
            adapter,
            context,
            ModelRegistry((entry,)),
        )
        return result.expect(spec.output_schema, V1, spec.output_type)

    def test_synthetic_handoff_through_all_engine_boundaries(self):
        first = update()
        screen = self.invoke(CAPTURE, event())
        first_view = self.invoke(SPATIAL, SpatialInput(screen, SESSION), spatial())
        collected = self.invoke(
            RECONSTRUCTION, ReconstructionInput(first_view, first.before), first
        )
        self.assertIs(collected.after.phase, first.after.phase)

        transition = update(sequence=2, preview=True)
        screen = self.invoke(CAPTURE, event(2))
        observations = self.invoke(
            SPATIAL, SpatialInput(screen, SESSION, (first_view,)), spatial(2)
        )
        state = self.invoke(
            RECONSTRUCTION, ReconstructionInput(observations, collected.after), transition
        )
        assessed = metric()
        scale = self.invoke(
            METRIC, MetricInput(state, (assessed.sources[0].independent_reference,)), assessed
        )
        confidence = ConfidenceDimensions(*(UNKNOWN for _ in range(7)))
        report = QualityReport(state.after, confidence, UNKNOWN, (), UNKNOWN, UNKNOWN, UNKNOWN)
        quality = self.invoke(QUALITY, QualityInput(state, scale), report)

        action = ActionOption(
            Action.STOP_COMPLETE, "Fixture preview eligible", UNKNOWN, (artifact("complete"),)
        )
        stop = DecisionOutput(state.assessment, artifact("policy"), action, (), ())
        decision = self.invoke(DECISION, DecisionInput(state.assessment, scale, quality, ()), stop)
        self.assertEqual(decision.selected.action, Action.STOP_COMPLETE)
        rejected = replace(state.assessment, disposition=CaptureDisposition.REJECTED)
        with self.assertRaises(EngineExecutionError):
            self.invoke(
                DECISION, DecisionInput(rejected, None, None, ()), replace(stop, capture=rejected)
            )

        completion = FinalizationInput(scale, quality, decision.selected.evidence[0])
        mesh_ref = MeshManifest(completion, artifact("mesh"), (), artifact("regions"), UNKNOWN)
        mesh = self.invoke(FINALIZATION, completion, mesh_ref)
        web_asset = ARAsset(
            ARTarget.WEB_3D, ExportFormat.GLB, artifact("glb"), artifact("axes"), UNKNOWN
        )
        exported = self.invoke(AR, mesh, ARManifest(mesh, (web_asset,), ()))
        self.assertEqual(exported.mesh.source.metric.state, transition.after)
        self.assertFalse(exported.has_true_scale_evidence(ARTarget.WEB_XR, "unvalidated"))

    def test_unavailable_evidence_requires_reason(self):
        for availability in (
            Availability.UNAVAILABLE,
            Availability.FAILED,
            Availability.NOT_APPLICABLE,
        ):
            with self.subTest(availability=availability), self.assertRaises(ContractError):
                Evidence(availability, None)
        with self.assertRaises(ContractError):
            Evidence(Availability.AVAILABLE, None)
        self.assertIsNone(UNAVAILABLE.value)

    def test_collecting_evidence_keeps_required_before_after_and_spatial_records(self):
        record = evidence()
        self.assertEqual(record.after.value.accepted_image_ids, ("image-1",))
        self.assertIs(record.envelope().expect(IMAGE_EVIDENCE_SCHEMA, V1, ImageEvidence), record)
        for fields in (
            {"before": UNAVAILABLE},
            {"after": UNAVAILABLE},
            {"spatial": UNAVAILABLE},
            {"after": Evidence.available(replace(record.after.value, session_id="wrong"))},
        ):
            with self.subTest(fields=fields), self.assertRaises(ContractError):
                replace(record, **fields)

    def test_evidence_envelope_rejects_untyped_nested_values(self):
        record = replace(evidence(), material=Evidence.available(("untyped material",)))
        with self.assertRaisesRegex(ContractError, r"ImageEvidence.material.value\[0\]"):
            record.envelope()

    def test_runner_rechecks_reconstruction_revision_on_a_formed_payload(self):
        reply = update(sequence=2, preview=True)
        request = ReconstructionInput(spatial(2), reply.before)
        object.__setattr__(reply.after, "revision", 5)
        with self.assertRaises(EngineExecutionError) as error:
            self.invoke(RECONSTRUCTION, request, reply)
        self.assertEqual(error.exception.code, "invalid_adapter_output")
        self.assertIsInstance(error.exception.__cause__, ContractError)
        self.assertIn("revision", str(error.exception.__cause__))

    def test_rejected_and_failed_evidence_never_advance_committed_revision(self):
        record = evidence()
        rejected = replace(record.assessment, disposition=CaptureDisposition.REJECTED)
        rejected_record = replace(
            record,
            assessment=rejected,
            outcome=ImageOutcome.REJECTED,
            after=record.before,
            spatial=UNAVAILABLE,
        )
        self.assertEqual(rejected_record.before, rejected_record.after)
        with self.assertRaises(ContractError):
            replace(record, assessment=rejected, outcome=ImageOutcome.REJECTED)
        with self.assertRaises(ContractError):
            replace(record, outcome=ImageOutcome.FAILED)
        failed = replace(record, outcome=ImageOutcome.FAILED, after=record.before)
        self.assertEqual(failed.before, failed.after)

    def test_metric_verification_requires_independent_reference_and_consistency(self):
        assessment = metric()
        self.assertIs(assessment.status, MetricStatus.VERIFIED)
        learned = ScaleSource(ScaleSourceKind.LEARNED, estimated(0.1))
        with self.assertRaises(ContractError):
            replace(assessment, sources=(learned,))
        with self.assertRaises(ContractError):
            replace(assessment, consistency=UNKNOWN)
        with self.assertRaises(ContractError):
            replace(assessment, dimensions_m=estimated((0.12, -0.1, 0.03)))
        with self.assertRaises(ContractError):
            replace(assessment, confidence=estimated(1.01))
        with self.assertRaises(ContractError):
            replace(learned, independent_reference=artifact("same-model-output"))

    def test_metric_rejects_unsupplied_reference_and_substituted_kind_or_digest(self):
        transition = update(sequence=2, preview=True)
        assessment = metric()
        reference = assessment.sources[0].independent_reference
        changed_digest = replace(reference.artifact, sha256=artifact("different bytes").sha256)
        for supplied in (
            (),
            (replace(reference, artifact=changed_digest),),
            (replace(reference, kind=ScaleSourceKind.CALIBRATED_DEPTH),),
            (replace(reference, artifact=artifact("unrelated measurement")),),
        ):
            with self.subTest(supplied=supplied), self.assertRaises(EngineExecutionError) as error:
                self.invoke(METRIC, MetricInput(transition, supplied), assessment)
            self.assertEqual(error.exception.code, "invalid_adapter_output")
            self.assertFalse(error.exception.retryable)
        request = MetricInput(transition, (reference,))
        self.assertEqual(self.invoke(METRIC, request, assessment), assessment)
        with self.assertRaisesRegex(ContractError, "separately from estimates"):
            MetricInput(transition, assessment.sources)

    def test_verified_scale_and_consistency_must_use_a_matching_physical_reference(self):
        assessment = metric()
        source = assessment.sources[0]
        anchor = source.independent_reference.artifact
        extra = PhysicalScaleReference(
            ScaleSourceKind.CALIBRATED_DEPTH, artifact("depth measurement")
        )
        extra_source = ScaleSource(extra.kind, estimated(0.11, extra.artifact), extra)
        with self.assertRaisesRegex(ContractError, "cite its reference"):
            replace(source, metres_per_scene_unit=estimated(0.1))
        with self.assertRaisesRegex(ContractError, "same usable physical reference"):
            replace(
                assessment,
                sources=(source, extra_source),
                consistency=estimated(artifact("agreement"), extra.artifact),
            )
        with self.assertRaisesRegex(ContractError, "derived scale"):
            replace(
                source,
                metres_per_scene_unit=replace(estimated(0.1, anchor), knowledge=Knowledge.MEASURED),
            )

    def test_metric_can_derive_a_learned_only_estimate_without_a_physical_reference(self):
        transition = update(sequence=2, preview=True)
        learned = ScaleSource(ScaleSourceKind.LEARNED, estimated(0.1))
        assessment = replace(
            metric(),
            status=MetricStatus.ESTIMATED,
            sources=(learned,),
            metres_per_scene_unit=estimated(0.1),
            consistency=UNKNOWN,
        )
        self.assertEqual(self.invoke(METRIC, MetricInput(transition, ()), assessment), assessment)
        with self.assertRaisesRegex(ContractError, "usable scale source"):
            replace(assessment, metres_per_scene_unit=estimated(0.1, artifact("unrelated")))

    def test_observed_regions_reference_existing_view_evidence(self):
        confidence = ConfidenceDimensions(*(UNKNOWN for _ in range(7)))
        known = RegionEvidence("region-1", RegionSupport.OBSERVED, ("image-1",), "visible")
        quality = QualityReport(
            update(sequence=2, preview=True).after,
            confidence,
            UNKNOWN,
            (known,),
            UNKNOWN,
            UNKNOWN,
            UNKNOWN,
        )
        inferred = replace(known, support=RegionSupport.INFERRED, image_ids=())
        self.assertIs(
            replace(quality, regions=(inferred,)).regions[0].support, RegionSupport.INFERRED
        )
        with self.assertRaises(ContractError):
            replace(known, image_ids=())
        with self.assertRaises(ContractError):
            replace(quality, regions=(replace(known, image_ids=("other-image",)),))

    def test_fa_monbv_requires_complete_objectives_for_known_utility(self):
        objectives = ViewObjectives(
            estimated(1),
            estimated(-0.1),
            estimated(0.1),
            estimated(0),
            estimated(0.5),
            estimated(0.2),
        )
        rank = RankedView("candidate-1", objectives, estimated(1.3))
        selected = ActionOption(
            Action.CAPTURE, "Fixture evidence", UNKNOWN, (artifact("decision"),), "candidate-1"
        )
        alternative = ActionOption(
            Action.CALIBRATE, "Independently check scale", UNKNOWN, (artifact("scale"),)
        )
        decision = DecisionOutput(
            spatial().assessment, artifact("policy"), selected, (alternative,), (rank,)
        )
        self.assertEqual(decision.selected.view_id, rank.candidate_id)
        with self.assertRaises(ContractError):
            replace(rank, objectives=replace(objectives, texture_gain=UNKNOWN))
        with self.assertRaises(ContractError):
            replace(objectives, capture_cost=estimated(-1))
        with self.assertRaises(ContractError):
            replace(decision, ranked_views=())
        abstained = replace(
            rank, objectives=replace(objectives, texture_gain=UNKNOWN), utility=UNKNOWN
        )
        self.assertIsNone(abstained.utility.value)

    def ar_fixture(self):
        assessment = metric()
        confidence = ConfidenceDimensions(*(UNKNOWN for _ in range(7)))
        quality = QualityReport(
            assessment.state, confidence, UNKNOWN, (), UNKNOWN, UNKNOWN, UNKNOWN
        )
        source = FinalizationInput(assessment, quality, artifact("completion"))
        mesh = MeshManifest(
            source, artifact("mesh"), (), artifact("regions"), estimated(artifact("validation"))
        )
        web = ARAsset(
            ARTarget.WEB_3D, ExportFormat.GLB, artifact("glb"), artifact("axis"), estimated(1)
        )
        ios = ARAsset(
            ARTarget.IOS_QUICK_LOOK,
            ExportFormat.USDZ,
            artifact("usdz"),
            artifact("axis"),
            estimated(1),
        )
        package = ARManifest(mesh, (web, ios), ())
        check = DeviceCheck(
            ARTarget.IOS_QUICK_LOOK,
            ios.asset,
            "fixture device",
            0.01,
            0.02,
            0.03,
            artifact("device-criteria"),
            True,
        )
        return package, check

    def approve(self, check):
        return DeviceCheckApproval(check, artifact("fixture independent review"))

    def test_ar_evidence_is_version_bound_to_device_asset_and_metric_source(self):
        package, check = self.ar_fixture()
        web, ios = package.assets
        self.assertFalse(package.has_true_scale_evidence(check.target, check.device_profile))
        checked = replace(package, device_checks=(check,))
        self.assertFalse(checked.has_true_scale_evidence(check.target, check.device_profile))
        self.assertTrue(
            checked.has_true_scale_evidence(
                check.target, check.device_profile, approvals=(self.approve(check),)
            )
        )
        failed = replace(checked, device_checks=(replace(check, passed=False),))
        self.assertFalse(
            failed.has_true_scale_evidence(
                check.target,
                check.device_profile,
                approvals=(self.approve(failed.device_checks[0]),),
            )
        )
        self.assertFalse(
            checked.has_true_scale_evidence(
                check.target, "other device", approvals=(self.approve(check),)
            )
        )
        self.assertFalse(
            checked.has_true_scale_evidence(
                check.target,
                check.device_profile,
                approvals=(
                    self.approve(
                        replace(check, acceptance_evidence=artifact("different protocol result"))
                    ),
                ),
            )
        )
        with self.assertRaises(ContractError):
            replace(checked, device_checks=(replace(check, asset=web.asset),))
        with self.assertRaises(ContractError):
            replace(checked, assets=(ios,))
        with self.assertRaises(ContractError):
            replace(ios, format=ExportFormat.GLB)
        with self.assertRaises(ContractError):
            checked.has_true_scale_evidence(check.target, check.device_profile, approvals=(check,))
        with self.assertRaisesRegex(ContractError, "separate review record"):
            DeviceCheckApproval(check, check.acceptance_evidence)

    def test_ar_rejects_identical_and_conflicting_records_for_one_device_key(self):
        package, check = self.ar_fixture()
        failure = replace(check, passed=False, acceptance_evidence=artifact("failed run"))
        single = replace(package, device_checks=(check,))
        for records in ((check, check), (check, failure), (failure, check)):
            with (
                self.subTest(records=records),
                self.assertRaisesRegex(ContractError, "repeated device check"),
            ):
                replace(package, device_checks=records)
            with self.assertRaisesRegex(ContractError, "repeated device check"):
                single.has_true_scale_evidence(
                    check.target,
                    check.device_profile,
                    approvals=tuple(self.approve(record) for record in records),
                )
        with self.assertRaisesRegex(ContractError, "canonical"):
            replace(check, device_profile=f" {check.device_profile}")
        other_profile = replace(check, device_profile="other fixture device", passed=False)
        two_profiles = replace(package, device_checks=(check, other_profile))
        self.assertTrue(
            two_profiles.has_true_scale_evidence(
                check.target,
                check.device_profile,
                approvals=(self.approve(check), self.approve(other_profile)),
            )
        )
