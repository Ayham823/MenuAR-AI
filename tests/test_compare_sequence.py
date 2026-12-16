import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.compare_sequence import images, pairs, run, summarize

HAS_CV = (
    importlib.util.find_spec("cv2") is not None and importlib.util.find_spec("numpy") is not None
)


class SequencePlanTests(unittest.TestCase):
    def test_neighbour_pairs_with_and_without_wrap(self):
        self.assertEqual(pairs(4, 1, False), [(0, 1), (1, 2), (2, 3)])
        self.assertEqual(pairs(4, 1, True), [(0, 1), (1, 2), (2, 3), (3, 0)])
        self.assertEqual(pairs(5, 2, False), [(0, 2), (1, 3), (2, 4)])
        with self.assertRaises(ValueError):
            pairs(4, 0, False)

    def test_natural_order_and_selection(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("10.png", "2.png", "1.png", "notes.txt"):
                (root / name).write_bytes(b"")
            self.assertEqual([p.name for p in images(root)], ["1.png", "2.png", "10.png"])
            self.assertEqual([p.name for p in images(root, (2, 3))], ["2.png", "10.png"])
            with self.assertRaises(ValueError):
                images(root, (3, 4))

    def test_summary_counts_supported_and_unavailable_methods(self):
        records = [
            {
                "methods": [
                    {
                        "method": "sift",
                        "status": "overlap_supported",
                        "tentative_matches": 40,
                        "epipolar_inliers": 30,
                    },
                    {"method": "p03_gradient", "status": "unavailable", "reason": "torch"},
                ]
            },
            {
                "methods": [
                    {"method": "sift", "status": "insufficient_matches", "tentative_matches": 4},
                    {"method": "p03_gradient", "status": "unavailable", "reason": "torch"},
                ]
            },
        ]
        summary = summarize(records)
        self.assertEqual(summary["sift"]["pairs"], 2)
        self.assertEqual(summary["sift"]["overlap_supported"], 1)
        self.assertEqual(summary["sift"]["median_tentative_matches"], 22)
        self.assertEqual(summary["sift"]["median_epipolar_inliers"], 15)
        self.assertEqual(summary["p03_gradient"]["unavailable"], 2)
        self.assertIsNone(summary["p03_gradient"]["median_tentative_matches"])


@unittest.skipUnless(HAS_CV, "optional capture-comparison profile not installed")
class SequenceRunTests(unittest.TestCase):
    def test_run_writes_pairs_and_summary_for_png_views_and_masks(self):
        import cv2 as cv
        import numpy as np

        rng = np.random.default_rng(7)
        texture = (rng.random((300, 400)) * 255).astype(np.uint8)
        texture = cv.GaussianBlur(texture, (5, 5), 1.2)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            views, masks = root / "views", root / "masks"
            views.mkdir()
            masks.mkdir()
            for index in range(3):
                shifted = np.roll(texture, 6 * index, axis=1)
                cv.imwrite(str(views / f"v{index}.png"), shifted)
                cut = shifted.copy()
                cut[:, :60] = 0
                cv.imwrite(str(masks / f"grab_v{index}.png"), cut)
            summary = run(
                views, root / "out", mask_dir=masks, methods=("sift", "orb"), mask_prefix="grab_"
            )
            lines = (root / "out" / "pairs.jsonl").read_text("utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(
                json.loads(lines[0])["foreground_masks"], ["grab_v0.png", "grab_v1.png"]
            )
            self.assertEqual(summary["methods"]["sift"]["pairs"], 2)
            self.assertGreater(summary["methods"]["sift"]["median_tentative_matches"], 0)
            with self.assertRaises(FileExistsError):
                run(views, root / "out", methods=("sift",))


if __name__ == "__main__":
    unittest.main()
