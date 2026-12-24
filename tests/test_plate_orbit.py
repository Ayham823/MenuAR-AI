import importlib.util
import unittest
from unittest import mock

import numpy as np

HAS_ENGINES = all(importlib.util.find_spec(m) for m in ("cv2", "scipy", "skimage"))
SHAPE = (300, 400)


def _pose(tilt_deg, distance=4.0):
    """Plate normal and centre for a camera that looks down at ``tilt_deg`` above the table."""
    a = np.radians(tilt_deg)
    return np.array([0.0, -np.cos(a), -np.sin(a)]), np.array([0.05, 0.1, distance])


def _rim(K, normal, centre, count=120):
    u = np.cross(normal, [1.0, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    t = np.linspace(0, 2 * np.pi, count, endpoint=False)
    p = (centre + np.cos(t)[:, None] * u + np.sin(t)[:, None] * v) @ K.T
    return p[:, :2] / p[:, 2:]


def _K(focal):
    return np.array([[focal, 0, (SHAPE[1] - 1) / 2], [0, focal, (SHAPE[0] - 1) / 2], [0, 0, 1.0]])


@unittest.skipUnless(HAS_ENGINES, "needs the engines group")
class PlateOrbitTest(unittest.TestCase):
    def test_circle_pose_recovers_tilt_and_position(self):
        from ai import plate_orbit as orbit

        for tilt in (20, 45, 80):
            normal, centre = _pose(tilt)
            conic = orbit._fit(_rim(_K(420), normal, centre))
            found_normal, found_centre = orbit.circle_pose(conic, _K(420))
            np.testing.assert_allclose(found_normal, normal, atol=1e-5)
            np.testing.assert_allclose(found_centre, centre, atol=1e-4)

    def test_rim_ignores_food_that_hides_it(self):
        import cv2

        from ai import plate_orbit as orbit

        normal, centre = _pose(30)
        points = _rim(_K(420), normal, centre)
        plate = np.zeros(SHAPE, np.uint8)
        cv2.fillPoly(plate, [np.round(points).astype(np.int32)], 1)
        food = np.zeros(SHAPE, np.uint8)
        cv2.circle(food, (200, 110), 45, 1, -1)
        conic, report = orbit.rim_ellipse(plate > 0, food > 0)
        self.assertLess(orbit._distance(conic, points).max(), 1.5)
        self.assertGreater(report["far_inliers"], 0.9)

    def test_unfittable_rim_gives_a_plain_reason(self):
        from ai import plate_orbit as orbit

        plate = np.zeros(SHAPE, bool)
        plate[20:150, 20:200] = True
        first = np.diag([1.0, 1.0, -1.0])
        with (
            mock.patch.object(orbit, "_distance", lambda conic, points: np.zeros(len(points))),
            mock.patch.object(orbit, "_fit", side_effect=[first] * 600 + [None]),
            self.assertRaisesRegex(ValueError, "No ellipse fits the plate rim"),
        ):
            orbit.rim_ellipse(plate, np.zeros(SHAPE, bool))

    def test_calibration_recovers_direction_focal_and_ring_offset(self):
        from ai import plate_orbit as orbit

        options = orbit.Options(step_deg=45, coarse_voxels=40, misses=0)
        rings = [0] * 8 + [1] * 8
        turns = np.array([-45.0 * (i % 8) + (6.0 if i >= 8 else 0) for i in range(16)])
        poses = [_pose(25 if r == 0 else 55) for r in rings]
        focal = 1.0 * SHAPE[1]
        conics = [orbit._fit(_rim(_K(focal), n, c)) for n, c in poses]
        cams = orbit.cameras(conics, SHAPE, focal, turns)
        points, _, size = orbit.grid(options, 60)
        x, y, z = points.T  # no rotational symmetry: a long box and a tall corner
        solid = points[
            ((np.abs(x) < 0.6) & (np.abs(z) < 0.2) & (y > 0) & (y < 0.3))
            | ((x > 0.3) & (x < 0.6) & (z > 0) & (z < 0.45) & (y > 0) & (y < 0.7))
        ]
        outlines = []
        import cv2

        for cam in cams:
            u, v, inside = orbit._pixels(solid, cam, SHAPE)
            drawn = np.zeros(SHAPE, np.uint8)
            drawn[v[inside], u[inside]] = 1
            outlines.append(cv2.morphologyEx(drawn, cv2.MORPH_CLOSE, np.ones((9, 9))) > 0)
        found = orbit.calibrate(conics, outlines, rings, options)
        self.assertEqual(found["direction"], -1)
        self.assertLess(abs(found["focal_widths"] - 1), 0.15)
        self.assertLess(abs(found["offsets_deg"][1] - 6), 3.1)
        self.assertGreater(found["coherence"], 0.9)


if __name__ == "__main__":
    unittest.main()
