"""The experimental check on an authored scene: right models pass, small and large ones do not."""

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

READY = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "scipy", "xatlas"))
LINKED = {"input_images": 12, "registered": 12, "reprojection_px": 0.8}


@unittest.skipUnless(READY, "install the engines profile")
class SheetCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ai.geometry_check import Camera
        from tests.test_outline_hull import scene

        views, cls.outlines, _, cls.up = scene(12)
        cls.cameras = [Camera(v.name, v.image, v.K, v.R, v.t) for v in views]

    def judge(self, mesh, masks=None, facts=LINKED):
        from ai.sheet_check import compare

        masks = iter(self.outlines if masks is None else masks)
        result = compare(*mesh, self.cameras, facts=facts, cut=lambda _: next(masks))
        json.dumps(result, allow_nan=False)
        self.assertIs(result["decides"], False)
        self.assertIs(result["experimental"], True)
        return result

    def test_a_sound_model_passes(self):
        from tests.test_geometry_check import ball

        result = self.judge(ball())
        self.assertEqual((result["status"], result["reasons"]), ("passed", []), result["checks"])

    def test_a_model_that_is_too_small_fails(self):
        from tests.test_geometry_check import ball

        result = self.judge(ball(0.9))
        self.assertEqual(
            (result["status"], result["reason"]), ("failed", "insufficient_food_coverage")
        )

    def test_covering_all_food_by_being_too_large_fails(self):
        from tests.test_geometry_check import ball

        result = self.judge(ball(1.15))
        self.assertGreater(result["metrics"]["food_coverage_low"], 0.99)
        self.assertEqual((result["status"], result["reason"]), ("failed", "model_larger_than_food"))

    def test_photos_without_the_sheet_are_left_out_and_never_guessed(self):
        from tests.test_geometry_check import ball

        some = [m if i < 7 else None for i, m in enumerate(self.outlines)]
        self.assertEqual(self.judge(ball(), some)["metrics"]["photos_with_outline"], 7)
        few = [m if i < 5 else None for i, m in enumerate(self.outlines)]
        for radius in (1.0, 0.5):
            result = self.judge(ball(radius), few)
            self.assertEqual(
                (result["status"], result["reason"]), ("unverified", "sheet_outlines_unavailable")
            )

    def test_a_stray_piece_goes_and_the_edge_of_the_food_stays(self):
        from ai.sheet_check import without_strays
        from tests.test_geometry_check import ball

        food = self.outlines[0]
        stray = food.copy()
        stray[:12, :40] = True
        kept, dropped = without_strays(self.cameras[0], stray, ball()[0])
        self.assertEqual(dropped, 1)
        self.assertTrue((kept == food).all())
        # an outline in one piece is never changed, not even where it leaves the common volume
        kept, dropped = without_strays(self.cameras[0], food, ball(0.5)[0])
        self.assertEqual(dropped, 0)
        self.assertTrue((kept == food).all())

    def test_a_photo_without_a_sheet_gives_no_outline(self):
        from ai.sheet_check import outline

        self.assertIsNone(outline(np.full((320, 240, 3), 200, np.uint8)))

    def test_shared_limits_are_those_of_the_deciding_check(self):
        from dataclasses import asdict

        from ai import geometry_check, sheet_check

        ours = asdict(sheet_check.Limits())
        for name, value in asdict(geometry_check.Limits()).items():
            self.assertEqual(ours[name], value, name)
        self.assertEqual(ours["min_low_cover"], 0.9)

    def test_it_writes_its_own_file_only(self):
        from ai import sheet_check

        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "engine"
            folder.mkdir()
            official = folder / "geometry-check.json"
            official.write_text("untouched")
            with mock.patch("builtins.print"):
                code = sheet_check.main([root, "engine"])
            self.assertEqual(code, 3)
            self.assertEqual(official.read_text(), "untouched")
            self.assertEqual(
                sorted(p.name for p in folder.iterdir()),
                ["experimental-check.json", "geometry-check.json"],
            )
            result = json.loads((folder / "experimental-check.json").read_bytes())
            self.assertEqual((result["status"], result["reason"]), ("unverified", "check_error"))


@unittest.skipUnless(READY, "install the engines profile")
class OutlineReviewTest(unittest.TestCase):
    def test_answers_are_saved_and_drafts_stay(self):
        from evaluation.product.outline_review import Review

        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            (root / "00.jpg").write_bytes(b"photo")
            food = [[0, 0], [50, 0], [50, 40], [25, 60], [0, 40]]
            drafts = root / "drafts.json"
            drafts.write_text(
                json.dumps({"photos": {"a00": {"path": str(root / "00.jpg"), "food": food}}})
            )
            before, target = drafts.read_bytes(), root / "review.json"
            review = Review(drafts, target, {"a": root})
            review.save({"kind": "outlines", "key": "a00", "answer": "accepted"})
            review.save({"kind": "cut", "key": "a00", "answer": "whole"})
            for bad in (
                {"kind": "cut", "key": "b00", "answer": "whole"},
                {"kind": "cut", "key": "a00", "answer": "maybe"},
                {"kind": "outlines", "key": "a00", "answer": "corrected", "food": [[0, 0]]},
            ):
                with self.assertRaises(ValueError):
                    review.save(bad)
            again = Review(drafts, target, {"a": root}).saved
            self.assertEqual(again["outlines"]["a00"]["food"], food)
            self.assertEqual(again["cut"]["a00"]["answer"], "whole")
            self.assertEqual(drafts.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
