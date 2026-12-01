"""Measure, decision, export and per-image evidence contract fixtures."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

from stage04_fixtures import SESSION, UNKNOWN, artifact, estimated, event, spatial, update

from ai.contracts.capture import CaptureDisposition
from ai.contracts.core import V1, Availability, ContractError, Envelope, Evidence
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


def metric():
    state = update(preview=True).after
    source = ScaleSource(
        ScaleSourceKind.KNOWN_REFERENCE, estimated(0.1), artifact("measured-marker")
    )
    return MetricAssessment(
        state,
        MetricStatus.VERIFIED,
        (source,),
        estimated(0.1),
        estimated(0.7),
        estimated(artifact("agreement")),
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
    def test_synthetic_handoff_through_all_engine_boundaries(self):
        config = ConfigPin("fixture", 1, artifact("configuration"))

        def invoke(spec, payload, reply=None):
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

        screen = invoke(CAPTURE, event())
        observations = invoke(SPATIAL, SpatialInput(screen, SESSION), spatial())
        transition = update(preview=True)
        state = invoke(
            RECONSTRUCTION, ReconstructionInput(observations, transition.before), transition
        )
        assessed = metric()
        scale = invoke(METRIC, MetricInput(state, assessed.sources), assessed)
        confidence = ConfidenceDimensions(*(UNKNOWN for _ in range(7)))
        report = QualityReport(state.after, confidence, UNKNOWN, (), UNKNOWN, UNKNOWN, UNKNOWN)
        quality = invoke(QUALITY, QualityInput(state, scale), report)

        action = ActionOption(
            Action.STOP_COMPLETE, "Fixture preview eligible", UNKNOWN, (artifact("complete"),)
        )
        stop = DecisionOutput(state.assessment, artifact("policy"), action, (), ())
        decision = invoke(DECISION, DecisionInput(state.assessment, scale, quality, ()), stop)
        self.assertEqual(decision.selected.action, Action.STOP_COMPLETE)
        rejected = replace(state.assessment, disposition=CaptureDisposition.REJECTED)
        with self.assertRaises(EngineExecutionError):
            invoke(
                DECISION, DecisionInput(rejected, None, None, ()), replace(stop, capture=rejected)
            )

        completion = FinalizationInput(scale, quality, decision.selected.evidence[0])
        mesh_ref = MeshManifest(completion, artifact("mesh"), (), artifact("regions"), UNKNOWN)
        mesh = invoke(FINALIZATION, completion, mesh_ref)
        web_asset = ARAsset(
            ARTarget.WEB_3D, ExportFormat.GLB, artifact("glb"), artifact("axes"), UNKNOWN
        )
        exported = invoke(AR, mesh, ARManifest(mesh, (web_asset,), ()))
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

    def test_observed_regions_reference_existing_view_evidence(self):
        confidence = ConfidenceDimensions(*(UNKNOWN for _ in range(7)))
        known = RegionEvidence("region-1", RegionSupport.OBSERVED, ("image-1",), "visible")
        quality = QualityReport(
            update(preview=True).after, confidence, UNKNOWN, (known,), UNKNOWN, UNKNOWN, UNKNOWN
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

    def test_ar_evidence_is_version_bound_to_device_asset_and_metric_source(self):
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
        self.assertFalse(package.has_true_scale_evidence(ARTarget.IOS_QUICK_LOOK, "fixture device"))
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
        checked = replace(package, device_checks=(check,))
        self.assertTrue(checked.has_true_scale_evidence(ARTarget.IOS_QUICK_LOOK, "fixture device"))
        failed = replace(checked, device_checks=(replace(check, passed=False),))
        self.assertFalse(failed.has_true_scale_evidence(ARTarget.IOS_QUICK_LOOK, "fixture device"))
        self.assertFalse(checked.has_true_scale_evidence(ARTarget.IOS_QUICK_LOOK, "other device"))
        with self.assertRaises(ContractError):
            replace(checked, device_checks=(replace(check, asset=web.asset),))
        with self.assertRaises(ContractError):
            replace(checked, assets=(ios,))
        with self.assertRaises(ContractError):
            replace(ios, format=ExportFormat.GLB)
