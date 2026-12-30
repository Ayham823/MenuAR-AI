"""outline-hull-v2 on an authored scene: a smooth ball without a single linked point on it."""

import importlib.util
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

READY = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "scipy", "xatlas"))
NONE = np.zeros((0, 3))


@unittest.skipUnless(READY, "install the engines profile")
class OutlineHullV2Test(unittest.TestCase):
    def setUp(self):
        from ai.outline_hull_v2 import Options
        from tests.test_outline_hull import scene

        self.views, self.outlines, cloud, self.up = scene(12)
        self.cloud = cloud | {"food": NONE}
        self.options = Options(voxels=48, faces=4000, texture_size=256)

    def build(self, **changes):
        from ai.outline_hull_v2 import build

        given = {"views": self.views, "outlines": self.outlines, "cloud": self.cloud} | changes
        held_out = given.pop("held_out", ())
        return build(*given.values(), self.options, held_out)

    def reason(self, **changes):
        from ai.outline_hull_v2 import Failed

        with self.assertRaises(Failed) as stop:
            self.build(**changes)
        return str(stop.exception)

    def test_smooth_food_without_points_gives_a_closed_model(self):
        held_out = [self.views[4].name, self.views[9].name]
        summary, mesh = self.build(held_out=held_out)
        self.assertEqual(summary["food_points"], 0)
        self.assertEqual((summary["photos_used"], summary["photos_held_out"]), (10, 2))
        self.assertGreater(summary["held_out"]["outline_iou_lowest"], 0.85)
        self.assertEqual(summary["support"]["method"], "level_photos_and_points")
        self.assertEqual(summary["estimated"], ["base_height_estimated"])
        verts = mesh["positions"]
        size = np.ptp(verts, axis=0)
        self.assertTrue(np.all(np.abs(size - 2) < 0.35), size)
        self.assertAlmostEqual(float(verts[:, 1].min()), 0, delta=0.08)
        weld = np.unique(np.round(verts, 6), axis=0, return_inverse=True)[1].ravel()[mesh["faces"]]
        edges = np.sort(weld[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), axis=1)
        counts = np.unique(edges, axis=0, return_counts=True)[1]
        self.assertTrue((counts == 2).all(), "the mesh has open edges")

    def test_up_comes_from_the_level_of_the_phone_and_not_from_a_wrinkled_cloth(self):
        from ai.outline_hull_v2 import level, support

        self.assertGreater(level(self.views) @ self.up, 0.9999)
        rng = np.random.default_rng(2)
        side = np.cross(self.up, [0, 0, 1.0])
        slope = self.cloud["other"] + 0.2 * (self.cloud["other"] @ side)[:, None] * self.up
        cloth = slope + rng.normal(0, 0.05, (len(slope), 1)) * self.up
        found = support(self.views, cloth, np.zeros(3), 1.4, self.options)
        self.assertGreater(found["up"] @ self.up, 0.9999)
        self.assertAlmostEqual(found["table"], -1, delta=0.35)
        bare = support(self.views, NONE, np.zeros(3), 1.4, self.options)
        self.assertEqual((bare["method"], bare["table"]), ("level_photos", None))

    def test_a_phone_turned_between_photos_falls_back_to_the_table(self):
        from ai.outline_hull_v2 import support
        from ai.surface import View

        quarter = np.array([[0, -1.0, 0], [1, 0, 0], [0, 0, 1]])
        turned = [
            View(v.name, v.image, v.K, quarter @ v.R if k % 2 else v.R, v.t)
            for k, v in enumerate(self.views)
        ]
        for view, old in zip(turned, self.views, strict=True):
            view.t = -view.R @ old.centre
        found = support(turned, self.cloud["other"], np.zeros(3), 1.4, self.options)
        self.assertEqual(found["method"], "linked_points")
        self.assertGreater(found["up"] @ self.up, 0.999)

    @unittest.skipUnless(importlib.util.find_spec("pycolmap"), "install the engines profile")
    def test_many_linked_photos_are_thinned_to_an_even_spread(self):
        import pycolmap

        from ai.outline_hull_v2 import facts, hold, thin_out

        rows = [f"{k + 1} 1 0 0 0 {-k} 0 0 1 f{k:02d}.jpg\n\n" for k in range(21)]
        with tempfile.TemporaryDirectory() as folder:
            for name, text in {
                "cameras.txt": "1 PINHOLE 640 480 500 500 320 240\n",
                "images.txt": "".join(rows),
                "points3D.txt": "",
            }.items():
                (Path(folder) / name).write_text(text, "utf-8")
            model = pycolmap.Reconstruction(folder)
        self.assertEqual(facts({3: model})[0]["registered"], 21)
        self.assertEqual(hold(model), 0)
        thin_out(model, 30)
        self.assertEqual(model.num_reg_images(), 21)
        thin_out(model, 5)
        places = sorted(model.images[i].projection_center()[0] for i in model.reg_image_ids())
        np.testing.assert_allclose(places, [0, 5, 10, 15, 20], atol=1e-9)

    def test_splinters_above_the_food_are_removed(self):
        from ai.outline_hull_v2 import without_fins

        grid = np.stack(np.meshgrid(*[np.arange(60)] * 3, indexing="ij"), -1)
        body = 18.0 - np.linalg.norm(grid - [30, 25, 30], axis=-1)
        fin = np.minimum(1.0 - np.abs(grid[..., 0] - 30), 8.0 - np.abs(grid[..., 1] - 48))
        fin = np.minimum(fin, 6.0 - np.abs(grid[..., 2] - 30))
        cut, share = without_fins(np.maximum(body, fin), 1.0, 5.0)
        self.assertGreater(share, 0)
        self.assertEqual(int((cut[:, 47:] > 0).sum()), 0)
        kept = (cut > 0) & (body > 0)
        self.assertGreater(kept.sum(), 0.99 * (body > 0).sum())

    def test_wrong_outlines_are_dropped_and_named(self):
        whole = np.ones_like(self.outlines[0])
        whole[:20] = False
        outlines = [whole if k == 3 else o for k, o in enumerate(self.outlines)]
        summary, _ = self.build(outlines=outlines)
        self.assertEqual(summary["photos_dropped"], [self.views[3].name])

    def test_without_low_photos_the_top_is_marked_as_estimated(self):
        self.options = replace(self.options, low_angle=0.0, looks=0)
        summary, _ = self.build()
        self.assertIn("top_shape_estimated", summary["estimated"])
        self.assertGreater(summary["camera_elevation_lowest_deg"], 0)

    def test_a_slab_of_table_under_the_food_is_cut_off(self):
        """Real case: a layer of yellow tablecloth stayed under a burger."""
        from ai.outline_hull_v2 import table_layers
        from tests.test_outline_hull import scene

        views, _, _, _ = scene(12, tilt=0.0)
        size, origin = 0.05, np.full(3, -1.5)
        x, y, z = np.moveaxis(np.indices((60, 60, 60)) * size - 1.5, 0, 0)
        ball = 1.0 - np.sqrt(x**2 + y**2 + z**2)
        slab = np.minimum(1.2 - np.hypot(x, z), 0.15 - np.abs(y + 0.95))
        self.assertEqual(table_layers(ball, origin, size, views, self.options), 0)
        cut = table_layers(np.maximum(ball, slab), origin, size, views, self.options)
        self.assertAlmostEqual(cut * size, 0.3, delta=0.11)

    def test_a_part_that_a_few_outlines_miss_comes_back(self):
        """Real case: glare hid the top of a bun in 4 of 40 photos and the model lost that part."""
        from ai.outline_hull_v2 import overlap, second_look

        outlines = [o.copy() for o in self.outlines]
        for k in (2, 7):
            rows = np.nonzero(outlines[k].any(axis=1))[0]
            outlines[k][: int(rows[0] + 0.3 * len(rows))] = False
            self.assertLess(overlap(outlines[k], self.outlines[k]), 0.85)
        fixed, changed = second_look(self.views, outlines, self.options)
        self.assertGreaterEqual(changed, 2)
        for k in (2, 7):
            self.assertGreater(overlap(fixed[k], self.outlines[k]), 0.95)
        others = [overlap(a, b) for a, b in zip(fixed, self.outlines, strict=True)]
        self.assertGreater(min(others), 0.93)

    def test_photos_from_one_side_or_without_outlines_say_why_they_fail(self):
        same = [self.views[0]] * 12
        self.assertEqual(
            self.reason(views=same, outlines=[self.outlines[0]] * 12), "views_too_similar"
        )
        half = {"views": self.views[:6], "outlines": self.outlines[:6]}
        self.assertEqual(self.reason(**half), "insufficient_view_coverage")
        nothing = [np.zeros_like(o) for o in self.outlines]
        self.assertEqual(self.reason(outlines=nothing), "too_few_usable_outlines")

    def test_fewer_photos_allow_fewer_misses(self):
        from ai.outline_hull_v2 import allowed_misses

        self.assertEqual([allowed_misses(n) for n in (6, 8, 20, 40)], [0, 1, 2, 3])


if __name__ == "__main__":
    unittest.main()
