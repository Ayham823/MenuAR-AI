"""The printed marker gives the drawn size back, and bad evidence gives no size."""

import importlib.util
import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

import numpy as np

READY = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "scipy"))
SIDE = 0.8  # of the marker in the scene, where the food has a radius of 1


@unittest.skipUnless(READY, "install the engines profile")
class RealSizeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2

        from ai.geometry_check import Camera
        from tests.test_outline_hull import scene

        views, _, _, up = scene(12)
        side = np.cross(up, [0, 0, 1.0])
        other = np.cross(side, up)
        square = np.array([-side - other, side - other, side + other, -side + other])
        cls.square = (
            square * 0.75 * SIDE - up + 1.8 * side
        )  # the card, a half wider than the marker
        tag = cv2.aruco.generateImageMarker(
            cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50), 0, 240
        )
        card = cv2.copyMakeBorder(tag, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=255)
        cls.plain = [Camera(v.name, v.image, v.K, v.R, v.t) for v in views]
        cls.cameras = [cls.draw(c, card, cls.square) for c in cls.plain]
        cls.card = card

    @staticmethod
    def draw(camera, card, square):
        import cv2

        from ai.geometry_check import Camera

        height, width = camera.image.shape[:2]
        corners = np.float32([[-0.5, -0.5], [359.5, -0.5], [359.5, 359.5], [-0.5, 359.5]])
        turn = cv2.getPerspectiveTransform(corners, np.float32(camera.project(square)[0] * 4 + 1.5))
        size = width * 4, height * 4
        big = cv2.warpPerspective(card, turn, size, borderValue=128)
        image = cv2.resize(big, (width, height), interpolation=cv2.INTER_AREA)
        return Camera(camera.name, np.dstack([image] * 3), camera.K, camera.R, camera.t)

    def measure(self, cameras, side_mm=50, **more):
        from ai.real_size import measure

        result = measure(cameras, side_mm, **more)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["status"] == "estimated", "metres_per_unit" in result)
        return result

    def test_the_drawn_size_comes_back(self):
        result = self.measure(self.cameras)
        self.assertEqual((result["status"], result["reason"]), ("estimated", None), result)
        self.assertAlmostEqual(result["metres_per_unit"] / (0.05 / SIDE), 1, delta=0.02)
        twice = self.measure(self.cameras, 100)
        self.assertAlmostEqual(twice["metres_per_unit"] / result["metres_per_unit"], 2)

    def test_too_little_evidence_gives_no_size(self):
        for cameras, reason in (
            (self.plain, "marker_not_seen_enough"),
            (self.cameras[:3], "marker_not_seen_enough"),
            ([self.cameras[2]] * 5, "marker_seen_from_one_side"),
        ):
            result = self.measure(cameras)
            self.assertEqual((result["status"], result["reason"]), ("needs_calibration", reason))
        self.assertEqual(self.measure(self.cameras, marker_id=3)["photos_with_marker"], 0)

    def test_a_marker_that_moved_gives_no_size(self):
        moved = self.square + 0.3 * (self.square[0] - self.square[1])
        mixed = [self.cameras[k] for k in (2, 4, 6)]
        mixed += [self.draw(self.cameras[k], self.card, moved) for k in (8, 10)]
        result = self.measure(mixed)
        self.assertGreaterEqual(result["photos_with_marker"], 4)
        self.assertEqual(result["reason"], "marker_does_not_fit")

    def test_an_impossible_side_is_an_error(self):
        for side in (0, -50, 5, 5000, float("nan")):
            with self.assertRaises(ValueError):
                self.measure(self.cameras, side)

    def test_dimensions_follow_the_display_model(self):
        from unittest import mock

        from ai import real_size

        matrix = np.hstack([np.eye(3) * 4, np.zeros((3, 1))])  # one display unit is four in space
        corners = np.array([[x, y, z] for x in (0, 0.2) for y in (0, 0.1) for z in (0, 0.08)])
        for angle in (0, 20, 45, 90):  # the way the food lies must not change its length
            a = np.radians(angle)
            turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
            box = {"positions": corners @ turn.T}
            with (
                tempfile.TemporaryDirectory() as folder,
                mock.patch("ai.geometry_check.load_trace", return_value=(self.cameras, matrix)),
                mock.patch("ai.textured_ar.read_glb", return_value=box),
            ):
                glb = Path(folder) / "model.glb"
                glb.write_bytes(b"x")
                result = real_size.measure_run(Path(folder), glb, 50)
            factor = result["metres_per_unit"] * 4
            self.assertAlmostEqual(result["display_factor"], factor)
            np.testing.assert_allclose(
                result["dimensions_m"], np.array([0.2, 0.08, 0.1]) * factor, atol=1e-4
            )

    def test_resized_files_keep_everything_but_the_size(self):
        import cv2

        from ai import real_size
        from ai.textured_ar import glb, read_glb, read_usdz

        positions = np.float32([[0, 0, 0], [0.2, 0, 0], [0, 0.1, 0], [0, 0, 0.3]])
        faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        uvs = np.float32([[0.1, 0.2], [0.9, 0.2], [0.1, 0.8], [0.7, 0.7]])
        picture = cv2.imencode(".jpg", np.full((8, 8, 3), 90, np.uint8))[1].tobytes()
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            source = folder / "model.glb"
            source.write_bytes(glb(positions, faces, uvs, picture))
            before = source.read_bytes()
            files = real_size.resize(source, 0.6, folder, "real")
            self.assertEqual(source.read_bytes(), before)
            for kind, read in (("glb", read_glb), ("usdz", read_usdz)):
                data = (folder / files[kind]["name"]).read_bytes()
                self.assertEqual(sha256(data).hexdigest(), files[kind]["sha256"])
                made = read(data)
                np.testing.assert_allclose(made["positions"], positions * 0.6, atol=1e-6)
                np.testing.assert_array_equal(made["faces"], faces)
                np.testing.assert_allclose(made["uvs"], uvs, atol=1e-6)
                self.assertEqual(made["texture"], picture)
            with self.assertRaises(FileExistsError):
                real_size.resize(source, 0.6, folder, "real")
            with self.assertRaises(ValueError):
                real_size.resize(source, 0, folder, "other")


if __name__ == "__main__":
    unittest.main()
