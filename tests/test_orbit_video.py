"""Frame choice and pair list for a video around a dish."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts.orbit_video import frames, pairs


class OrbitVideoTest(unittest.TestCase):
    def test_pairs_follow_the_walk_and_close_the_turn(self):
        listed = pairs(120)
        self.assertEqual(len(listed), len(set(listed)))
        self.assertTrue(all((i, i + 1) in listed for i in range(119)))
        self.assertIn((0, 117), pairs(118))
        self.assertLess(len(listed), 1000)  # all pairs would be 7,140
        self.assertEqual(pairs(1), [])

    @unittest.skipUnless(importlib.util.find_spec("cv2"), "install the engines profile")
    def test_sharpest_frame_of_each_part_is_saved_with_its_mask(self):
        import cv2

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            codec = cv2.VideoWriter_fourcc(*"MJPG")
            colour = cv2.VideoWriter(str(root / "v.avi"), codec, 10, (160, 120))
            food = cv2.VideoWriter(str(root / "m.avi"), codec, 10, (160, 120))
            noise = np.random.default_rng(0).integers(0, 255, (120, 160, 3), np.uint8)
            mask = np.zeros((120, 160, 3), np.uint8)
            mask[30:90, 40:120] = 255
            for index in range(12):
                sharp = index in (2, 9)
                colour.write(noise if sharp else cv2.GaussianBlur(noise, (0, 0), 6))
                food.write(mask)
            colour.release()
            food.release()
            self.assertEqual(frames(root / "v.avi", root / "m.avi", root / "out", 2), 2)
            names = sorted(path.name for path in (root / "out/photos").iterdir())
            self.assertEqual(names, ["f0002.jpg", "f0009.jpg"])
            saved = cv2.imread(str(root / "out/masks/f0002.jpg.png"), cv2.IMREAD_GRAYSCALE)
            self.assertEqual((saved[60, 80], saved[5, 5]), (255, 0))


if __name__ == "__main__":
    unittest.main()
