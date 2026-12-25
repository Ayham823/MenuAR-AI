"""Scanned objects in the next-photo benchmark, on an authored box and dome with exact depth."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ENGINES = all(find_spec(n) for n in ("cv2", "scipy", "skimage"))


@unittest.skipUnless(ENGINES, "needs the engines group")
class ScannedObjectTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ai import depth_reference as dr
        from ai import surface as sf
        from ai.geometry_score import dome

        verts, faces = dome(0.05, 0.05)
        verts = verts[:, [0, 2, 1]] * [1.2, -1, 1]  # y up to z up, longer than wide
        box = np.array([[x, y, z] for x in (0, 0.02) for y in (0, 0.03) for z in (0, 0.03)])
        sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (1, 5, 7, 3), (0, 2, 6, 4)]
        more = np.array([t for a, b, c, d in sides for t in ((a, b, c), (a, c, d))])
        # A handle on one side makes a turned scan recognisable.
        cls.scan = np.r_[verts, box + [0.05, -0.015, 0]], np.r_[faces, more + len(verts)]
        K = np.array([[250, 0, 79.5], [0, 250, 79.5], [0, 0, 1.0]])
        blank = np.zeros((160, 160, 3), np.uint8)
        cls.views, cls.depths = [], []
        for arc in range(6):
            for k, height in enumerate((20, 45, 70)):
                a, e = np.radians(60 * arc), np.radians(height)
                site = 0.4 * np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
                ahead = -site / 0.4
                right = np.cross(ahead, [0, 0, 1.0])
                right /= np.linalg.norm(right)
                R = np.stack([right, np.cross(ahead, right), ahead])
                ref = dr.Reference(blank, np.zeros((160, 160)), K, None, None)
                depth = dr.model_depth(ref, *cls.scan, (1, R, -R @ site))
                cls.views.append(sf.View(f"arc{arc}_image{k}", blank, K, R, -R @ site))
                cls.depths.append(sf.drop_edges(depth.astype(np.float32)))

    def scene(self, scan=None, settle=False):
        from ai.view_scenes import ScannedObject

        files = [Path(v.name) for v in self.views]
        return ScannedObject("dome", self.views, self.depths, scan or self.scan, files, settle)

    def test_a_misplaced_scan_is_put_back_before_any_method_runs(self):
        verts, faces = self.scan
        moved = self.scene((verts + [0.004, -0.003, 0], faces), settle=True)
        self.assertAlmostEqual(moved.shift, 5, delta=1.5)
        self.assertLess(np.linalg.norm(moved.reference[0] - verts, axis=1).max(), 0.002)

    def test_every_method_is_scored_at_the_same_counts_and_the_result_repeats(self):
        from ai.view_benchmark import METHODS, digest
        from scripts.view_benchmark import dump, measure, play, report

        config = {"random_seeds": [0, 1], "score_samples": 2000}
        rows = [play(self.scene(), [(0, 1)], [3, 6], config) for _ in range(2)]
        for row in (r for run in rows for r in run):
            row.pop("choose_s")
        self.assertEqual(digest(rows[0]), digest(rows[1]))
        found = {(r["method"], r["seed"], r["photos"], len(r["taken"])) for r in rows[0]}
        self.assertEqual(len(rows[0]), 2 * (len(METHODS) + 1))
        self.assertTrue(all(n == taken for _, _, n, taken in found))
        self.assertEqual({tuple(r["taken"][:2]) for r in rows[0]}, {("arc0_image0", "arc0_image1")})

        whole = measure(self.scene(), tuple(range(18)), 2000)
        self.assertGreater(
            whole["completeness_5"], max(r["completeness_5"] for r in rows[0]) - 0.02
        )
        self.assertLess(whole["accuracy_median"], 1.5)
        with TemporaryDirectory() as folder:
            saved = {"scene": "dome", "all_photos": whole, "reference_moved_mm": None}
            dump(Path(folder) / "authored/dome.json", saved | {"rows": rows[0]})
            result = json.loads(json.dumps(report(Path(folder))))
        self.assertEqual(result["groups"]["authored"]["without_model"], 0)
        self.assertEqual(set(result["groups"]["authored"]["results"]["f_score_5"]), {"3", "6"})


if __name__ == "__main__":
    unittest.main()
