"""Offline regressions for external formats, authorization and canonical recovery."""

import json
import stat
import tempfile
import unittest
from dataclasses import asdict, replace
from datetime import date
from email.message import Message
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
from unittest.mock import Mock, patch
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from backend.access import Principal, provision
from backend.app import prepare
from backend.database import transaction
from backend.errors import Fault
from backend.external_acquire import _one_delivery, _zip_assets, read_deliveries
from backend.external_dataset_cli import (
    _file,
    _foodkit_assets,
    _nutrition_assets,
    authored_subset,
    envelope,
    rehearsal,
)
from backend.external_registry import SourceApproval, _qualify, acquire, inspect, qualify
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ResearchWriter
from training.dataset_ingest import RuntimePins
from training.external_dataset import (
    APPROVAL,
    MANIFEST,
    Approval,
    Delivery,
    File,
    Subset,
    path_parts,
)
from training.external_media import normalize
from training.records import ResearchError, decode

RUNTIME = RuntimePins("a" * 40, "b" * 64, "c" * 64)
TEST_LOCATOR = "https://storage.googleapis.com/nutrition5k_dataset/test-object?generation=123"
ETAG = '"fixture-strong-etag"'


class FakeResponse(BytesIO):
    def __init__(self, payload, response_status, headers):
        super().__init__(payload)
        self.status = response_status
        self.headers = Message()
        for key, value in headers:
            self.headers[key] = value

    def geturl(self):
        return TEST_LOCATOR


def _response(data, *, start=0, total=0, etag=ETAG, range_override=None):
    status = 206 if start else 200
    headers = [("ETag", etag), ("Content-Length", str((total - start) if total else len(data)))]
    if start:
        headers.append(("Content-Range", range_override or f"bytes {start}-{total - 1}/{total}"))
    return FakeResponse(data, status, headers)


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def delivery(self, raw=b"123456789"):
        return Delivery(_file("data.asset", raw), TEST_LOCATOR, ETAG, ())

    def run_delivery(self, delivery, response):
        opener = Mock()
        opener.open.return_value = response
        _one_delivery(self.root, delivery, opener, monotonic() + 15, 0)
        return opener.open.call_args.args[0]

    def test_reject_unsafe_staging_names_cross_platform(self):
        for name in (
            "../x",
            "a/../b",
            "/tmp/x",
            "C:/x",
            "a\\x",
            "a:x",
            "CON.csv",
            "a/LPT1",
            "abc.",
            "folder//x",
            "a/%2e%2e/x",
            "a/\x00x",
        ):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ResearchError, "external_unsafe_path"),
            ):
                path_parts(name)

    def test_reject_case_colliding_zip_entries_at_plan_validation(self):
        with self.assertRaisesRegex(ResearchError, "external_member_collision"):
            replace(self.delivery(), members=(_file("A/file", b"a"), _file("a/FILE", b"b")))

    def test_reject_file_directory_collision_at_plan_validation(self):
        with self.assertRaisesRegex(ResearchError, "external_member_collision"):
            replace(self.delivery(), members=(_file("a", b"a"), _file("a/b", b"b")))

    def test_require_plain_https_and_strong_etag(self):
        for url in (
            "http://localhost/a",
            "https://example.com:443/a",
            "https://a@b/a",
            "https://a/b#token",
            "https://example.com/a\n",
        ):
            with self.subTest(url=url), self.assertRaisesRegex(ResearchError, "external_https_url"):
                replace(self.delivery(), url=url)
        with self.assertRaisesRegex(ResearchError, "external_strong_etag"):
            replace(self.delivery(), strong_etag='W/"weak"')

    def test_interrupted_body_resumes_with_range_and_etag(self):
        delivery = self.delivery()
        with self.assertRaisesRegex(ResearchError, "external_interrupted_transfer"):
            self.run_delivery(delivery, _response(b"1234", total=9))
        self.assertFalse((self.root / "data.asset").exists())
        req = self.run_delivery(delivery, _response(b"56789", start=4, total=9))
        self.assertEqual(req.get_header("Range"), "bytes=4-")
        self.assertEqual(req.get_header("If-match"), ETAG)
        self.assertEqual((self.root / "data.asset").read_bytes(), b"123456789")
        never_needed = Mock()
        _one_delivery(self.root, delivery, never_needed, monotonic() + 15, 0)
        never_needed.open.assert_not_called()

    def test_bad_range_or_entity_leaves_existing_partial_untouched(self):
        partial = self.root / "_partial"
        partial.mkdir()
        (partial / "data.asset").write_bytes(b"1234")
        for response in (
            _response(b"56789", start=4, total=9, range_override="bytes 0-4/9"),
            _response(b"56789", start=4, total=9, etag='"mismatch"'),
            _response(b"123456789"),
        ):
            with self.assertRaisesRegex(ResearchError, "external_unexpected_response"):
                self.run_delivery(self.delivery(), response)
            self.assertEqual((partial / "data.asset").read_bytes(), b"1234")

    def test_duplicate_length_headers_are_rejected(self):
        response = _response(b"123456789")
        response.headers["Content-Length"] = "9"
        with self.assertRaisesRegex(ResearchError, "external_duplicate_response_header"):
            self.run_delivery(self.delivery(), response)

    def test_wrong_digest_quarantined_without_promotion(self):
        delivery = self.delivery()
        with self.assertRaisesRegex(ResearchError, "external_pinned_digest_mismatch"):
            self.run_delivery(delivery, _response(b"987654321"))
        self.assertFalse((self.root / "data.asset").exists())
        receipt = self.root / "_quarantine" / (delivery.file.sha256 + ".rejected")
        self.assertEqual(receipt.read_bytes(), b"987654321")

    def test_deadline_and_overwritten_ready_file_rejected(self):
        path = self.root / "data.asset"
        path.write_bytes(b"123456789")
        with self.assertRaisesRegex(ResearchError, "external_deadline"):
            _one_delivery(self.root, self.delivery(), Mock(), monotonic() - 1, 0)
        path.write_bytes(b"987654321")
        with self.assertRaisesRegex(ResearchError, "external_pinned_digest_mismatch"):
            _one_delivery(self.root, self.delivery(), Mock(), monotonic() + 15, 0)
        self.assertEqual(path.read_bytes(), b"987654321")

    def zip_case(self, name, data, *, link=False, compression=0, planned=b"safe"):
        p = self.root / "fixture.zip"
        info = ZipInfo(name)
        info.create_system = 3
        info.external_attr = ((stat.S_IFLNK if link else stat.S_IFREG) | 0o600) << 16
        with ZipFile(p, "w") as archive:
            archive.writestr(info, data, compress_type=compression)
        delivery = Delivery(_file(p.name, p.read_bytes()), None, None, (_file("entry", planned),))
        return _zip_assets(p, delivery, monotonic() + 15)

    def test_zip_exposes_only_exact_pinned_regular_members(self):
        self.assertEqual(self.zip_case("entry", b"safe"), {"entry": b"safe"})
        with self.assertRaisesRegex(ResearchError, "external_member_digest"):
            self.zip_case("entry", b"oops")
        with self.assertRaisesRegex(ResearchError, "external_archive_member"):
            self.zip_case("entry", b"safe", link=True)
        with self.assertRaisesRegex(ResearchError, "external_unsafe_path"):
            self.zip_case("../entry", b"safe")
        with self.assertRaisesRegex(ResearchError, "external_archive_member"):
            self.zip_case("unlisted", b"safe")

    def test_zip_rejects_suspicious_expansion(self):
        raw = b"0" * 800_000
        with self.assertRaisesRegex(ResearchError, "external_archive_member"):
            self.zip_case("entry", raw, compression=ZIP_DEFLATED, planned=raw)


class QualificationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.scope = uuid4().hex
        self.token = token_urlsafe(32)
        self.settings = Settings(self.root / "store")
        self.service = Service(self.settings, prepare(self.settings))
        with transaction(self.settings.database, write=True) as db:
            provision(
                db,
                Principal(uuid4().hex, self.scope, "research", "development", "operator"),
                self.token,
            )
        self.staging = self.root / "input"
        self.manifest = authored_subset(self.staging, self.scope, "nutrition5k")
        self.subset = decode(self.manifest, MANIFEST, Subset)

    def load_fixture(self, manifest=None):
        return _qualify(
            self.service,
            self.token,
            self.scope,
            self.manifest if manifest is None else manifest,
            self.staging,
            RUNTIME,
            lambda: None,
            approval=None,
        )

    def inspect_fixture(self):
        return inspect(self.service, self.token, self.scope, "nutrition5k", 1, fixture=True)

    def approval(self, **changes):
        # This unused capability shape exercises denial. It authorizes no external payload.
        receipt = envelope(
            APPROVAL,
            asdict(
                replace(
                    Approval(
                        self.scope,
                        "nutrition5k",
                        "fixture-v1",
                        self.scope,
                        sha256(self.manifest).hexdigest(),
                        "a" * 64,
                        "a" * 64,
                        "a" * 64,
                        ("download", "qualify"),
                        date.today().isoformat(),
                        100_000,
                        100_000,
                        10,
                        60,
                        2**30,
                    ),
                    **changes,
                )
            ),
        )
        return SourceApproval(receipt, sha256(receipt).hexdigest())

    def test_real_acquisition_rejects_fixture_and_creates_no_destination(self):
        dest = self.root / "no-download"
        with self.assertRaisesRegex(ResearchError, "external_release_or_group_count"):
            acquire(
                self.service,
                self.token,
                self.scope,
                self.manifest,
                self.approval(),
                dest,
                lambda: None,
            )
        self.assertFalse(dest.exists())

    def test_approval_digest_scope_operation_and_expiry_gate_first(self):
        checks = [
            (replace(self.approval(), trusted_digest="b" * 64), "external_untrusted_approval"),
            (self.approval(scope=uuid4().hex), "external_approval_mismatch"),
            (self.approval(operations=("qualify",)), "external_approval_mismatch"),
            (self.approval(expires_on="2000-01-01"), "external_approval_mismatch"),
        ]
        for grant, error in checks:
            with self.assertRaisesRegex(ResearchError, error):
                grant.verify(self.subset, self.manifest, "download")

    def test_real_qualification_cannot_enter_fixture_namespace(self):
        with self.assertRaisesRegex(ResearchError, "external_approval_required"):
            qualify(
                self.service,
                self.token,
                self.scope,
                self.manifest,
                self.staging,
                RUNTIME,
                lambda: None,
                approval=None,
            )

    def test_restaurant_control_locked_test_and_reader_cannot_qualify(self):
        for audience, purpose, role in (
            ("restaurant", "restaurant", "operator"),
            ("control", "administration", "administrator"),
            ("control", "locked_test", "custodian"),
            ("research", "development", "reader"),
        ):
            scope, token = uuid4().hex, token_urlsafe(32)
            with transaction(self.settings.database, write=True) as db:
                provision(db, Principal(uuid4().hex, scope, audience, purpose, role), token)
            with self.subTest(purpose=purpose, role=role), self.assertRaises(Fault) as failure:
                _qualify(
                    self.service,
                    token,
                    scope,
                    self.manifest,
                    self.staging,
                    RUNTIME,
                    lambda: None,
                    approval=None,
                )
            self.assertEqual(failure.exception.status, 403)

    def test_operator_cannot_label_another_scope(self):
        other = envelope(MANIFEST, asdict(replace(self.subset, scope=uuid4().hex)))
        with self.assertRaisesRegex(ResearchError, "external_wrong_scope"):
            self.load_fixture(other)

    def test_unauthorized_source_host_and_unpinned_cloud_generation(self):
        first, *rest = self.subset.deliveries
        for url, error in (
            ("https://example.com/nutrition5k_dataset/x?generation=1", "external_source_host"),
            ("https://storage.googleapis.com/nutrition5k_dataset/x", "external_cloud_generation"),
        ):
            with self.assertRaisesRegex(ResearchError, error):
                replace(self.subset, deliveries=(replace(first, url=url, strong_etag=ETAG), *rest))

    def test_orphan_member_or_reused_asset_rejected(self):
        g, later = self.subset.groups
        extra = Delivery(_file("extra", b"x"), None, None, ())
        with self.assertRaisesRegex(ResearchError, "external_exact_asset_set"):
            replace(self.subset, deliveries=self.subset.deliveries + (extra,))
        with self.assertRaisesRegex(ResearchError, "external_exact_asset_set"):
            replace(self.subset, groups=(g, replace(later, assets=g.assets)))

    def test_modified_source_byte_quarantined_prior_to_publication(self):
        file = self.subset.deliveries[0].file
        path = self.staging / file.name
        blob = path.read_bytes()
        path.write_bytes(bytes([blob[0] ^ 1]) + blob[1:])
        with self.assertRaisesRegex(ResearchError, "external_pinned_digest_mismatch"):
            self.load_fixture()
        with transaction(self.settings.database) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM artifacts").fetchone()[0], 0)
        self.assertEqual(len(list((self.settings.root / "quarantine").glob("notice-*.json"))), 1)

    def test_transaction_rollback_and_recovery_preserve_orphan(self):
        publish = ResearchWriter.publish
        calls = 0

        def fail_after_first(writer, *args):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ResearchError("test_interrupted_publication")
            return publish(writer, *args)

        with patch.object(ResearchWriter, "publish", fail_after_first):
            with self.assertRaisesRegex(ResearchError, "test_interrupted_publication"):
                self.load_fixture()
        with transaction(self.settings.database, write=True) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM artifacts").fetchone()[0], 0)
            self.assertEqual(self.service.store.recover(db)["quarantined"], 1)
        self.assertEqual(self.load_fixture(), self.inspect_fixture())

    def test_immutable_conflict_and_exact_parent_link(self):
        first = self.load_fixture()
        conflict = envelope(MANIFEST, asdict(replace(self.subset, custody=uuid4().hex)))
        with self.assertRaises(Fault):
            self.load_fixture(conflict)
        bad = envelope(
            MANIFEST,
            asdict(
                replace(
                    self.subset,
                    revision=2,
                    parent=first["dataset_pin"]["manifest"] | {"sha256": "0" * 64},
                )
            ),
        )
        with self.assertRaisesRegex(ResearchError, "external_parent_mismatch"):
            self.load_fixture(bad)
        self.assertEqual(self.inspect_fixture(), first)

    def test_canonical_asset_corruption_detected(self):
        self.load_fixture()
        with transaction(self.settings.database) as db:
            artifact = db.execute(
                "SELECT id FROM artifacts WHERE kind='evidence' LIMIT 1"
            ).fetchone()[0]
        path = self.settings.root / "blobs" / artifact
        path.write_bytes(b"altered")
        with self.assertRaises(Fault):
            self.inspect_fixture()

    def test_registry_exact_cross_source_matches_and_fresh_root_restore(self):
        result = rehearsal(self.root / "restore-example", RUNTIME, lambda: None)
        foodkit = result["datasets"]["foodkit"]["report"]
        self.assertEqual(foodkit["statistics"]["exact_pairs"], 2)
        self.assertEqual(foodkit["statistics"]["historical_cohorts_screened"], 1)
        self.assertEqual(foodkit["usage_partition"], "synthetic_fixture")
        self.assertEqual(foodkit["training_or_rdls_targets"], 0)
        self.assertEqual(result["external_payloads_acquired"], 0)
        self.assertGreater(result["restored_artifacts"], 0)

    def test_nutrition_uses_documented_depth_units_and_preserves_flags(self):
        group = self.subset.groups[0]
        normalized = normalize(
            "nutrition5k", group, _nutrition_assets(group.group_id, 0), fixture=True
        )
        self.assertEqual(normalized["depth"]["minimum_m"], 0.21)
        self.assertEqual(normalized["references"], "authored_format_example")
        self.assertEqual(normalized["annotation"]["state"], "prepare_manual_mask")

    def test_nutrition_rejects_mismatched_metadata_and_out_of_range_depth(self):
        group = self.subset.groups[0]
        assets = _nutrition_assets(group.group_id, 0)
        wrong = assets | {
            "metadata": assets["metadata"].replace(b"dish_0000000000", b"dish_0000000009")
        }
        with self.assertRaisesRegex(ResearchError, "nutrition5k_dish_mapping"):
            normalize("nutrition5k", group, wrong)
        with self.assertRaisesRegex(ResearchError, "external_depth_values"):
            normalize(
                "nutrition5k",
                group,
                assets | {"depth": assets["depth"].replace(b"\x08\x34", b"\xff\xff")},
            )

    def test_foodkit_camera_masks_video_mesh_and_points(self):
        staging = self.root / "foodkit"
        subset = decode(authored_subset(staging, self.scope, "foodkit"), MANIFEST, Subset)
        for group in subset.groups:
            assets = _foodkit_assets(group.group_id, 0)
            result = normalize("foodkit", group, assets, fixture=True)
            self.assertEqual(result["camera"]["pose"]["rotation"][1], (0.0, -1.0, 0.0))
            self.assertEqual(result["annotation"]["pixel_counts"], {"0": 96, "1": 96})
            self.assertEqual(result["video"]["frames"], 1)
            self.assertEqual(result["mesh"]["triangles"], 1)
            self.assertAlmostEqual(result["points"]["metre_bounds"][0][1], 0.005)
            for role, bad, reason in (
                ("mask", assets["mask"][:-1] + b"\x99", "external_mask_alignment"),
                (
                    "camera",
                    assets["camera"].replace(b'"width":16', b'"width":12'),
                    "external_camera_grid",
                ),
                ("video", assets["video"] + b"x", "external_video_frame_limit"),
                ("mesh", assets["mesh"].replace(b"f 1 2 3", b"f 1 2 8"), "external_mesh_topology"),
                ("rgb", assets["rgb"][:-1], "blender_png_chunk"),
            ):
                with self.subTest(role=role), self.assertRaisesRegex(ValueError, reason):
                    normalize("foodkit", group, assets | {role: bad})

    def test_foodkit_depth_requires_explicit_source_unit(self):
        staging = self.root / "foodkit-depth"
        subset = decode(authored_subset(staging, self.scope, "foodkit"), MANIFEST, Subset)
        group = subset.groups[0]
        assets = _foodkit_assets(group.group_id, 0)
        assets["depth"] = b"P5\n16 12\n65535\n" + b"\x00\x64" * (16 * 12)
        with self.assertRaisesRegex(ResearchError, "foodkit_depth_scale_required"):
            normalize("foodkit", group, assets, fixture=True)
        assets["metadata"] = assets["metadata"].replace(
            b'"depth_unit_m":null', b'"depth_unit_m":0.001'
        )
        self.assertEqual(
            normalize("foodkit", group, assets, fixture=True)["depth"]["maximum_m"], 0.1
        )

    def test_group_ancestry_required_even_for_valid_images(self):
        group = self.subset.groups[0]
        with self.assertRaisesRegex(ResearchError, "external_identity_ancestry"):
            normalize(
                "nutrition5k",
                replace(group, ancestors=("other:group",)),
                _nutrition_assets(group.group_id, 0),
            )

    def test_fixture_archive_pins_reproduce_in_distinct_roots(self):
        first = self.root / "first-archive"
        second = self.root / "second-archive"
        self.assertEqual(
            authored_subset(first, self.scope, "foodkit"),
            authored_subset(second, self.scope, "foodkit"),
        )
        for left in first.iterdir():
            self.assertEqual(left.read_bytes(), (second / left.name).read_bytes())

    def test_archive_bytes_match_input_manifest(self):
        result = read_deliveries(self.staging, self.subset, monotonic() + 15)
        self.assertEqual(len(result), len(self.subset.files()))
        self.assertTrue(
            all(
                sha256(raw).hexdigest() == self.subset.files()[key].sha256
                for key, raw in result.items()
            )
        )

    def test_manifest_json_and_declared_sizes_rejected_before_storage(self):
        with self.assertRaisesRegex(ResearchError, "invalid_research_json"):
            self.load_fixture(b'{"schema":1,"schema":2}')
        with self.assertRaisesRegex(ResearchError, "external_file_size"):
            File("tiny", 5_000_000_001, "0" * 64)
        payload = json.loads(self.manifest)
        payload["payload"]["deliveries"][0]["file"]["size"] = 1_048_577
        with self.assertRaisesRegex(ResearchError, "external_exact_asset_set"):
            self.load_fixture(json.dumps(payload).encode())
