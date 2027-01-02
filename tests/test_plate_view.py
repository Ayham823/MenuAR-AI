"""The plate is told from the circle that is printed on the sheet, on drawn photos."""

import importlib.util
import unittest

import numpy as np

READY = all(importlib.util.find_spec(n) for n in ("cv2", "scipy", "skimage", "pydantic"))
if READY:
    import cv2

    from ai import food_view, plate_view
    from tests.test_capture_check import SIZE, K, camera, near


@unittest.skipUnless(READY, "install the engines profile")
class PlateViewTest(unittest.TestCase):
    def test_a_plate_is_found_above_the_printed_circle(self):
        turn = np.linspace(0, 2 * np.pi, 90)

        def disc(image, pose, radius, height, colour):
            ring = np.c_[
                14 + radius * np.cos(turn), radius * np.sin(turn) - 20, np.full(90, height)
            ]
            uv = (ring @ pose[0].T + pose[1]) @ K.T
            cv2.fillPoly(image, [np.round(uv[:, :2] / uv[:, 2:]).astype(np.int32)], colour)

        for plate in (True, False):
            photos = []
            for azimuth in range(0, 360, 60):
                pose = camera(azimuth, 50, 450)
                image = np.full((*SIZE[::-1], 3), 235, np.uint8)
                disc(image, pose, 115, 0, (150, 150, 150))  # printed on the paper
                disc(image, pose, 113, 0, (235, 235, 235))
                if plate:
                    disc(image, pose, 90, 16, (190, 195, 195))
                    disc(image, pose, 65, 12, (225, 228, 230))
                seen = food_view.Seen(np.zeros(SIZE[::-1], bool), *pose, K, np.zeros(5))
                photos.append((image, seen))
            found = plate_view.find(photos)
            if plate:
                assert near(found["centre_mm"], [14, -20, 16], 2)
                assert near([found["radius_mm"]], [90], 2)
            else:
                assert found["knowledge"] == "unknown"


if __name__ == "__main__":
    unittest.main()
