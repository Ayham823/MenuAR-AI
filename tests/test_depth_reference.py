import unittest
from importlib.util import find_spec

import numpy as np

from ai import depth_reference as dr


def slab(height, half=0.05, z=0.4):
    """A square slab on the plane ``z``, seen from straight above."""
    v = np.array([[x, y, z - height] for x in (-half, half) for y in (-half, half)])
    return v, np.array([[0, 1, 2], [1, 3, 2]])


def scene(height=0.03):
    K = np.array([[600.0, 0, 159.5], [0, 600.0, 119.5], [0, 0, 1]])
    blank = dr.Reference(
        np.zeros((240, 320, 3), np.uint8),
        np.full((240, 320), 0.4),
        K,
        np.ones((240, 320), bool),
        np.zeros((240, 320), bool),
    )
    still = (1.0, np.eye(3), np.zeros(3))
    top = dr.model_depth(blank, *slab(height), still)
    food = top > 0
    depth = np.where(food, top, 0.4)
    return dr.Reference(blank.image, depth, K, ~food, food), still


class DepthReferenceTest(unittest.TestCase):
    def test_similarity_recovers_a_known_move_despite_wrong_pairs(self):
        rng = np.random.default_rng(3)
        source = rng.normal(size=(40, 3))
        R = np.linalg.qr(rng.normal(size=(3, 3)))[0]
        R *= np.sign(np.linalg.det(R))
        target = 0.1 * source @ R.T + [0.1, 0.2, 0.4]
        target[:10] += 0.2
        s, found, t, used = dr.robust_similarity(source, target, 0.003)
        self.assertAlmostEqual(s, 0.1, places=6)
        np.testing.assert_allclose(found, R, atol=1e-6)
        self.assertEqual(used.sum(), 30)

    @unittest.skipUnless(find_spec("cv2"), "OpenCV (engines group) is not installed")
    def test_food_points_do_not_change_the_alignment(self):
        ref, _ = scene()
        rng = np.random.default_rng(1)
        uv = np.c_[rng.uniform(0, 319, 400), rng.uniform(0, 239, 400)]
        xyz = dr.rays(ref.K, uv) * 0.4 * 7
        on_food = dr._inside(ref.food, uv)
        first, _ = dr.align(ref, uv, xyz)
        xyz[on_food] += 5
        second, report = dr.align(ref, uv, xyz)
        self.assertAlmostEqual(first[0], 1 / 7, places=5)
        self.assertEqual(first[0], second[0])
        self.assertGreater(report["food_shift_px_median"], 10)

    @unittest.skipUnless(find_spec("cv2"), "OpenCV (engines group) is not installed")
    def test_a_right_model_scores_zero_and_a_low_one_shows_its_bias(self):
        ref, still = scene(0.03)
        right = dr.score(ref, dr.model_depth(ref, *slab(0.03), still))
        self.assertLess(right["median_error_mm"], 0.01)
        self.assertGreater(right["coverage"], 0.99)
        low = dr.score(ref, dr.model_depth(ref, *slab(0.02), still))
        self.assertAlmostEqual(low["bias_mm"], -10, places=1)
        self.assertAlmostEqual(right["volume_above_sheet_ml"]["model"], 300, delta=9)
        self.assertLess(low["volume_above_sheet_ml"]["model"], 210)

    @unittest.skipUnless(find_spec("cv2"), "OpenCV (engines group) is not installed")
    def test_missing_model_counts_as_missing_coverage(self):
        ref, still = scene()
        report = dr.score(ref, np.zeros(ref.depth.shape))
        self.assertEqual(report, {"coverage": 0.0})


if __name__ == "__main__":
    unittest.main()
