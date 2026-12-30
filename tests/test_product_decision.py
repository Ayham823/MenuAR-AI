"""Synthetic E06 product boundary regressions."""

import time
import unittest
from dataclasses import replace

from stage04_fixtures import UNKNOWN, artifact, spatial, update
from test_stage04_evidence import metric

from ai.contracts.capture import CaptureDisposition
from ai.contracts.core import ContractError
from ai.contracts.decision import Action, DecisionInput, ViewCandidate
from ai.contracts.reconstruction import ConfidenceDimensions, QualityReport
from ai.engine import AdapterFault
from backend.capture_decision import MockDecision, decide
from backend.product_decision import automatic_capture, run


class ProductDecisionTests(unittest.TestCase):
    def setUp(self):
        current = update(sequence=2, preview=True)
        quality = QualityReport(
            current.after,
            ConfidenceDimensions(*(UNKNOWN for _ in range(7))),
            UNKNOWN,
            (),
            UNKNOWN,
            UNKNOWN,
            UNKNOWN,
        )
        pose = spatial().observation.value.pose.value
        self.request = DecisionInput(
            current.assessment, metric(), quality, (ViewCandidate("next", pose),)
        )
        self.mock = MockDecision(artifact("checks"), artifact("policy"))

    def test_capture_only_from_candidates(self):
        capture = replace(self.mock, action=Action.CAPTURE, view_id="next")
        result = decide(self.request, capture)
        self.assertEqual(result.selected.view_id, "next")
        self.assertIsNone(result.ranked_views[0].utility.value)
        with self.assertRaises(ContractError):
            decide(self.request, replace(capture, view_id="missing"))

    def test_retake_and_completion(self):
        rejected = replace(self.request.capture, disposition=CaptureDisposition.REJECTED)
        request = DecisionInput(rejected, None, None, ())
        self.assertEqual(decide(request, self.mock).selected.action, Action.RETAKE)
        complete = replace(self.mock, action=Action.STOP_COMPLETE)
        self.assertEqual(decide(self.request, complete).selected.action, Action.STOP_COMPLETE)
        with self.assertRaises(ContractError):
            decide(request, complete)

    def test_rejected_capture_cannot_advance_through_alternative(self):
        rejected = replace(self.request.capture, disposition=CaptureDisposition.REJECTED)
        request = DecisionInput(rejected, None, None, ())
        reply = self.mock(request)
        for action in (Action.CALIBRATE, Action.STOP_COMPLETE):
            other = replace(reply.selected, action=action)
            with self.subTest(action=action), self.assertRaises(ContractError):
                decide(request, lambda _: replace(reply, alternatives=(other,)))

    def test_stale_capture_and_connection_failure(self):
        reply = self.mock(self.request)
        with self.assertRaises(ContractError):
            decide(self.request, lambda _: replace(reply, capture=update().assessment))

        def offline(_):
            raise TimeoutError

        with self.assertRaises(AdapterFault) as failed:
            decide(self.request, offline)
        self.assertTrue(failed.exception.retryable)


class ProviderTests(ProductDecisionTests):
    """A future research provider can fail in any way without stopping a capture."""

    def setUp(self):
        super().setUp()
        self.mock.__class__.name = "mock"

    def provider(self, answer):
        def call(request):
            return answer(request)

        call.name = "research-test"
        return call

    def test_working_provider_is_used_and_recorded(self):
        capture = replace(self.mock, action=Action.CAPTURE, view_id="next")
        result, record = run(self.request, self.mock, self.provider(capture))
        self.assertEqual(result.selected.view_id, "next")
        self.assertEqual((record["provider"], record["failure"]), ("research-test", None))
        self.assertEqual(record["output"]["selected"]["action"], "capture")

    def test_failures_fall_back_to_the_screening(self):
        def late(_):
            time.sleep(0.5)

        def offline(_):
            raise ConnectionError

        def broken(_):
            raise KeyError("x")

        stale = replace(self.mock(self.request), capture=update().assessment)
        for answer, failure in (
            (late, "timeout"),
            (offline, "unavailable"),
            (broken, "provider_error"),
            (lambda _: stale, "invalid_decision"),
        ):
            with self.subTest(failure=failure):
                result, record = run(self.request, self.mock, self.provider(answer), 0.1)
                self.assertEqual(record["failure"], failure)
                self.assertEqual(record["requestedProvider"], "research-test")
                self.assertEqual(record["provider"], "mock")
                self.assertEqual(result, self.mock(self.request))

    def test_automatic_capture_needs_a_measured_position(self):
        target = {"viewpointId": "1"}
        unknown = dict(value=None, knowledge="unknown")
        estimated = dict(value={}, knowledge="estimated")
        for pose in (unknown, estimated):
            self.assertFalse(automatic_capture(pose, "capture", target)["allowed"])
        measured = dict(value={}, knowledge="measured")
        self.assertFalse(automatic_capture(measured, "capture", None)["allowed"])
        self.assertTrue(automatic_capture(measured, "capture", target)["allowed"])
