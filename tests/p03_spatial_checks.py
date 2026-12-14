"""Torch-based geometry checks executed in their own resource domain."""

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from math import cos, dist, radians, sin
from pathlib import Path
from random import Random
from struct import pack
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zlib import crc32

import torch
from fastapi.testclient import TestClient
from torch.nn import functional

from ai.contracts.core import ContractError
from ai.contracts.spatial import LengthUnit
from ai.incremental import describe, extend_cloud, match_descriptors, reconstruct_sequence
from ai.multiview import CalibratedImage, match_features, reconstruct_pair, refine_cloud
from ai.multiview_fixture import CENTRES, F, H, W, execute, fixture, project
from backend.app import create_app
from backend.errors import Fault
from backend.services import Service
from backend.spatial_study import PAIR_PREVIEW, Asset, main, preflight_study, run_study
from backend.spatial_study_demo import build
from backend.stage09_worker import upload_command
from backend.storage import ArtifactStore


class MultiViewTests(unittest.TestCase):
    def setUp(self):
        count = torch.get_num_threads()
        torch.set_num_threads(1)
        self.addCleanup(torch.set_num_threads, count)
        self.images, *_ = fixture()

    def test_pixels_to_refined_cloud_with_independent_references(self):
        initial, revised, _, _, evidence = execute()
        self.assertGreaterEqual(len(initial.tracks), 35)
        self.assertGreaterEqual(evidence["three_view_verified"], 35)
        self.assertEqual(len(revised.tracks), len(initial.tracks))
        self.assertLess(evidence["max_independent_point_error_scene_units"], 0.01)
        self.assertLess(evidence["max_independent_camera_centre_error_scene_units"], 0.01)
        self.assertLess(evidence["max_reprojection_px"], 0.1)
        self.assertIn(f"element vertex {len(revised.tracks)}".encode(), revised.ply())
        self.assertEqual(revised.poses[0].session.unit, LengthUnit.SCENE)
        self.assertEqual(
            revised.tracks[0].point.original_views, tuple(x.source for x in self.images)
        )
        self.assertEqual(
            revised.tracks[0].point.calibration,
            tuple(x.intrinsics.calibration for x in self.images),
        )

    def test_pose_and_increment_reject_incorrect_correspondences(self):
        rng = Random(42)
        points = [
            (rng.uniform(-2, 2), rng.uniform(-1.6, 1.6), rng.uniform(-13, -6)) for _ in range(40)
        ]
        angle = 0.13
        second_centre = (1.0, 0.0, 0.0)
        third_centre = (0.43, 0.42, 0.22)

        def turned(point, centre):
            x, y, z = [a - b for a, b in zip(point, centre, strict=True)]
            x, z = cos(angle) * x + sin(angle) * z, -sin(angle) * x + cos(angle) * z
            return W / 2 - F * x / z, H / 2 + F * y / z

        left = tuple(project(point, (0, 0, 0)) for point in points)
        second = tuple(turned(point, second_centre) for point in points)
        second = second[:34] + second[35:] + second[34:35]
        cloud = reconstruct_pair(
            *self.images[:2], tuple(zip(left, second, strict=True)), session_id="rotated"
        )
        self.assertEqual(len(cloud.tracks), 34)
        self.assertLess(dist(cloud.poses[1].translation, second_centre), 1e-6)
        index = dict(zip(left, points, strict=True))
        observations = [
            (i, turned(index[t.pixels[0]], third_centre)) for i, t in enumerate(cloud.tracks)
        ]
        observations[0] = (0, (5.0, 6.0))
        revised = refine_cloud(cloud, self.images[2], observations)
        self.assertLess(dist(revised.poses[2].translation, third_centre), 1e-6)
        self.assertEqual(revised.tracks[0], cloud.tracks[0])
        for before, after in zip(cloud.tracks[1:], revised.tracks[1:], strict=True):
            self.assertEqual(len(after.pixels), 3)
            self.assertLess(dist(after.point.position, index[before.pixels[0]]), 1e-6)

    def test_ambiguous_features_duplicate_inputs_and_degenerate_pairs_fail(self):
        blank = torch.zeros((H, W))
        self.assertEqual(match_features(blank, blank), ())
        with self.assertRaisesRegex(ContractError, "finite intensities"):
            match_features(blank * float("nan"), blank)
        with self.assertRaisesRegex(ContractError, "bounded grayscale"):
            match_features(torch.zeros((3, H, W)), blank)
        first, second, _ = self.images
        matched = tuple(((float(x), 20.0), (float(x), 20.0)) for x in range(10, 30))
        with self.assertRaisesRegex(ContractError, "duplicate image content"):
            reconstruct_pair(
                first, replace(second, source=first.source), matched, session_id="duplicate"
            )
        with self.assertRaisesRegex(ContractError, "duplicate matches"):
            reconstruct_pair(first, second, matched[:-1] + matched[:1], session_id="duplicate")
        with self.assertRaisesRegex(ContractError, "geometrically consistent"):
            reconstruct_pair(first, second, matched, session_id="degenerate")

    def test_gradient_patch_matches_under_rotation_and_exposure_change(self):
        _, rasters, *_ = fixture()
        first = rasters[0]
        x = torch.arange(W, dtype=torch.float32)
        y = torch.arange(H, dtype=torch.float32)
        gy, gx = torch.meshgrid(y, x, indexing="ij")
        cx, cy = (W - 1) / 2, (H - 1) / 2
        angle = radians(10)
        c, s = cos(angle), sin(angle)
        sx, sy = c * (gx - cx) + s * (gy - cy), -s * (gx - cx) + c * (gy - cy)
        grid = torch.stack((2 * sx / (W - 1), 2 * sy / (H - 1)), dim=-1)
        second = functional.grid_sample(first[None, None], grid[None], align_corners=True)[0, 0]
        second = 0.64 * second + 0.21
        pairs = match_descriptors(describe(first), describe(second))
        correct = sum(
            dist((c * (u - cx) - s * (v - cy) + cx, s * (u - cx) + c * (v - cy) + cy), mapped) <= 3
            for (u, v), mapped in pairs
        )
        self.assertGreaterEqual(correct, 35)
        self.assertGreaterEqual(correct / len(pairs), 0.7)

    def test_new_camera_bundle_keeps_prior_gauge_and_rejects_outliers(self):
        initial, correct, *_ = execute()
        rng = Random(989)
        noisy = [
            (
                i,
                (
                    t.pixels[-1][0] + rng.uniform(-0.5, 0.5),
                    t.pixels[-1][1] + rng.uniform(-0.5, 0.5),
                ),
            )
            for i, t in enumerate(correct.tracks)
        ]
        noisy[0] = (0, (7.0, 8.0))
        result = extend_cloud(initial, correct.images[-1], noisy)
        self.assertEqual(result.cloud.poses[:2], initial.poses)
        self.assertLess(dist(result.cloud.poses[-1].translation, CENTRES[-1]), 0.12)
        self.assertGreaterEqual(result.rejected_observations, 1)
        self.assertIsNotNone(result.bundle_cost_before)
        self.assertLess(result.bundle_cost_after, result.bundle_cost_before)
        self.assertEqual(result.cloud.tracks[0], initial.tracks[0])

    def test_failed_view_does_not_poison_a_later_increment(self):
        images, rasters, *_ = fixture()
        blank = torch.zeros_like(rasters[2])
        absent = CalibratedImage(
            "blank", replace(images[2].source, sha256="f" * 64), images[2].intrinsics
        )
        rejected = []
        output = reconstruct_sequence(
            (*images[:2], absent, images[2]),
            (*rasters[:2], blank, rasters[2]),
            session_id="rejection",
            rejected=rejected,
        )
        self.assertEqual([len(row.cloud.images) for row in output], [2, 3])
        self.assertEqual(rejected[0]["image_id"], "blank")
        self.assertEqual(output[-1].cloud.images[-1], images[2])

    def test_five_views_grow_cloud_and_publish_private_revisions(self):
        with TemporaryDirectory() as directory:
            settings, receipt, release, token = build(
                Path(directory) / "authored", "http://127.0.0.1"
            )
            self.assertEqual([r["revision"] for r in receipt["revisions"]], [2, 3, 4, 5])
            self.assertEqual(receipt["geometry"]["surface"], "unknown")
            self.assertEqual(receipt["physical_scale"], "unknown")
            service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
            self._check_preflight(settings, service, release, token, receipt)
            pair = release.model_copy(update={"views": release.views[:2], "study_id": uuid4().hex})
            with self.assertRaisesRegex(Fault, "release_view_count"):
                preflight_study(service, token, pair, authored=True)
            pair = pair.model_copy(update={"schema_id": PAIR_PREVIEW})
            proof = run_study(
                service,
                token,
                pair,
                sha256(pair.model_dump_json().encode()).hexdigest(),
                authored=True,
            )
            self.assertEqual([item["revision"] for item in proof["revisions"]], [2])
            self.assertEqual(proof["study_mode"], "calibrated_pair_preview")
            self.assertEqual(proof["physical_scale"], "unknown")
            with self.assertRaisesRegex(Fault, "classification_forbidden"):
                run_study(service, token, release, receipt["release_sha256"])
            expired = datetime.now(UTC) - timedelta(seconds=1)
            with self.assertRaisesRegex(Fault, "release_inactive"):
                run_study(
                    service,
                    token,
                    release.model_copy(update={"expires_at": expired}),
                    receipt["release_sha256"],
                    authored=True,
                )
            bad = release.views[0].model_copy(update={"original_sha256": "0" * 64})
            with self.assertRaisesRegex(Fault, "capture_mismatch"):
                run_study(
                    service,
                    token,
                    release.model_copy(update={"views": [bad, *release.views[1:]]}),
                    receipt["release_sha256"],
                    authored=True,
                )
            with TestClient(
                create_app(settings), base_url="http://127.0.0.1", client=("127.0.0.1", 50042)
            ) as client:
                page = client.get("/ai/studio/spatial-studies/" + receipt["study_id"])
                self.assertEqual(page.status_code, 200)
                self.assertIn("Authored engineering fixture", page.text)
                study = "/api/v1/workspace/research/spatial-studies/" + receipt["study_id"]
                self.assertEqual(client.get(study).status_code, 409)
                grants = client.app.state.local_workspace
                control = {"X-Workspace-Context": grants.get("control").context}
                research = {"X-Workspace-Context": grants.get("research").context}
                self.assertEqual(
                    client.get(study + "/revisions/5", headers=control).status_code, 409
                )
                before = client.get(study + "/revisions/2", headers=research).json()
                after = client.get(study + "/revisions/5", headers=research).json()
                self.assertEqual(after["parent"], receipt["revisions"][2]["snapshot"])
                self.assertGreater(len(after["tracks"]), len(before["tracks"]) + 20)
                self.assertTrue(any(t["view_indices"] == [2, 3] for t in after["tracks"]))
                ranking = after["next_views"]
                self.assertGreaterEqual(len(ranking), 2)
                self.assertIsNotNone(ranking[0]["heuristic_score"])
                self.assertEqual(ranking[0]["objectives"]["utility"]["knowledge"], "unknown")
                self.assertEqual(
                    ranking[0]["objectives"]["objectives"]["scale_gain"]["knowledge"], "unknown"
                )
                item = receipt["captures"][0]
                source = client.get(study + "/images/" + item["capture_id"], headers=research)
                self.assertEqual(sha256(source.content).hexdigest(), item["original"]["sha256"])
                with self.assertRaisesRegex(Fault, "spatial_study_custody_required"):
                    service.read(
                        token,
                        release.scope,
                        lambda records: records.download(
                            receipt["revisions"][-1]["snapshot"]["identifier"]
                        ),
                        private=True,
                    )

    def _check_preflight(self, settings, service, release, token, receipt):
        # Exercise the private CLI schema using authored inputs in a disposable test store.
        private = release.model_copy(update={"classification": "private_calibrated_food"})
        raw = private.model_dump_json().encode("utf-8")
        release_path = settings.root / "test-private-release.json"
        release_path.write_bytes(raw)
        digest = sha256(raw).hexdigest()
        env = {
            "MENUAR_DATA_DIR": str(settings.root),
            "MENUAR_ACCESS_TOKEN": token,
            "MENUAR_P03_APPROVED_SHA256": digest,
        }
        stdout = io.StringIO()
        with (
            patch("os.environ", env),
            patch("sys.argv", ["spatial_study", str(release_path), "--check-only"]),
            patch("backend.spatial_study.run_study", side_effect=AssertionError("reconstruction")),
            patch.object(Service, "write", side_effect=AssertionError("workspace write")),
            redirect_stdout(stdout),
        ):
            main()
            env["MENUAR_P03_APPROVED_SHA256"] = "0" * 64
            stderr = io.StringIO()
            with redirect_stderr(stderr), self.assertRaises(SystemExit) as failure:
                main()
            self.assertEqual(failure.exception.code, 2)
            self.assertEqual(stderr.getvalue().strip(), "spatial_study_preflight_blocked")
        self.assertEqual(
            json.loads(stdout.getvalue()),
            {
                "classification": "private_calibrated_food",
                "release_sha256": digest,
                "status": "inputs_verified",
                "views": [{"width_px": W, "height_px": H, "channels": 1}] * len(release.views),
            },
        )
        self.assertNotIn(token, stdout.getvalue())

        original = receipt["captures"][0]["original"]["identifier"]

        def stage(records):
            data, _ = records.download(original)
            text = b"tEXtComment\0Duplicate calibrated pixels"
            chunk = pack(">I", len(text) - 4) + text + pack(">I", crc32(text))
            derivatives = (data[:-12] + chunk + data[-12:], data[:-1] + bytes([data[-1] ^ 1]))
            return [
                records.upload(upload_command(body, kind="image", mime="image/png"))
                for body in derivatives
            ] + [records.upload(upload_command(b"{}", kind="manifest"))]

        duplicate, corrupt, calibration = service.write(
            token, release.scope, "p03.test-preflight", "1" * 32, {}, stage, private=True
        )
        for label, field, artifact in (
            ("duplicate_calibrated_pixels", "calibrated_png", duplicate),
            ("invalid_calibrated_png", "calibrated_png", corrupt),
            ("invalid_calibration", "calibration", calibration),
        ):
            with self.subTest(label=label):
                ref = Asset(identifier=artifact["id"], sha256=artifact["sha256"])
                altered = release.views[1].model_copy(update={field: ref})
                change = release.model_copy(
                    update={"views": [release.views[0], altered, *release.views[2:]]}
                )
                with self.assertRaisesRegex(Fault, label):
                    preflight_study(service, token, change, authored=True)
                if label == "duplicate_calibrated_pixels":
                    with self.assertRaisesRegex(Fault, label):
                        run_study(service, token, change, receipt["release_sha256"], authored=True)
