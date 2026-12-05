"""Regression coverage for the custody, codec evidence and checksum bootstrap gates."""

import base64
import json
import unittest
from dataclasses import asdict, replace
from datetime import UTC, datetime
from hashlib import md5, sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock, patch

import test_stage14_external_hardening as fixtures

from ai.contracts.core import ArtifactRef
from ai.contracts.evidence import DatasetPartition, DatasetPin
from backend.external_authority import CustodyRule
from backend.external_codec import TOOL_APPROVAL, ToolPolicy
from backend.external_codec_evidence import LEDGER, DecoderEvidence, Execution, Ledger
from backend.external_dataset_cli import envelope
from backend.external_quarantine import PLAN, Plan, PublisherObject, _crc32c, _transfer, bootstrap
from backend.external_registry import use_dataset_pin
from training.external_native import CONVERSION, Conversion, DecoderIdentity, FramePin
from training.records import ResearchError


def checksum(data):
    return base64.b64encode(data).decode("ascii")


def file_input(data):
    return PublisherObject(
        "rgb",
        "234",
        len(data),
        '"test-entity"',
        checksum(md5(data, usedforsecurity=False).digest()),
        checksum((_crc32c(data) ^ 0xFFFFFFFF).to_bytes(4, "big")),
    )


class Transfer(BytesIO):
    def __init__(self, obj, data, generation=None):
        super().__init__(data)
        self.headers = fixtures.FakeResponse(
            b"",
            200,
            [
                ("ETag", obj.data_etag),
                ("x-goog-generation", generation or obj.generation),
                ("Content-Length", str(obj.size_bytes)),
            ],
        ).headers
        self.status = 200
        self.url = obj.url("dish_1234567890")

    def geturl(self):
        return self.url


class BootstrapTests(unittest.TestCase):
    def test_crc32c_known_vector(self):
        self.assertEqual(_crc32c(b"123456789") ^ 0xFFFFFFFF, 0xE3069283)

    def test_bootstrap_no_plan_no_destination_no_network(self):
        with TemporaryDirectory() as workspace:
            root = Path(workspace) / "quarantine"
            with patch("backend.external_quarantine.build_opener") as open_network:
                with self.assertRaisesRegex(ResearchError, "external_untrusted_bootstrap_plan"):
                    bootstrap(Mock(), "", "", b"{}", "0" * 64, root, fixtures.RUNTIME, lambda: None)
            self.assertFalse(root.exists())
            open_network.assert_not_called()

    def test_review_only_catalogue_cannot_be_acquisition_authority(self):
        for name in ("NUTRITION5K-PILOT-SELECTION.json", "FOODKIT-PILOT-SELECTION.json"):
            from training.records import decode

            p = Path(__file__).resolve().parents[1] / "docs/05-datasets/stage-14" / name
            raw = p.read_bytes()
            self.assertIsNone(json.loads(raw)["authorized_operation"])
            with self.assertRaisesRegex(ResearchError, "invalid_research_envelope"):
                decode(raw, PLAN, Plan)

    def test_validates_both_publisher_checksums_before_returning_local_sha(self):
        data = b"authored checksum bootstrap bytes"
        obj = file_input(data)
        with TemporaryDirectory() as workspace:
            root = Path(workspace)
            transport = Mock()
            transport.open.return_value = Transfer(obj, data)
            receipt = _transfer(root, "dish_1234567890", obj, transport, monotonic() + 5)
            self.assertEqual(receipt.local_sha256, sha256(data).hexdigest())
            self.assertEqual(transport.open.call_args.args[0].get_header("If-match"), obj.data_etag)
            self.assertEqual((root / "dish_1234567890-rgb.quarantine").read_bytes(), data)

    def test_entity_mismatch_creates_no_file_and_checksum_failure_stays_quarantined(self):
        original = b"abc"
        obj = file_input(original)
        with TemporaryDirectory() as workspace:
            root = Path(workspace)
            transport = Mock()
            transport.open.return_value = Transfer(obj, original, generation="345")
            with self.assertRaisesRegex(ResearchError, "external_bootstrap_publisher_response"):
                _transfer(root, "dish_1234567890", obj, transport, monotonic() + 5)
            self.assertFalse(list(root.iterdir()))
            transport.open.return_value = Transfer(obj, b"xbc")
            with self.assertRaisesRegex(ResearchError, "external_bootstrap_publisher_integrity"):
                _transfer(root, "dish_1234567890", obj, transport, monotonic() + 5)
            self.assertEqual((root / "dish_1234567890-rgb.quarantine").read_bytes(), b"xbc")


class CustodyTests(unittest.TestCase):
    def setUp(self):
        fixtures.NativeAuthorityTests.setUp(self)

    @patch("backend.external_authority.now", return_value=fixtures.START)
    def test_active_audit_grant_does_not_issue_development_pin(self, _clock):
        active = fixtures.NativeAuthorityTests.accept(self)
        self.assertIn("dataset_pin", active)
        rule = CustodyRule(self.grant.trusted_digest, False, ("audit", "retain"))
        policy = fixtures.current_policy(self.native, (rule,))
        report = fixtures.NativeAuthorityTests.read(self, policy)
        self.assertEqual(report["authorization"]["status"], "active")
        self.assertFalse(report["authorization"]["development_allowed"])
        self.assertNotIn("dataset_pin", report)

    @patch("backend.external_authority.now", return_value=fixtures.START)
    def test_test_only_pin_is_unusable_in_publisher_development(self, _clock):
        row = fixtures.NativeAuthorityTests.accept(self)
        ref = ArtifactRef(**row["dataset_pin"]["manifest"])
        called = Mock()
        with self.assertRaisesRegex(ResearchError, "external_development_partition_required"):
            use_dataset_pin(
                self.service,
                self.token,
                self.scope,
                DatasetPin(ref, DatasetPartition.SYNTHETIC_FIXTURE),
                custody=self.grant.custody,
                action=called,
            )
        with self.assertRaisesRegex(ResearchError, "external_development_profile"):
            use_dataset_pin(
                self.service,
                self.token,
                self.scope,
                DatasetPin(ref, DatasetPartition.DEVELOPMENT),
                custody=self.grant.custody,
                action=called,
            )
        called.assert_not_called()


class DecoderEvidenceTests(unittest.TestCase):
    def test_exact_conversion_execution_and_source_rights_must_match(self):
        original = sha256(b"authored input").hexdigest()
        identity = DecoderIdentity("1" * 64, "2" * 64, "test-version")
        rights = "3" * 64
        policy = ToolPolicy(
            identity.version,
            "4" * 64,
            identity.ffmpeg_sha256,
            identity.ffprobe_sha256,
            "source_authorized_decode",
            rights,
            (original,),
        )
        policy_raw = envelope(TOOL_APPROVAL, asdict(policy))
        tool = sha256(policy_raw).hexdigest()
        subset = SimpleNamespace(decoder_policy_sha256=tool, decoder=identity)
        conversion = Conversion(
            original,
            tool,
            identity.ffmpeg_sha256,
            identity.ffprobe_sha256,
            identity.version,
            "jpeg-rgb8-v1",
            10,
            8,
            1,
            "bt601-full",
            (FramePin(0, "5" * 64),),
        )
        raw = envelope(CONVERSION, asdict(conversion))
        pin = sha256(raw).hexdigest()
        stamp = datetime(2026, 1, 1, tzinfo=UTC).isoformat()
        row = Execution(
            original, pin, tool, fixtures.RUNTIME, stamp, "test-only", 0.2, 1024, 0.1, 251
        )

        def evidence(record):
            ledger = envelope(LEDGER, asdict(Ledger((record,))))
            return DecoderEvidence(policy_raw, ledger, sha256(ledger).hexdigest())

        accepted = evidence(row)
        accepted.verify(subset, (raw,), rights)
        with self.assertRaisesRegex(ResearchError, "external_decoder_evidence_scope"):
            accepted.verify(subset, (raw,), "9" * 64)
        with self.assertRaisesRegex(ResearchError, "external_decoder_execution_missing"):
            evidence(replace(row, conversion_sha256="8" * 64)).verify(subset, (raw,), rights)
        with self.assertRaisesRegex(ResearchError, "external_decoder_execution_correspondence"):
            evidence(replace(row, original_sha256="7" * 64)).verify(subset, (raw,), rights)
        with self.assertRaisesRegex(ResearchError, "external_untrusted_decoder_evidence"):
            replace(accepted, trusted_ledger_sha256="6" * 64).verify(subset, (raw,), rights)
