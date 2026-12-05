"""Test the production trust path in a disposable store with authored bytes and no network."""

import base64
import unittest
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from email.message import Message
from hashlib import md5, sha256
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

from ai.contracts.core import ArtifactRef
from ai.contracts.evidence import DatasetPartition, DatasetPin
from backend.access import Principal, provision
from backend.app import prepare
from backend.backup import create_backup, restore_backup
from backend.database import transaction
from backend.dataset_cli import _service
from backend.external_authority import CUSTODY, CurrentCustody, Custody, CustodyRule, SourceApproval
from backend.external_dataset_cli import _file, _nutrition_assets, envelope
from backend.external_quarantine import (
    ACQUIRED,
    PLAN,
    REVIEW,
    Acquisition,
    BootstrapEvidence,
    Plan,
    Plate,
    PublisherObject,
    Qualification,
    _crc32c,
    bootstrap,
)
from backend.external_registry import inspect, qualify, use_dataset_pin
from backend.services import Service
from backend.settings import Settings
from training.dataset_ingest import RuntimePins
from training.external_dataset import APPROVAL, MANIFEST, Approval, Asset, Delivery
from training.external_native import NATIVE_ADAPTERS, Capture, NativeSubset, PhysicalGroup, View
from training.records import ResearchError, canonical, decode

RUNTIME = RuntimePins("1" * 40, "2" * 64, "3" * 64)


def digest(data):
    return sha256(data).hexdigest()


def publisher_object(role, raw, generation):
    md5_bytes = md5(raw, usedforsecurity=False).digest()
    crc_bytes = (_crc32c(raw) ^ 0xFFFFFFFF).to_bytes(4, "big")
    return PublisherObject(
        role,
        str(generation),
        len(raw),
        f'"{md5_bytes.hex()}"',
        base64.b64encode(md5_bytes).decode("ascii"),
        base64.b64encode(crc_bytes).decode("ascii"),
    )


class AuthoredResponse(BytesIO):
    def __init__(self, url, pin, raw):
        super().__init__(raw)
        self.url = url
        self.status = 200
        self.headers = Message()
        self.headers["x-goog-generation"] = pin.generation
        self.headers["ETag"] = pin.data_etag
        self.headers["Content-Length"] = str(pin.size_bytes)

    def geturl(self):
        return self.url


class BootstrapRoundTripTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.scope = uuid4().hex
        self.operator = uuid4().hex
        self.token = token_urlsafe(32)
        self.settings = Settings(self.root / "store")
        self.service = Service(self.settings, prepare(self.settings))
        with transaction(self.settings.database, write=True) as connection:
            provision(
                connection,
                Principal(self.operator, self.scope, "research", "development", "operator"),
                self.token,
            )
        self.now = datetime.now(UTC).replace(microsecond=0)
        self.expiry = (self.now.date() + timedelta(days=1)).isoformat()
        self.staging = self.root / "reviewed-staging"
        self.staging.mkdir()
        self.quarantine = self.root / "quarantine"
        self.dataset_id = "hermetic-authored-rgbd"
        # Test-only authority and provenance, generated only in this disposable random scope.
        # No grant, publication, credentials, URL response, or metadata comes from a real source.
        self.rights = digest(f"test-only authored chain in {self.scope}".encode())
        self.source = "nutrition5k"
        self.release = "hermetic-pr185-authored-only-v1"
        self.groups = []
        self.deliveries = []
        self.plates = []
        self.objects = {}
        self.metadata = {}
        for i in range(10):
            scan, plate = f"dish_{i:010}", f"authored-plate-{i:02}"
            raw = _nutrition_assets(scan, i % 2)
            self.metadata[scan] = raw["metadata"]
            pins = tuple(
                publisher_object(role, raw[role], 100 + 2 * i + offset)
                for offset, role in enumerate(("depth", "rgb"))
            )
            self.plates.append(Plate(plate, scan, "publisher_train", digest(raw["metadata"]), pins))
            for pin in pins:
                self.objects[pin.url(scan)] = pin, raw[pin.role]
            camera = Capture(
                "overhead",
                scan,
                self.asset(scan, "metadata", raw["metadata"]),
                (
                    View(
                        "overhead",
                        0,
                        digest(raw["rgb"]),
                        (
                            self.asset(scan, "rgb", raw["rgb"]),
                            self.asset(scan, "depth", raw["depth"]),
                        ),
                        None,
                        None,
                    ),
                ),
                (),
            )
            self.groups.append(
                PhysicalGroup(plate, (f"nutrition5k:{scan}",), "publisher_train", (camera,), ())
            )
        self.plan = Plan(
            self.scope,
            self.scope,
            self.operator,
            self.release,
            self.rights,
            self.rights,
            self.rights,
            self.rights,
            self.expiry,
            sum(p.size_bytes for p, _ in self.objects.values()),
            30,
            "nutrition5k_quarantine_sha256_only",
            tuple(self.plates),
        )
        self.manifest = NativeSubset(
            self.scope,
            self.dataset_id,
            1,
            None,
            self.source,
            self.release,
            NATIVE_ADAPTERS[self.source],
            self.scope,
            tuple(self.deliveries),
            tuple(self.groups),
            None,
            None,
        )
        self.plan_bytes = envelope(PLAN, asdict(self.plan))

    def asset(self, scan, role, raw):
        name = f"{scan}-{role}.asset"
        self.deliveries.append(Delivery(_file(name, raw), None, None, ()))
        return Asset(role, name, None)

    def acquire_authored_fixture(self):
        requests = []

        def response(request, *, timeout):
            url = request.get_full_url()
            pin, raw = self.objects[url]
            self.assertEqual(request.get_header("If-match"), pin.data_etag)
            requests.append(url)
            return AuthoredResponse(url, pin, raw)

        transport = Mock()
        transport.open.side_effect = response
        with patch("backend.external_quarantine.build_opener", return_value=transport):
            acquisition = bootstrap(
                self.service,
                self.token,
                self.scope,
                self.plan_bytes,
                digest(self.plan_bytes),
                self.quarantine,
                RUNTIME,
                lambda: None,
            )
        self.assertEqual(requests, list(self.objects))
        self.assertEqual(len(acquisition.objects), 20)
        self.assertEqual(sum(row.bytes for row in acquisition.objects), self.plan.maximum_bytes)
        self.assertEqual(self.canonical_count(), 0)
        self.acquisition_bytes = (self.quarantine / "acquisition.json").read_bytes()
        self.assertEqual(decode(self.acquisition_bytes, ACQUIRED, Acquisition), acquisition)
        for row in acquisition.objects:
            stem = f"{row.scan_id}-{row.role}"
            data = (self.quarantine / f"{stem}.quarantine").read_bytes()
            self.assertEqual(row.local_sha256, digest(data))
            with (self.staging / f"{stem}.asset").open("xb") as fp:
                fp.write(data)
        for scan, row in self.metadata.items():
            with (self.staging / f"{scan}-metadata.asset").open("xb") as fp:
                fp.write(row)

    def canonical_count(self):
        with transaction(self.settings.database) as connection:
            return connection.execute("SELECT count(*) FROM artifacts").fetchone()[0]

    def custody(self, sha, *, withdrawn=False, develop=True):
        operations = ("audit", "develop", "retain", "screen") if develop else ("audit", "retain")
        rule = CustodyRule(sha, withdrawn, operations)
        custody_end = (self.now.date() + timedelta(days=7)).isoformat()
        raw = envelope(CUSTODY, asdict(Custody(self.scope, self.scope, custody_end, (rule,))))
        return CurrentCustody(raw, digest(raw))

    def qualification(self, manifest, *, acquisition_bytes=None, review_changes=None):
        raw = canonical({"schema": MANIFEST, "version": 2, "payload": asdict(manifest)})
        grant = Approval(
            self.scope,
            self.source,
            self.release,
            self.scope,
            digest(raw),
            self.rights,
            self.rights,
            self.rights,
            ("qualify",),
            self.expiry,
            1 << 20,
            1 << 20,
            30,
            30,
            1 << 30,
        )
        approval = envelope(APPROVAL, asdict(grant))
        acquired = self.acquisition_bytes if acquisition_bytes is None else acquisition_bytes
        review = Qualification(
            digest(acquired),
            digest(raw),
            digest(approval),
            datetime.now(UTC).isoformat(),
            uuid4().hex,
            "approved_verified_quarantine_bytes_for_intake",
        )
        if review_changes:
            review = replace(review, **review_changes)
        review_bytes = envelope(REVIEW, asdict(review))
        evidence = BootstrapEvidence(self.plan_bytes, acquired, review_bytes, digest(review_bytes))
        return raw, SourceApproval(
            approval,
            digest(approval),
            custody=self.custody(digest(approval)),
            bootstrap_evidence=evidence,
        )

    def publish(self, raw, grant):
        return qualify(
            self.service,
            self.token,
            self.scope,
            raw,
            self.staging,
            RUNTIME,
            lambda: None,
            approval=grant,
        )

    def test_real_entry_points_round_trip_and_cached_pin_reauthorization(self):
        self.acquire_authored_fixture()
        raw, grant = self.qualification(self.manifest)
        admitted = self.publish(raw, grant)
        self.assertEqual(self.publish(raw, grant), admitted)
        self.assertEqual(admitted["statistics"]["groups"], 10)
        self.assertEqual(admitted["statistics"]["portable_assets"], 30)
        self.assertEqual(admitted["training_or_rdls_targets"], 0)
        self.assertEqual(admitted["dataset_pin"]["partition"], "development")

        backup, signature = create_backup(self.settings, self.root / "backup")
        self.assertEqual(len(backup.blobs), self.canonical_count())
        restored = Settings(self.root / "restored")
        restore_backup(self.root / "backup", restored.root, signature)
        service = _service(restored)
        report = inspect(service, self.token, self.scope, self.dataset_id, 1, custody=grant.custody)
        self.assertEqual(admitted, report)
        pin = DatasetPin(
            ArtifactRef(**admitted["dataset_pin"]["manifest"]), DatasetPartition.DEVELOPMENT
        )
        consume = Mock(return_value="authored development action authorized")

        def use(policy):
            return use_dataset_pin(
                service,
                self.token,
                self.scope,
                pin,
                custody=policy,
                action=consume,
            )

        self.assertEqual(use(grant.custody), consume.return_value)
        consume.assert_called_once()
        with self.assertRaisesRegex(ResearchError, "external_custody_denied"):
            use(self.custody(grant.trusted_digest, develop=False))
        with self.assertRaisesRegex(ResearchError, "external_development_authority_inactive"):
            use(self.custody(grant.trusted_digest, withdrawn=True))
        with (
            patch("backend.external_authority.now", return_value=self.now + timedelta(days=2)),
            self.assertRaisesRegex(ResearchError, "external_development_authority_inactive"),
        ):
            use(grant.custody)
        consume.assert_called_once()

    def test_receipt_manifest_and_metadata_substitutions_fail_before_admission(self):
        self.acquire_authored_fixture()
        cases = [
            (self.manifest, {"acquisition_sha256": "e" * 64}, "external_bootstrap_receipt_chain"),
            (self.manifest, {"manifest_sha256": "e" * 64}, "external_bootstrap_receipt_chain"),
            (self.manifest, {"reviewer": self.operator}, "external_bootstrap_receipt_chain"),
        ]
        for manifest, changes, reason in cases:
            with self.subTest(changes=changes), self.assertRaisesRegex(ResearchError, reason):
                self.publish(*self.qualification(manifest, review_changes=changes))
        source_receipt = decode(self.acquisition_bytes, ACQUIRED, Acquisition)
        altered = replace(source_receipt.objects[0], generation="99")
        altered_receipt = replace(source_receipt, objects=(altered, *source_receipt.objects[1:]))
        bad = envelope(ACQUIRED, asdict(altered_receipt))
        with self.assertRaisesRegex(ResearchError, "external_bootstrap_publisher_correspondence"):
            self.publish(*self.qualification(self.manifest, acquisition_bytes=bad))
        first = self.plates[0].scan_id
        local_row = f"{first}-metadata.asset"
        fabricated = self.metadata[first].replace(b"200", b"201")
        (self.staging / local_row).write_bytes(fabricated)
        new_deliveries = tuple(
            replace(d, file=_file(local_row, fabricated)) if d.file.name == local_row else d
            for d in self.manifest.deliveries
        )
        modified = replace(self.manifest, deliveries=new_deliveries)
        with self.assertRaisesRegex(ResearchError, "external_bootstrap_metadata_correspondence"):
            self.publish(*self.qualification(modified))
        self.assertEqual(self.canonical_count(), 0)
