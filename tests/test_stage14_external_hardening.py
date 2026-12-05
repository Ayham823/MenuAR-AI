"""Hermetic tests of native manifests, authorization history and bounded conversion."""

import json
import sys
import unittest
from dataclasses import asdict, replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

# Import module names explicitly instead of making inherited legacy tests run twice.
import test_stage14_external as baseline
from test_stage14_external import RUNTIME, FakeResponse

from backend.backup import create_backup, restore_backup
from backend.dataset_cli import _service
from backend.external_authority import (
    ADMISSION,
    CUSTODY,
    TEST_PROFILE,
    CurrentCustody,
    Custody,
    CustodyRule,
    SourceApproval,
)
from backend.external_codec import (
    TOOL_APPROVAL,
    ToolPolicy,
    _jpeg_orientation,
    _run,
    _timestamps,
    _video_orientation,
    convert,
)
from backend.external_dataset_cli import _file, _foodkit_assets, _nutrition_assets, envelope
from backend.external_registry import acquire, inspect, qualify
from backend.settings import Settings
from training.external_dataset import APPROVAL, MANIFEST, Approval, Asset, Delivery
from training.external_native import (
    CONVERSION,
    NATIVE_ADAPTERS,
    Capture,
    Conversion,
    DecoderIdentity,
    FramePin,
    NativeSubset,
    PhysicalGroup,
    Stream,
    View,
    decode_manifest,
    normalized_group,
)
from training.records import ResearchError

ETAG = '"authored-test-entity"'
START = datetime(2026, 1, 2, 12, tzinfo=UTC)
LATER = datetime(2026, 2, 5, 12, tzinfo=UTC)


def authority(subset, raw, *, previous=(), expiry="2026-01-03", operations=("download", "qualify")):
    # These inert sentinels exist only in a temporary authored test authority namespace.
    approval = Approval(
        subset.scope,
        subset.source,
        subset.release,
        subset.custody,
        sha256(raw).hexdigest(),
        "1" * 64,
        "2" * 64,
        "3" * 64,
        operations,
        expiry,
        2**22,
        2**22,
        100,
        60,
        2**30,
    )
    accepted = envelope(APPROVAL, asdict(approval))
    pin = sha256(accepted).hexdigest()
    policy = current_policy(
        subset, (*previous, CustodyRule(pin, False, ("audit", "develop", "retain", "screen")))
    )
    return SourceApproval(accepted, pin, test_only=True, custody=policy)


def current_policy(subset, rules):
    policy = Custody(
        subset.scope,
        subset.custody,
        "2026-03-01",
        tuple(sorted(rules, key=lambda rule: rule.approval_sha256)),
    )
    payload = envelope(CUSTODY, asdict(policy))
    return CurrentCustody(payload, sha256(payload).hexdigest())


def plan(scope, dataset="physical-pilot", *, parent=None, later=False, split="publisher_train"):
    assets, deliveries = {}, []

    def pin(prefix, role, raw):
        name = f"{prefix}-{role}.asset"
        file = _file(name, raw)
        url = (
            f"https://storage.googleapis.com/nutrition5k_dataset/authored-test/{name}?generation=1"
        )
        assets[name, None] = raw
        deliveries.append(Delivery(file, url, ETAG, ()))
        return Asset(role, name, None)

    captures = []
    for i in range(2):
        dish = f"dish_{(10 if later else 0) + i:010d}"
        rgb, depth, metadata = (
            _nutrition_assets(dish, i)[key] for key in ("rgb", "depth", "metadata")
        )
        sample_frames = []
        for index in range(2):
            label = f"capture-{i}-view-{index}"
            image = pin(label, "rgb", rgb)
            disparity = pin(label, "depth", depth)
            camera_json = _foodkit_assets("unused-label", i)["camera"].replace(
                b"arkit-camera-to-world", b"menuar-camera-to-session"
            )
            camera = pin(label, "camera", camera_json)
            mask_bytes = b"P5\n16 12\n255\n" + bytes([0, 255]) * 96
            mask = pin(label, "mask", mask_bytes)
            sample_frames.append(
                View(
                    f"view-{index}",
                    index * 1000,
                    sha256(rgb).hexdigest(),
                    (image, disparity, camera, mask),
                    None,
                    None,
                )
            )
        video = _foodkit_assets("unused-label", i)["video"]  # Authored Y4M pixels.
        streams = tuple(
            Stream(f"stream-{j}", (pin(f"capture-{i}-stream-{j}", "video", video),))
            for j in range(2)
        )
        captures.append(
            Capture(
                f"capture-{i}",
                dish,
                pin(f"capture-{i}", "metadata", metadata),
                tuple(sample_frames),
                streams,
            )
        )
    ancestors = tuple(
        sorted(
            ("fixture-family:physical-one", *(f"nutrition5k:{c.source_item_id}" for c in captures))
        )
    )
    group = PhysicalGroup("physical-one", ancestors, split, tuple(captures), ())
    manifest = NativeSubset(
        scope,
        dataset,
        2 if parent else 1,
        parent,
        "nutrition5k",
        "authored-authority-v1",
        NATIVE_ADAPTERS["nutrition5k"],
        scope,
        tuple(deliveries),
        (group,),
        None,
        None,
    )
    return manifest, assets


def packet(subset):
    return json.dumps(
        {"schema": MANIFEST, "version": 2, "payload": asdict(subset)}, sort_keys=True
    ).encode()


class FixtureTransport:
    """No network. The test-only registry rejects absence of this supplied transport."""

    def __init__(self, subset, data, *, interrupt=False):
        self.data = {d.url: data[d.file.name, None] for d in subset.deliveries}
        self.interrupt = interrupt
        self.calls = []

    def open(self, request, *, timeout):
        assert timeout > 0
        self.calls.append(request)
        raw = self.data[request.full_url]
        offset = (
            int(request.headers["Range"].split("=")[1][:-1]) if "Range" in request.headers else 0
        )
        headers = [("ETag", ETAG), ("Content-Length", str(len(raw) - offset))]
        if offset:
            headers.append(("Content-Range", f"bytes {offset}-{len(raw) - 1}/{len(raw)}"))
        response = FakeResponse(
            raw[offset : offset + 5] if self.interrupt else raw[offset:],
            206 if offset else 200,
            headers,
        )
        response.geturl = lambda: request.full_url
        self.interrupt = False
        return response


class NativeAuthorityTests(unittest.TestCase):
    def setUp(self):
        # Reuse only the legacy test setup function. Existing tests stay independently discoverable.
        baseline.QualificationTests.setUp(self)
        self.native, self.assets = plan(self.scope)
        self.raw = packet(self.native)
        self.grant = authority(self.native, self.raw)
        self.destination = self.root / "bounded-acquisition"

    def accept(self, subset=None, data=None, approval=None, target=None):
        subset = subset or self.native
        data = data or self.assets
        raw = packet(subset)
        approval = approval or self.grant
        directory = target or self.destination
        acquire(
            self.service,
            self.token,
            self.scope,
            raw,
            approval,
            directory,
            lambda: None,
            test_transport=FixtureTransport(subset, data),
        )
        return qualify(
            self.service,
            self.token,
            self.scope,
            raw,
            directory,
            RUNTIME,
            lambda: None,
            approval=approval,
        )

    def read(self, policy, service=None):
        return inspect(
            service or self.service,
            self.token,
            self.scope,
            self.native.dataset_id,
            1,
            custody=policy,
            test_only=True,
        )

    @patch("backend.external_authority.now", return_value=START)
    def test_qualified_acquisition_replay_restore_and_raw_media_denial(self, _clock):
        report = self.accept()
        self.assertEqual(report, self.accept())
        self.assertEqual(report["status"], TEST_PROFILE)
        self.assertEqual(report["usage_partition"], "synthetic_fixture")
        self.assertEqual(report["statistics"]["capture_sessions"], 2)
        self.assertEqual(report["statistics"]["disclosed_rgb"], 4)
        self.assertEqual(report["statistics"]["video_streams"], 4)
        self.assertEqual(report["statistics"]["video_frames"], 4)
        self.assertEqual(report["authorization"]["admitted_at_utc"], START.isoformat())
        with baseline.transaction(self.settings.database) as db:
            row = db.execute(
                "SELECT id FROM artifacts WHERE media_type='application/vnd.menuar.external-media' LIMIT 1"
            ).fetchone()
        with self.assertRaisesRegex(baseline.Fault, "external_custody_required"):
            self.service.read(self.token, self.scope, lambda records: records.download(row[0]))
        destination = self.root / "receipt-backup"
        _, checksum = create_backup(self.settings, destination)
        restored = Settings(self.root / "new-registry")
        restore_backup(destination, restored.root, checksum)
        self.assertEqual(self.read(self.grant.custody, _service(restored)), report)
        with self.assertRaisesRegex(ResearchError, "external_dataset_not_found"):
            inspect(
                self.service,
                self.token,
                self.scope,
                self.native.dataset_id,
                1,
                custody=self.grant.custody,
            )

    @patch("backend.external_authority.now", return_value=START)
    def test_interrupted_transfer_budget_uses_verified_prefix_and_rejects_changes(self, _clock):
        interrupted = FixtureTransport(self.native, self.assets, interrupt=True)

        def run(opener):
            acquire(
                self.service,
                self.token,
                self.scope,
                self.raw,
                self.grant,
                self.destination,
                lambda: None,
                test_transport=opener,
            )

        with self.assertRaisesRegex(ResearchError, "external_interrupted_transfer"):
            run(interrupted)
        name = self.native.deliveries[0].file.name
        prefix = self.destination / "_partial" / name
        original = prefix.read_bytes()
        prefix.write_bytes(b"x" * len(original))
        with self.assertRaisesRegex(ResearchError, "external_resume_checkpoint_mismatch"):
            run(interrupted)
        prefix.write_bytes(original)
        run(interrupted)
        self.assertEqual(interrupted.calls[1].headers["Range"], "bytes=5-")
        self.assertEqual((self.destination / name).read_bytes(), self.assets[name, None])

    @patch("backend.external_authority.now", return_value=START)
    def test_budget_accounts_prior_quarantine_without_counting_hardlinks_twice(self, _clock):
        report = self.accept()
        name = self.native.deliveries[0].file
        rejected = self.destination / "_quarantine" / (name.sha256 + ".rejected")
        rejected.write_bytes(b"evidence" * 3)
        approval = json.loads(self.grant.data)
        approval["payload"]["download_bytes"] = sum(d.file.size for d in self.native.deliveries)
        data = envelope(APPROVAL, approval["payload"])
        trusted = sha256(data).hexdigest()
        custody = current_policy(
            self.native, (CustodyRule(trusted, False, ("audit", "develop", "retain", "screen")),)
        )
        grant = SourceApproval(data, trusted, True, custody)
        with self.assertRaisesRegex(ResearchError, "external_cumulative_stage_budget"):
            acquire(
                self.service,
                self.token,
                self.scope,
                self.raw,
                grant,
                self.destination,
                lambda: None,
                test_transport=FixtureTransport(self.native, self.assets),
            )
        self.assertEqual(report["authorization"]["status"], "active")
        self.assertTrue(rejected.is_file())

    def test_expiry_allows_authorized_history_and_later_screening_but_denies_reuse(self):
        with patch("backend.external_authority.now", return_value=START):
            self.accept()
        with patch("backend.external_authority.now", return_value=LATER):
            expired = self.read(self.grant.custody)
            self.assertEqual(expired["authorization"]["status"], "expired")
            self.assertNotIn("dataset_pin", expired)
            with self.assertRaisesRegex(ResearchError, "external_approval_mismatch"):
                self.accept()
            later, data = plan(self.scope, dataset="new-physical-pilot", later=True)
            approved = authority(
                later,
                packet(later),
                expiry="2026-03-01",
                previous=(
                    CustodyRule(
                        self.grant.trusted_digest, False, ("audit", "develop", "retain", "screen")
                    ),
                ),
            )
            result = self.accept(later, data, approved, self.root / "second-acquisition")
            self.assertEqual(result["statistics"]["historical_cohorts_screened"], 1)
            self.assertGreater(result["statistics"]["exact_pairs"], 0)

    def test_withdrawal_separates_audit_and_screen_and_can_deny_retention(self):
        with patch("backend.external_authority.now", return_value=START):
            self.accept()
            revoked = CustodyRule(self.grant.trusted_digest, True, ("audit", "retain"))
            policy = current_policy(self.native, (revoked,))
            result = self.read(policy)
            self.assertEqual(result["authorization"]["status"], "withdrawn")
            self.assertNotIn("dataset_pin", result)
            with self.assertRaisesRegex(ResearchError, "external_approval_withdrawn"):
                self.accept(approval=replace(self.grant, custody=policy))
            with self.assertRaisesRegex(ResearchError, "external_custody_denied"):
                self.read(current_policy(self.native, (replace(revoked, operations=()),)))
            other, data = plan(self.scope, dataset="screening-blocked", later=True)
            with self.assertRaisesRegex(ResearchError, "external_custody_denied"):
                self.accept(
                    other,
                    data,
                    authority(other, packet(other), previous=(revoked,)),
                    self.root / "blocked",
                )
            with self.assertRaisesRegex(ResearchError, "external_current_custody_required"):
                self.read(None)

    @patch("backend.external_authority.now", return_value=START)
    def test_missing_event_and_cross_linked_admission_are_rejected(self, _clock):
        self.accept()
        from backend import external_authority as library

        real_load = library.load

        def cross_link(port, pin, schema, record_type):
            row = real_load(port, pin, schema, record_type)
            return replace(row, configured_approval_sha256="9" * 64) if schema == ADMISSION else row

        with patch("backend.external_authority.load", side_effect=cross_link):
            with self.assertRaisesRegex(ResearchError, "external_admission_correspondence"):
                self.read(self.grant.custody)
        with baseline.transaction(self.settings.database, write=True) as db:
            db.execute("DELETE FROM idempotency WHERE key LIKE 'stage14-external-event-%'")
        with self.assertRaisesRegex(ResearchError, "external_admission_correspondence"):
            self.read(self.grant.custody)

    @patch("backend.external_authority.now", return_value=START)
    def test_pin_native_revision_parent_and_reject_upstream_split_leakage(self, _clock):
        initial = self.accept()
        from ai.contracts.core import ArtifactRef

        pin = ArtifactRef(**initial["dataset_pin"]["manifest"])
        next_manifest, data = plan(self.scope, parent=pin, later=True)
        first_rule = CustodyRule(
            self.grant.trusted_digest, False, ("audit", "develop", "retain", "screen")
        )
        report = self.accept(
            next_manifest,
            data,
            authority(
                next_manifest,
                packet(next_manifest),
                previous=(first_rule,),
            ),
            self.root / "revision-2",
        )
        self.assertEqual(report["revision"], 2)
        self.assertEqual(report["statistics"]["historical_cohorts_screened"], 1)
        conflict, data = plan(self.scope, dataset="conflicting-split", split="publisher_validation")
        second = CustodyRule(
            report["authorization"]["approval_sha256"],
            False,
            ("audit", "develop", "retain", "screen"),
        )
        with self.assertRaisesRegex(ResearchError, "fixture_partition_leakage"):
            self.accept(
                conflict,
                data,
                authority(conflict, packet(conflict), previous=(first_rule, second)),
                self.root / "split",
            )
        held, data = plan(self.scope, dataset="upstream-test", split="publisher_test")
        with self.assertRaisesRegex(ResearchError, "external_upstream_test_hold"):
            self.accept(held, data, authority(held, packet(held)), self.root / "upstream")

    def test_publisher_cli_namespace_cannot_authorize_authored_transport(self):
        grant = replace(self.grant, test_only=False)
        with patch("backend.external_authority.now", return_value=START):
            with self.assertRaisesRegex(ResearchError, "external_release_or_group_count"):
                grant.verify(self.native, self.raw, "download")
            with self.assertRaisesRegex(ResearchError, "external_test_transport_required"):
                acquire(
                    self.service,
                    self.token,
                    self.scope,
                    self.raw,
                    self.grant,
                    self.destination,
                    lambda: None,
                )
        self.assertFalse(self.destination.exists())

    def test_declared_view_and_ancestor_correspondence_are_checked(self):
        subset = decode_manifest(self.raw)
        group = subset.groups[0]
        session = group.captures[0]
        first = session.views[0]
        wrong = replace(
            session, views=(replace(first, paired_rgb_sha256="0" * 64), *session.views[1:])
        )
        changed = replace(group, captures=(wrong, *group.captures[1:]))
        with self.assertRaisesRegex(ResearchError, "external_native_rgb_correspondence"):
            normalized_group(subset, changed, self.assets, fixture=True)
        with self.assertRaisesRegex(ResearchError, "external_native_capture_ancestry"):
            replace(subset, groups=(replace(group, ancestors=("fixture:unmapped",)),))

    def test_exact_decoded_frame_linked_to_stream_and_tool_identity(self):
        group = self.native.groups[0]
        capture = group.captures[0]
        first = capture.views[0]
        original = b"test-only opaque original"
        rgb = self.assets[first.assets[0].delivery, None]
        tool_policy = "4" * 64
        identity = DecoderIdentity("5" * 64, "6" * 64, "authored-test-runner")
        proof = Conversion(
            sha256(original).hexdigest(),
            tool_policy,
            identity.ffmpeg_sha256,
            identity.ffprobe_sha256,
            identity.version,
            "mp4-h264-rgb8-v1",
            16,
            12,
            1,
            "bt709-limited",
            (FramePin(100000, sha256(rgb).hexdigest()),),
        )
        raw = envelope(CONVERSION, asdict(proof))
        added = (
            Asset("mp4", "original.mp4", None),
            Asset("decoded-receipt", "derived.json", None),
        )
        removed = capture.streams[0].assets[0].delivery
        deliveries = tuple(d for d in self.native.deliveries if d.file.name != removed) + (
            Delivery(_file("original.mp4", original), None, None, ()),
            Delivery(_file("derived.json", raw), None, None, ()),
        )
        updated = replace(
            capture,
            views=(replace(first, stream_id="stream-0", source_pts_us=100000), *capture.views[1:]),
            streams=(Stream("stream-0", added), *capture.streams[1:]),
        )
        new_group = replace(group, captures=(updated, *group.captures[1:]))
        native = replace(
            self.native,
            groups=(new_group,),
            deliveries=deliveries,
            decoder_policy_sha256=tool_policy,
            decoder=identity,
        )
        assets = self.assets | {("original.mp4", None): original, ("derived.json", None): raw}
        report = normalized_group(native, new_group, assets, fixture=True)
        self.assertEqual(report["captures"][0]["views"][0]["source_pts_us"], 100000)
        with self.assertRaisesRegex(ResearchError, "external_native_conversion_original"):
            normalized_group(
                replace(native, decoder=replace(identity, ffmpeg_sha256="7" * 64)),
                new_group,
                assets,
                fixture=True,
            )
        bad = replace(proof, frames=(FramePin(100000, "8" * 64),))
        with self.assertRaisesRegex(ResearchError, "external_native_conversion_frame"):
            normalized_group(
                native,
                new_group,
                assets | {("derived.json", None): envelope(CONVERSION, asdict(bad))},
                fixture=True,
            )


class CodecTests(unittest.TestCase):
    def test_exif_orientation_and_malformed_profile(self):
        tiff = b"II\x2a\x00\x08\x00\x00\x00\x01\x00\x12\x01\x03\x00\x01\x00\x00\x00\x06\x00\x00\x00\x00\x00\x00\x00"
        body = b"Exif\x00\x00" + tiff
        raw = (
            b"\xff\xd8\xff\xe1"
            + (len(body) + 2).to_bytes(2, "big")
            + body
            + b"\xff\xda\x00\x02\xff\xd9"
        )
        self.assertEqual(_jpeg_orientation(raw), 6)
        with self.assertRaisesRegex(ResearchError, "external_jpeg_orientation"):
            _jpeg_orientation(raw.replace(b"\x06\x00\x00\x00", b"\x09\x00\x00\x00"))
        with self.assertRaisesRegex(ResearchError, "external_jpeg_framing"):
            _jpeg_orientation(raw[:-1])

    def test_rotation_matrix_and_integer_pts_evidence(self):
        display = {
            "side_data_type": "Display Matrix",
            "rotation": 90,
            "displaymatrix": "0: 0 -65536 0\n1: 65536 0 0\n2: 0 0 1073741824",
        }
        self.assertEqual(_video_orientation({"side_data_list": [display]}), 8)
        with self.assertRaisesRegex(ResearchError, "external_video_display_matrix"):
            _video_orientation({"side_data_list": [display | {"rotation": 0}]})
        log = b"config in time_base: 1/90000\n n: 0 pts: 9000 pts_time:0.1\n n: 1 pts: 12000 pts_time:0.133"
        self.assertEqual(_timestamps(log, 2, "mp4"), (100000, 133333))
        with self.assertRaisesRegex(ResearchError, "external_decoder_timestamp_evidence"):
            _timestamps(log, 3, "mp4")

    def test_bounded_process_output(self):
        with TemporaryDirectory() as path:
            with self.assertRaisesRegex(ResearchError, "external_decoder_output_limit"):
                _run([sys.executable, "-c", "print('x'*10000)"], Path(path), monotonic() + 10, 512)

    @patch("backend.external_codec.host_memory", return_value=(2**34, 2**33))
    def test_controlled_decoder_driver_requires_byte_and_runtime_identity(self, _memory):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            video = root / "test.mp4"
            authored = b"\x00\x00\x00\x10ftyp" + b"testtest"
            video.write_bytes(authored)
            ffmpeg, ffprobe = root / "ffmpeg.exe", root / "ffprobe.exe"
            ffmpeg.write_bytes(b"test-ffmpeg")
            ffprobe.write_bytes(b"test-ffprobe")
            policy = ToolPolicy(
                "test-build",
                "0" * 64,
                sha256(ffmpeg.read_bytes()).hexdigest(),
                sha256(ffprobe.read_bytes()).hexdigest(),
                "authored_fixture_decode",
                None,
                (sha256(authored).hexdigest(),),
            )
            approval = envelope(TOOL_APPROVAL, asdict(policy))
            trusted = sha256(approval).hexdigest()
            details = {
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 10,
                        "height": 8,
                        "pix_fmt": "yuv420p",
                    }
                ]
            }
            replies = [
                (b"ffmpeg version test-build\n", b""),
                (b"ffprobe version test-build\n", b""),
                (json.dumps(details).encode(), b""),
                (
                    bytes([17]) * (10 * 8 * 3),
                    b"config in time_base: 1/90000\n n: 0 pts: 0 pts_time:0\n",
                ),
            ]
            with patch("backend.external_codec._run", side_effect=replies) as mock:
                report = convert(
                    video,
                    root / "verified",
                    ffmpeg,
                    ffprobe,
                    approval,
                    trusted,
                    kind="mp4",
                    color="bt709-limited",
                    frames=1,
                )
                self.assertIn("file,pipe", mock.call_args.args[0])
                self.assertIn("-copyts", mock.call_args.args[0])
            self.assertEqual(report.frames[0].pts_us, 0)
            self.assertEqual(
                report.frames[0].rgb_sha256,
                sha256((root / "verified" / "frame-00.ppm").read_bytes()).hexdigest(),
            )
            ffprobe.write_bytes(b"changed")
            with self.assertRaisesRegex(ResearchError, "external_decoder_identity"):
                convert(
                    video,
                    root / "rejected",
                    ffmpeg,
                    ffprobe,
                    approval,
                    trusted,
                    kind="mp4",
                    color="bt709-limited",
                    frames=1,
                )
            self.assertFalse((root / "rejected").exists())
