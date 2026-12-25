"""Outline hull on an authored scene: a ball on a table seen from all sides."""

import importlib.util
import unittest

import numpy as np

READY = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "scipy", "xatlas"))
RADIUS = 1.0


def scene(count: int = 24, tilt: float = 0.4):
    """Views of a unit ball that touches a tilted table, its outlines and points on both."""
    from ai.surface import View

    rng = np.random.default_rng(0)
    up = np.array([np.sin(tilt), np.cos(tilt), 0.0])
    side = np.array([np.cos(tilt), -np.sin(tilt), 0.0])
    other = np.cross(side, up)
    K = np.array([[300.0, 0, 119.5], [0, 300.0, 119.5], [0, 0, 1]])
    cols, rows = np.meshgrid(np.arange(240), np.arange(240))
    rays = np.stack([(cols - 119.5) / 300, (rows - 119.5) / 300, np.ones_like(cols)], -1)
    rays /= np.linalg.norm(rays, axis=-1, keepdims=True)
    views, outlines = [], []
    for k in range(count):
        turn, height = 2 * np.pi * k / count, np.radians(20 if k % 2 else 55)
        level = np.cos(turn) * side + np.sin(turn) * other
        centre = 5 * (np.cos(height) * level + np.sin(height) * up)
        ahead = -centre / 5
        right = np.cross(ahead, up)
        right /= np.linalg.norm(right)
        R = np.stack([right, np.cross(ahead, right), ahead])
        along = rays @ (R @ -centre)
        food = 25 - along**2 < RADIUS**2
        image = np.zeros((240, 240, 3), np.uint8)
        image[food] = (180, 120, 60)
        views.append(View(f"{k:02d}.jpg", image, K, R, -R @ centre))
        outlines.append(food)
    ball = rng.normal(size=(400, 3))
    ball /= np.linalg.norm(ball, axis=1, keepdims=True)
    flat = rng.uniform(-3, 3, (400, 2))
    table = flat[:, :1] * side + flat[:, 1:] * other - RADIUS * up
    return views, outlines, {"food": ball, "other": table}, up


@unittest.skipUnless(READY, "install the engines profile")
class OutlineHullTest(unittest.TestCase):
    def test_ball_is_closed_upright_and_scored_on_unused_photos(self):
        from ai.outline_hull import Options, build

        views, outlines, cloud, _ = scene()
        held_out = [v.name for v in views[3::4]]
        options = Options(voxels=48, faces=4000, texture_size=256)
        summary, mesh = build(views, outlines, cloud, options, held_out)
        self.assertEqual((summary["photos_used"], summary["photos_held_out"]), (18, 6))
        self.assertGreater(summary["held_out"]["outline_iou_lowest"], 0.9)
        self.assertGreater(summary["held_out"]["psnr_median_db"], 25)
        self.assertLess(summary["point_depth"]["median_share_of_width"], 0.03)
        placed = mesh["positions"]
        self.assertAlmostEqual(float(placed[:, 1].min()), 0, delta=0.08)
        self.assertAlmostEqual(float(placed[:, 1].max()), 2 * RADIUS, delta=0.15)
        corners = placed[mesh["faces"]]
        volume = np.einsum("ij,ij->", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])) / 6
        ball = 4 / 3 * np.pi  # positive: faces look outwards; an outer hull is a little too large
        self.assertGreater(volume, 0.97 * ball)
        self.assertLess(volume, 1.2 * ball)

    def test_a_few_wrong_masks_do_not_cut_the_model(self):
        from ai.outline_hull import Options, carve

        views, outlines, _, _ = scene()
        wrong = [np.zeros_like(o) if k < 3 else o for k, o in enumerate(outlines)]
        low, high = np.full(3, -1.5), np.full(3, 1.5)
        inside = [
            (carve(views, masks, low, high, Options(voxels=24, misses=misses))[0] > 0).sum()
            for masks, misses in ((outlines, 0), (wrong, 3), (wrong, 2))
        ]
        self.assertGreaterEqual(inside[1], inside[0])
        self.assertEqual(inside[2], 0)

    def test_points_that_most_photos_do_not_show_are_left_out(self):
        from ai.outline_hull import Options, carve

        views, outlines, _, _ = scene()
        far = (np.full(3, -4.0), np.full(3, 4.0), Options(voxels=24, misses=0))
        field, low, size = carve(views, outlines, *far)
        kept = np.argwhere(field > 0) * size + low
        self.assertGreater(len(kept), 0)
        self.assertLess(np.linalg.norm(kept, axis=1).max(), 1.5)

    def test_table_is_found_and_needs_points_around_the_food(self):
        from ai.outline_hull import table_up

        views, _, cloud, up = scene()
        found, share = table_up(views, cloud, 0)
        self.assertGreater(found @ up, 0.999)
        self.assertGreater(share, 0.9)
        with self.assertRaises(ValueError):
            table_up(views, cloud | {"other": cloud["other"][:5]}, 0)


if __name__ == "__main__":
    unittest.main()
