"""Synthetic adapter substitution, compatibility and error propagation tests."""

import unittest
from dataclasses import replace
from unittest.mock import Mock

from stage04_fixtures import SESSION, artifact, estimated, event

from ai.contracts.capture import CaptureDisposition, CaptureScreen
from ai.contracts.core import V1, CompatibilityError, ContractError, ContractVersion, Envelope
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
    AdapterFault,
    EngineContext,
    EngineExecutionError,
    execute,
)
from ai.registry import ComputeDevice, ConfigPin, EngineId, ModelKey, ModelRegistry, RegistryEntry
from ai.synthetic import SyntheticCaptureAdapter


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.adapter = SyntheticCaptureAdapter(
            "fixture-allow", artifact("implementation-allow"), True
        )
        self.model = ModelKey("capture", "1")
        self.entry = RegistryEntry(
            self.model,
            EngineId.CAPTURE,
            self.adapter.adapter_id,
            V1,
            self.adapter.implementation,
            artifact("card"),
            artifact("terms"),
            (ComputeDevice.CPU,),
        )
        pin = ConfigPin("fixture", 1, artifact("config"))
        self.context = EngineContext("job-1", self.model, pin, ComputeDevice.CPU)
        self.request = Envelope(CAPTURE.input_schema, V1, event())

    def run_adapter(self, *, adapter=None, context=None, request=None, registry=None):
        return execute(
            CAPTURE,
            request or self.request,
            adapter or self.adapter,
            context or self.context,
            registry or ModelRegistry((self.entry,)),
        )

    def compatible_mock(self):
        return Mock(
            wraps=self.adapter,
            engine=self.adapter.engine,
            adapter_id=self.adapter.adapter_id,
            contract_version=self.adapter.contract_version,
            implementation=self.adapter.implementation,
        )

    def test_eight_independently_versioned_schema_pairs(self):
        specs = (CAPTURE, SPATIAL, RECONSTRUCTION, METRIC, QUALITY, DECISION, FINALIZATION, AR)
        self.assertEqual({spec.engine for spec in specs}, set(EngineId))
        names = {name for spec in specs for name in (spec.input_schema, spec.output_schema)}
        self.assertEqual(len(names), 16)
        self.assertTrue(all(spec.version == V1 for spec in specs))

    def test_replacing_adapter_preserves_schema_and_lineage(self):
        accepted = self.run_adapter()
        deny = SyntheticCaptureAdapter("fixture-deny", artifact("implementation-deny"), False)
        alternate_key = ModelKey("capture", "2")
        alternate = replace(
            self.entry,
            key=alternate_key,
            adapter_id=deny.adapter_id,
            implementation=deny.implementation,
        )
        rejected = self.run_adapter(
            adapter=deny,
            context=replace(self.context, model=alternate_key),
            registry=ModelRegistry((self.entry, alternate)),
        )
        self.assertEqual((accepted.schema, accepted.version), (rejected.schema, rejected.version))
        self.assertEqual(accepted.payload.assessment.event, self.request.payload)
        self.assertEqual(rejected.payload.assessment.event, self.request.payload)
        self.assertIs(accepted.payload.assessment.disposition, CaptureDisposition.ACCEPTED)
        self.assertFalse(accepted.payload.assessment.accepted_for_reconstruction)
        self.assertIs(rejected.payload.assessment.disposition, CaptureDisposition.REJECTED)
        SpatialInput(accepted.payload, SESSION)
        with self.assertRaises(ContractError):
            SpatialInput(rejected.payload, SESSION)

    def test_wrong_schema_version_type_and_model_are_rejected_before_invocation(self):
        process = Mock(spec=SyntheticCaptureAdapter, wraps=self.adapter)
        for request in (
            replace(self.request, schema="e02.input"),
            replace(self.request, version=ContractVersion(1, 1)),
            replace(self.request, version=ContractVersion(2, 0)),
            replace(self.request, payload="wrong"),
        ):
            with self.subTest(request=request), self.assertRaises(CompatibilityError):
                self.run_adapter(adapter=process, request=request)
        process.process.assert_not_called()
        with self.assertRaises(CompatibilityError):
            self.run_adapter(
                context=replace(self.context, model=ModelKey("capture", "unregistered"))
            )
        with self.assertRaises(CompatibilityError):
            self.run_adapter(context=replace(self.context, device=ComputeDevice.GPU))
        with self.assertRaises(CompatibilityError):
            self.run_adapter(adapter=replace(self.adapter, contract_version=ContractVersion(1, 1)))
        with self.assertRaises(CompatibilityError):
            self.run_adapter(
                adapter=replace(self.adapter, implementation=artifact("different-code"))
            )
        with self.assertRaises(ContractError):
            ModelRegistry((self.entry, self.entry))

    def test_adapter_failure_preserves_cause_and_retry_signal(self):
        process = self.compatible_mock()
        transient = AdapterFault("device_unavailable", retryable=True)
        process.process.side_effect = transient
        with self.assertRaises(EngineExecutionError) as failure:
            self.run_adapter(adapter=process)
        self.assertIs(failure.exception.__cause__, transient)
        self.assertTrue(failure.exception.retryable)
        self.assertEqual(failure.exception.code, "device_unavailable")
        self.assertEqual(failure.exception.job_id, "job-1")
        self.assertIs(failure.exception.engine, EngineId.CAPTURE)

    def test_unexpected_failure_and_foreign_response_cannot_publish(self):
        process = self.compatible_mock()
        unexpected = RuntimeError("private underlying error")
        process.process.side_effect = unexpected
        with self.assertRaises(EngineExecutionError) as failure:
            self.run_adapter(adapter=process)
        self.assertIs(failure.exception.__cause__, unexpected)
        self.assertFalse(failure.exception.retryable)
        self.assertNotIn("private underlying error", str(failure.exception))

        other = replace(event(), image_id="other-image")
        process.process.side_effect = None
        process.process.return_value = self.adapter.process(other, self.context)
        with self.assertRaises(EngineExecutionError) as failure:
            self.run_adapter(adapter=process)
        self.assertEqual(failure.exception.code, "invalid_adapter_output")

    def test_nested_request_types_are_checked_before_the_adapter_runs(self):
        adapter = self.compatible_mock()
        request = replace(self.request, payload=replace(event(), original="untyped reference"))
        with self.assertRaises(CompatibilityError) as failure:
            self.run_adapter(adapter=adapter, request=request)
        self.assertIsInstance(failure.exception.__cause__, ContractError)
        self.assertIn("CaptureEvent.original", str(failure.exception.__cause__))
        adapter.process.assert_not_called()

    def test_malformed_output_is_classified_and_preserves_diagnostic_cause(self):
        process = self.compatible_mock()
        screen = self.adapter.process(event(), self.context)
        for malformed, field in (
            ("wrong envelope payload", "CaptureScreen"),
            (object.__new__(CaptureScreen), "CaptureScreen.assessment"),
            (
                replace(screen, admission_checks=estimated("untyped artifact")),
                "admission_checks.value",
            ),
        ):
            with self.subTest(field=field), self.assertRaises(EngineExecutionError) as failure:
                process.process.return_value = malformed
                self.run_adapter(adapter=process)
            self.assertEqual(failure.exception.code, "invalid_adapter_output")
            self.assertFalse(failure.exception.retryable)
            self.assertIsInstance(failure.exception.__cause__, ContractError)
            self.assertIn(field, str(failure.exception.__cause__))
        valid = replace(screen, preprocessed=estimated(artifact("processed"), artifact("source")))
        process.process.return_value = valid
        self.assertEqual(self.run_adapter(adapter=process).payload, valid)

    def test_output_relationship_validation_errors_are_classified(self):
        process = self.compatible_mock()
        cause = TypeError("internal relation detail")
        contract = replace(CAPTURE, related=Mock(side_effect=cause))
        with self.assertRaises(EngineExecutionError) as failure:
            execute(contract, self.request, process, self.context, ModelRegistry((self.entry,)))
        self.assertEqual(failure.exception.code, "invalid_adapter_output")
        self.assertFalse(failure.exception.retryable)
        self.assertIs(failure.exception.__cause__, cause)
        self.assertNotIn("internal relation detail", str(failure.exception))

    def test_contract_errors_while_building_output_are_classified(self):
        process = self.compatible_mock()
        failure_cause = ContractError("internal coordinate details")
        process.process.side_effect = failure_cause
        with self.assertRaises(EngineExecutionError) as failure:
            self.run_adapter(adapter=process)
        self.assertEqual(failure.exception.code, "invalid_adapter_output")
        self.assertFalse(failure.exception.retryable)
        self.assertIs(failure.exception.__cause__, failure_cause)
        self.assertNotIn("internal coordinate details", str(failure.exception))
