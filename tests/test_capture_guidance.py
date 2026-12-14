import unittest

from ai.capture_guidance import decide


class CaptureGuidanceTests(unittest.TestCase):
    def test_nearby_registration_support_and_stops(self):
        observed = {
            "new_track_fraction": 0.02,
            "extended_track_fraction": 0.50,
            "reprojection_median_px": 0.2,
        }
        near = {
            "candidate": {"identifier": "+18deg"},
            "heuristic_score": 0.3,
            "visible_support": 55,
        }
        far = {"candidate": {"identifier": "+60deg"}, "heuristic_score": 0.8, "visible_support": 70}
        self.assertEqual(decide([near, far], [observed], 2)["candidate"], "+18deg")
        self.assertEqual(decide([far], [observed], 2)["status"], "bridge_required")
        self.assertEqual(decide([near], [observed] * 3, 4)["status"], "review")
        self.assertEqual(decide([near], [observed] * 3, 8)["status"], "capture_cap")
