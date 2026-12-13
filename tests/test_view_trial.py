"""Keep native Torch memory out of the process that also checks worker limits."""

import hashlib
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory


class PairedViewTests(unittest.TestCase):
    def test_restarts_keep_the_same_pair_and_report_failures(self):
        with TemporaryDirectory() as temp:
            dest = Path(temp) / "paired"
            invocation = [sys.executable, "-m", "ai.view_trial", str(dest)]
            subprocess.run(
                invocation,
                check=True,
                capture_output=True,
                timeout=120,
                cwd=Path(__file__).resolve().parents[1],
            )
            report = json.loads((dest / "result.json").read_text())
            self.assertIsNone(report["physical_scale"])
            self.assertEqual(report["scope"], "authored-layered-shape")
            self.assertEqual(report["threads"], 1)
            self.assertEqual(len(report["candidates"]), 6)
            self.assertEqual(len(report["controls"]), 3)
            self.assertEqual(
                {s["angle"] for s in report["candidates"]},
                {f"{n:+d}deg" for n in (-60, -35, -18, 18, 35, 60)},
            )
            hashes = report["sha256"]
            for name, digest in hashes.items():
                self.assertEqual(hashlib.sha256((dest / name).read_bytes()).hexdigest(), digest)
            self.assertEqual(len({v for k, v in hashes.items() if k.endswith(".png")}), 11)
            base = report["baseline"]
            points = base["points"]
            self.assertGreaterEqual(len(points), 8)
            self.assertTrue(all(len(p["pixels"]) == 2 for p in points))
            depths = [p["reference"] for p in points]
            subset = [i for i, d in enumerate(depths) if d is not None]
            self.assertGreater(len(subset), 0)
            self.assertEqual(len(subset), base["checked_depths"])

            def error(tracks):
                return median(abs(tracks[i]["inferred"][2] / depths[i][2] - 1) for i in subset)

            self.assertAlmostEqual(error(points), base["median_absolute_relative_depth_error"])
            self.assertAlmostEqual(
                math.dist(base["estimated_poses"][1]["translation"], report["baseline_sites"][1]),
                base["camera_centre_error"],
            )
            for row in report["candidates"] + report["controls"]:
                info = row["diagnostic"]
                self.assertLessEqual(0, info["within_2px"])
                self.assertLessEqual(info["within_2px"], info["checked"])
                self.assertLessEqual(info["checked"], info["matches_from_first"])
                if row["registered"]:
                    self.assertIsNone(row["reason"])
                    self.assertEqual(len(row["tracks"]), row["total"])
                    self.assertEqual(row["total"], len(points) + row["new"])
                    self.assertEqual(
                        sum(2 in t["views"] for t in row["tracks"][: len(points)]), row["extended"]
                    )
                    self.assertEqual(len(subset), row["paired_depths"])
                    self.assertAlmostEqual(error(row["tracks"]), row["paired_depth_error"])
                    self.assertIn(row["id"] + ".ply", hashes)
                else:
                    self.assertTrue(row["reason"])
                    self.assertIsNone(row["new"])
                    self.assertIsNone(row["extended"])
                    self.assertEqual(row["total"], len(points))
                    self.assertNotIn("tracks", row)
                    self.assertNotIn(row["id"] + ".ply", hashes)
            # Never silently replace a previous evidence directory.
            attempt = subprocess.run(
                invocation, capture_output=True, timeout=60, cwd=Path(__file__).resolve().parents[1]
            )
            self.assertNotEqual(attempt.returncode, 0)
            self.assertIn(b"FileExistsError", attempt.stderr)
            self.assertEqual(json.loads((dest / "result.json").read_text()), report)
