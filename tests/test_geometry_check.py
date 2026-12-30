"""The check refuses scenery without food and accepts a sound model, on an authored scene."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

READY = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "scipy", "xatlas"))
ROOT = Path(__file__).resolve().parent.parent
KNOWN_FAILURE = ROOT / ".local/menuar-data/engine-runs/product-check/2026-12-30/replay"
LINKED = {"input_images": 12, "registered": 12, "reprojection_px": 0.8}


def ball(radius=1.0, centre=(0, 0, 0), keep=None, count=40):
    """Closed UV sphere, or the part of it whose corners satisfy ``keep``."""
    turn, tilt = np.meshgrid(np.linspace(0, 2 * np.pi, count), np.linspace(0, np.pi, count))
    points = np.stack([np.sin(tilt) * np.cos(turn), np.cos(tilt), np.sin(tilt) * np.sin(turn)], -1)
    index = np.arange(count * count).reshape(count, count)
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, :-1], index[1:, 1:]
    faces = np.concatenate(
        [np.stack([a, b, c], -1).reshape(-1, 3), np.stack([b, d, c], -1).reshape(-1, 3)]
    )
    verts = points.reshape(-1, 3) * radius + centre
    if keep is not None:
        faces = faces[keep(verts)[faces].all(axis=1)]
    return verts, faces


def cloth(up, inner, outer, count=60):
    """Flat ring at the height of the table, open where the food stands."""
    side = np.cross(up, [0, 0, 1.0])
    side /= np.linalg.norm(side)
    other = np.cross(side, up)
    turn = np.linspace(0, 2 * np.pi, count)
    ring = np.cos(turn)[:, None] * side + np.sin(turn)[:, None] * other
    verts = np.concatenate([r * ring - up for r in np.linspace(inner, outer, 8)])
    index = np.arange(len(verts)).reshape(8, count)
    a, b, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, :-1], index[1:, 1:]
    return verts, np.concatenate(
        [np.stack([a, b, c], -1).reshape(-1, 3), np.stack([b, d, c], -1).reshape(-1, 3)]
    )


def join(*meshes):
    verts, faces, start = [], [], 0
    for v, f in meshes:
        verts.append(v)
        faces.append(f + start)
        start += len(v)
    return np.concatenate(verts), np.concatenate(faces)


@unittest.skipUnless(READY, "install the engines profile")
class GeometryCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ai.geometry_check import Camera
        from tests.test_outline_hull import scene

        views, outlines, _, cls.up = scene(12)
        cls.cameras = [Camera(v.name, v.image, v.K, v.R, v.t) for v in views]
        cls.outlines = outlines

    def judge(self, mesh, masks=None, facts=LINKED, engine="some-engine", second=(), use=None):
        from ai.geometry_check import CODES, compare

        use = list(range(12)) if use is None else use
        masks = self.outlines if masks is None else masks
        cutters = (lambda images: [masks[i] for i in use], *second)
        cameras = [self.cameras[i] for i in use]
        result = compare(*mesh, cameras, facts=facts, engine=engine, segment=cutters, up=self.up)
        self.assertIn(result["status"], CODES)
        json.dumps(result, allow_nan=False)
        if result["status"] == "passed":  # what the product server relies on
            self.assertEqual(result["reasons"], [])
            self.assertNotIn("failed", [c["status"] for c in result["checks"]])
        return result

    def test_a_sound_model_passes(self):
        result = self.judge(ball())
        self.assertEqual(result["status"], "passed", result["checks"])
        self.assertGreater(result["metrics"]["silhouette_iou_median"], 0.95)

    def test_tablecloth_around_an_empty_middle_is_background_only(self):
        result = self.judge(cloth(self.up, 1.6, 3.5))
        self.assertEqual((result["status"], result["reason"]), ("failed", "background_only"))
        self.assertIn("no_food_geometry", result["reasons"])
        self.assertIn("excessive_background", result["reasons"])

    def test_food_with_a_large_piece_of_table_is_refused(self):
        result = self.judge(join(ball(), cloth(self.up, 0.2, 3.0)))
        self.assertEqual((result["status"], result["reason"]), ("failed", "excessive_background"))

    def test_a_small_part_of_the_food_is_refused(self):
        result = self.judge(ball(keep=lambda v: v @ self.up > 0.45))
        self.assertEqual(result["status"], "failed")
        self.assertIn("insufficient_food_coverage", result["reasons"])

    def test_a_missing_piece_is_refused_even_if_some_outlines_miss_it_too(self):
        """Real case: a bun without its top passed, as the cutter had lost it in some photos."""
        side = np.cross(self.up, [0, 0, 1.0])
        side /= np.linalg.norm(side)
        bitten = ball(keep=lambda v: v @ (self.up + side) < 0.75, count=60)
        result = self.judge(bitten)
        self.assertEqual(
            (result["status"], result["reason"]), ("failed", "insufficient_food_coverage")
        )
        masks = [m.copy() for m in self.outlines]
        for k in (2, 7):
            rows = np.nonzero(masks[k].any(axis=1))[0]
            masks[k][: int(rows[0] + 0.3 * len(rows))] = False
        self.assertEqual(self.judge(bitten, masks)["status"], "failed")
        whole = self.judge(ball(), masks)
        self.assertEqual(whole["status"], "passed", whole["checks"])

    def test_table_that_the_cutter_took_for_food_is_not_missing(self):
        """Real case: a sound burger was refused, as the outlines held a strip of tablecloth."""
        import cv2

        slab = np.vstack([cloth(self.up, 0.0, 1.0)[0] - depth * self.up for depth in (0, 0.2)])
        masks = []
        for camera, food in zip(self.cameras, self.outlines, strict=True):
            uv, _ = camera.project(slab)
            strip = food.astype(np.uint8)
            cv2.fillConvexPoly(strip, cv2.convexHull(np.rint(uv).astype(np.int32)), 1)
            masks.append(strip > 0)
        result = self.judge(ball(), masks)
        self.assertEqual(result["status"], "passed", result["checks"])
        self.assertGreater(result["metrics"]["table_under_food"], 0.05)
        without_base = ball(keep=lambda v: v @ self.up > -0.2, count=60)
        for outlines in (self.outlines, masks):
            result = self.judge(without_base, outlines)
            self.assertIn("insufficient_food_coverage", result["reasons"], result["metrics"])

    def test_a_model_beside_the_food_is_refused(self):
        self.assertEqual(self.judge(ball(centre=2.6 * self.up))["status"], "failed")

    def test_photos_from_one_side_cannot_vouch_for_the_other_side(self):
        """Real case: a burger filmed from one side came out twice as long and fitted all photos."""
        result = self.judge(ball(), use=[10, 11, 0, 1, 2])
        self.assertEqual(
            (result["status"], result["reason"]), ("failed", "insufficient_view_coverage")
        )
        self.assertAlmostEqual(result["metrics"]["side_gap_degrees"], 240, delta=12)
        barely = self.judge(ball(), use=[0, 1, 3, 4, 6, 7, 9])
        self.assertEqual(barely["status"], "passed", barely["checks"])
        self.assertIn("one_side_barely_photographed", barely["warnings"])

    def test_loose_parts_only_warn(self):
        loose = [ball(0.25, 2.4 * np.array(d)) for d in ((0, 0, 1.0), (0, 0, -1.0))]
        result = self.judge(join(ball(), *loose))
        self.assertEqual(result["status"], "passed", result["checks"])
        self.assertIn("floating_fragments", result["warnings"])
        state = {c["id"]: c["status"] for c in result["checks"]}
        self.assertEqual(state["floating_parts"], "warning")

    def test_empty_broken_and_degenerate_meshes_are_invalid(self):
        verts, faces = ball()
        endless = np.where(np.arange(len(verts))[:, None] == 5, np.nan, verts)
        for mesh in (
            (np.zeros((0, 3)), np.zeros((0, 3), int)),
            (endless, faces),
            (verts, faces + len(verts)),
            (verts, np.repeat(faces[:, :1], 3, axis=1)),
            (verts, faces[:10]),
        ):
            result = self.judge(mesh)
            self.assertEqual((result["status"], result["reason"]), ("failed", "invalid_mesh"))

    def test_few_linked_photos_fail_and_unknown_ones_never_pass_silently(self):
        few = self.judge(ball(), facts=LINKED | {"registered": 5})
        self.assertEqual(few["reason"], "insufficient_camera_registration")
        blurred = self.judge(ball(), facts=LINKED | {"reprojection_px": 6.0})
        self.assertEqual(blurred["reason"], "insufficient_camera_registration")
        state = {c["id"]: c["status"] for c in self.judge(ball(), facts={})["checks"]}
        self.assertEqual(state["camera_registration"], "unknown")
        assumed = self.judge(ball(), facts={}, engine="plate-orbit-v1")
        self.assertIn("cameras_assumed", assumed["warnings"])

    def test_weakly_linked_cameras_are_never_confirmed(self):
        result = self.judge(ball(), facts=LINKED | {"warnings": ["photos_weakly_linked"]})
        self.assertEqual(
            (result["status"], result["reason"]), ("unverified", "cameras_weakly_linked")
        )

    def test_a_few_wrong_outlines_are_dropped(self):
        whole = np.ones_like(self.outlines[0])
        whole[:20] = False
        masks = [whole if k in (1, 6) else m for k, m in enumerate(self.outlines)]
        result = self.judge(ball(), masks)
        self.assertEqual(result["status"], "passed", result["checks"])
        self.assertEqual(result["metrics"]["food_masks_used"], 10)

    def test_outlines_that_cannot_judge_leave_the_model_unverified(self):
        nothing = [np.zeros_like(m) for m in self.outlines]
        rng = np.random.default_rng(1)
        moved = [np.roll(m, rng.integers(60, 180, 2), (0, 1)) for m in self.outlines]
        for masks in (nothing, moved):
            for engine in ("colmap-surface-v2", "outline-hull-v1"):
                result = self.judge(ball(), masks, engine=engine)
                self.assertEqual(
                    (result["status"], result["reason"]), ("unverified", "food_masks_unavailable")
                )
        again = self.judge(ball(), nothing, second=(lambda images: self.outlines,))
        self.assertEqual(again["status"], "passed")

    def test_the_cutter_whose_outlines_explain_more_photos_decides(self):
        """Real case: on a plate the first cutter kept only the bun in half of the photos."""
        rows = np.arange(240)[:, None]
        middle = [np.nonzero(m)[0].mean() for m in self.outlines]
        halves = [m & (rows < at) for m, at in zip(self.outlines, middle, strict=True)]
        mixed = [
            h if k % 2 else m for k, (h, m) in enumerate(zip(halves, self.outlines, strict=True))
        ]
        result = self.judge(ball(), mixed, second=(lambda images: self.outlines,))
        self.assertEqual(result["status"], "passed", result["checks"])
        self.assertEqual(result["metrics"]["food_masks_used"], 12)

    def test_a_broken_run_is_unverified_and_never_raises(self):
        from ai.geometry_check import check_run, main

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "engine").mkdir()
            result = check_run(Path(folder), "engine")
            self.assertEqual((result["status"], result["reason"]), ("unverified", "check_error"))
            self.assertEqual(main([folder, "engine"]), 3)
            saved = json.loads((Path(folder) / "engine/geometry-check.json").read_text("utf-8"))
            self.assertEqual(saved["status"], "unverified")

    @unittest.skipUnless(KNOWN_FAILURE.is_dir(), "the preserved failed run is private and local")
    def test_the_original_false_success_is_refused(self):
        from ai.geometry_check import check_run

        result = check_run(KNOWN_FAILURE / "known-failure-colmap", "colmap-surface-v2")
        self.assertEqual((result["status"], result["reason"]), ("failed", "background_only"))
        self.assertEqual(result["metrics"]["triangles"], 21_816)


if __name__ == "__main__":
    unittest.main()
