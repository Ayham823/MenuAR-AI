"""Verify the Playground hand-off without a physical camera or private photos."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend import engine_catalog


@unittest.skipUnless(find_spec("PIL") and find_spec("numpy"), "install the engines profile")
class OutlineTrialTests(unittest.TestCase):
    def test_pipeline_and_failed_pose_diagnostics(self):
        from backend import outline_trial

        version = engine_catalog.load()["outline-hull-v1"]
        self.assertFalse(version.selected)
        for count, reason in ((3, "insufficient_linked_views"), (4, "insufficient_table_points")):
            with self.subTest(count=count), TemporaryDirectory() as folder:
                root = Path(folder)
                model = {"registered": count, "id": 2, "points": 100, "mean_reprojection_px": 1}
                paths = [str(root / name) for name in ("photos", "masks", "work", "out")]
                with (
                    patch.object(
                        outline_trial.surface, "sparse", return_value={"models": [model], "best": 2}
                    ),
                    patch.object(
                        outline_trial.outline_hull,
                        "main",
                        side_effect=ValueError("too few points around the food to find the table"),
                    ) as build,
                ):
                    self.assertEqual(outline_trial.main(paths), 2)
                    self.assertEqual(build.call_count, int(count == 4))
                summary = json.loads((root / "out/summary.json").read_bytes())
                self.assertEqual(summary["reason"], reason)
                self.assertEqual(summary["preprocessing"], "box-cut-v3")

    def test_selected_model_and_mask_reach_builder(self):
        from PIL import Image

        from backend import outline_trial

        with TemporaryDirectory() as folder:
            root = Path(folder)
            photos = root / "photos"
            photos.mkdir()
            Image.new("RGB", (32, 32), "white").save(photos / "00.jpg")
            best = {"registered": 6, "id": 2, "points": 75, "mean_reprojection_px": 0.4}
            other = dict(best, id=0, registered=4)
            sparse = {"models": [other, best], "best": 2}

            def build(args):
                self.assertEqual(Path(args[2]), root / "work/sparse/2")
                self.assertTrue((root / "masks/00.jpg.png").is_file())
                output = Path(args[3])
                output.mkdir()
                (output / "summary.json").write_text('{"status":"ok"}', encoding="utf-8")
                return 0

            with (
                patch.object(outline_trial.surface, "sparse", return_value=sparse),
                patch.object(outline_trial.outline_hull, "main", side_effect=build),
                patch.object(outline_trial.food_mask, "segment") as segment,
            ):
                import numpy as np

                segment.return_value.food = np.ones((32, 32), dtype=bool)
                paths = [str(root / name) for name in ("photos", "masks", "work", "out")]
                self.assertEqual(outline_trial.main(paths), 0)
                self.assertEqual(segment.call_args.args[1], "box-cut-v3")
            summary = json.loads((root / "out/summary.json").read_bytes())
            self.assertEqual(summary["registered"], 6)
            self.assertEqual(summary["sparse_points"], 75)

    def test_empty_food_cloud(self):
        import numpy as np

        from ai import outline_hull
        from backend import outline_trial

        with TemporaryDirectory() as folder:
            root = Path(folder)
            paths = [str(root / name) for name in ("photos", "masks", "work", "out")]
            best = dict(id=2, registered=12, points=893, mean_reprojection_px=0.3)
            with (
                patch.object(
                    outline_trial.surface, "sparse", return_value=dict(best=2, models=[best])
                ),
                patch.object(outline_hull, "load", return_value=([], [], {"food": np.array([])})),
                patch.object(
                    outline_trial.outline_hull, "main", side_effect=np.exceptions.AxisError(1, 1)
                ),
            ):
                self.assertEqual(outline_trial.main(paths), 2)
            self.assertEqual(
                json.loads((root / "out/summary.json").read_bytes())["reason"], "no_food_points"
            )
