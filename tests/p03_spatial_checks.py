"""Torch-based geometry checks executed in their own resource domain."""

import unittest
from dataclasses import replace
from math import cos, dist, sin
from random import Random

import torch

from ai.contracts.core import ContractError
from ai.contracts.spatial import LengthUnit
from ai.multiview import match_features, reconstruct_pair, refine_cloud
from ai.multiview_fixture import F, H, W, execute, fixture, project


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
