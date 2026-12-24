import importlib.util
import unittest

import numpy as np


@unittest.skipUnless(importlib.util.find_spec("cv2"), "needs the engines group")
class FrameSelectionTest(unittest.TestCase):
    def setUp(self):
        import cv2

        noise = np.random.default_rng(3).integers(0, 255, (120, 200), np.uint8)
        self.scene = cv2.resize(noise, (1000, 600), interpolation=cv2.INTER_CUBIC)
        self.cv2 = cv2

    def crop(self, x):
        return self.scene[50:530, x : x + 640]

    def states(self, frames):
        from ai.frame_selection import select

        return [r["state"] for r in select(frames)]

    def test_unmoved_photos_are_repeats(self):
        frames = [self.crop(0), self.crop(0), self.crop(1), self.crop(20), self.crop(40)]
        self.assertEqual(self.states(frames), ["kept", "repeat", "repeat", "kept", "kept"])

    def test_slow_motion_adds_up_against_the_last_kept_photo(self):
        frames = [self.crop(2 * i) for i in range(5)]
        self.assertEqual(self.states(frames), ["kept", "repeat", "kept", "repeat", "kept"])

    def test_sharper_repeat_replaces_the_blurred_photo(self):
        blurred = self.cv2.GaussianBlur(self.crop(0), (0, 0), 2)
        self.assertEqual(self.states([blurred, self.crop(0)]), ["repeat", "kept"])

    def test_unrelated_photo_is_kept_and_marked_as_a_gap(self):
        from ai.frame_selection import select

        other = self.cv2.flip(self.scene, -1)[50:530, 100:740]
        row = select([self.crop(0), other])[1]
        self.assertEqual((row["state"], row["gap"]), ("kept", True))


if __name__ == "__main__":
    unittest.main()
