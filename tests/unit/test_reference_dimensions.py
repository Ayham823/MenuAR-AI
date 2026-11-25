"""Check calibrated lengths, sensitivity, abstention and held-out evaluation."""
import json
from pathlib import Path
import unittest

import numpy as np

from research.reference_dimensions import measure, predict, report


EXAMPLE = Path(__file__).resolve().parents[2] / "data/examples/planar_reference_synthetic.json"


class DimensionTests(unittest.TestCase):
    def setUp(self):
        self.dataset = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.capture = self.dataset["captures"][0]
        self.view = self.capture["views"][0]

    def test_full_projective_view_recovers_independent_segment_length(self):
        projection = np.array([[14, 1, 100], [1, 10, 80], [.008, .004, 1]])

        def project(point):
            p = projection @ [*point, 1]
            return (p[:2] / p[2]).tolist()

        self.view["reference"]["corners_px"] = [project(p) for p in [(0, 0), (10, 0), (10, 5), (0, 5)]]
        self.view["plane"] = "vertical"
        points = [project([4, 2]), project([4, 11])]
        value = measure(self.view, "height", points)
        self.assertAlmostEqual(value["estimate_cm"], 9, places=8)
        self.assertLess(value["sensitivity_95_cm"][0], 9)
        self.assertGreater(value["sensitivity_95_cm"][1], 9)
        self.assertEqual(value, measure(self.view, "height", points))

    def test_missing_reference_wrong_plane_and_unconfirmed_plane_abstain(self):
        endpoints = self.view["endpoints_px"]["width"]
        self.assertEqual(measure(self.view, "height", endpoints)["status"], "abstained")
        self.view["coplanar_confirmed"] = False
        self.assertIsNone(measure(self.view, "width", endpoints)["estimate_cm"])
        self.view["coplanar_confirmed"] = True
        self.view.pop("reference")
        self.assertIsNone(measure(self.view, "width", endpoints)["estimate_cm"])

    def test_degenerate_and_high_sensitivity_return_no_measurement(self):
        endpoints = self.view["endpoints_px"]["width"]
        self.view["pixel_tolerance"] = 30
        self.assertIsNone(measure(self.view, "width", endpoints)["estimate_cm"])
        self.view["pixel_tolerance"] = .5
        self.assertIsNone(measure(self.view, "width", [[100, 100], [100.1, 100]])["estimate_cm"])
        self.view["reference"]["corners_px"][2] = self.view["reference"]["corners_px"][0]
        self.assertIsNone(measure(self.view, "width", endpoints)["estimate_cm"])

    def test_truth_is_held_out_and_abstention_keeps_denominator(self):
        original = predict(self.capture)
        self.capture["ground_truth_cm"]["width"] = 12
        self.assertEqual(original, predict(self.capture))
        result = report(self.dataset, evaluate=True)["metrics_by_data_kind"]["synthetic"]
        self.assertAlmostEqual(result["width"]["mae_cm"], 3)
        self.assertAlmostEqual(result["width"]["mean_absolute_percentage_error"], 25)
        self.assertEqual(result["height"]["coverage"], 0)
        self.assertIsNone(result["height"]["mae_cm"])

    def test_reject_bad_coordinates_and_duplicate_measurements(self):
        self.view["endpoints_px"] = {"width": [[-1, 20], [10, 10]]}
        with self.assertRaisesRegex(ValueError, "within"):
            predict(self.capture)
        self.view["endpoints_px"]["width"][0][0] = 1
        self.capture["views"].append(self.view)
        with self.assertRaisesRegex(ValueError, "at most once"):
            predict(self.capture)

    def test_measured_food_requires_provenance_and_keeps_its_own_group(self):
        self.capture["data_kind"] = "measured-food"
        with self.assertRaisesRegex(ValueError, "provenance"):
            report(self.dataset, evaluate=True)
        self.capture.update(object_id="test-only", rights_record="test-only", measurement_method="test-only")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            report(self.dataset, evaluate=True)
        self.view["image_sha256"] = "0" * 64
        metrics = report(self.dataset, evaluate=True)["metrics_by_data_kind"]
        self.assertEqual(set(metrics), {"measured-food"})
