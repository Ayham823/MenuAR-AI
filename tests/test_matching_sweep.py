import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np

from scripts import matching_sweep

KNOWN = {
    "max_num_features",
    "max_image_size",
    "dsp",
    "affine",
    "guided",
    "relaxed",
    "stationary",
    "matcher",
    "upright",
    "peak_threshold",
}


def _rec(centres, point=(0.0, 0.0, 0.0)):
    rec = mock.MagicMock()
    rec.num_points3D.return_value = 1
    rec.points3D = {1: mock.Mock(xyz=np.array(point))}
    rec.reg_image_ids.return_value = list(range(len(centres)))
    rec.images = {
        i: mock.Mock(projection_center=mock.Mock(return_value=np.array(c, dtype=float)))
        for i, c in enumerate(centres)
    }
    return rec


class MatchingSweepTest(unittest.TestCase):
    def test_v1_is_the_engine_recipe_and_configs_use_known_options(self):
        self.assertEqual(matching_sweep.CONFIGS["v1"], {})
        for name, cfg in matching_sweep.CONFIGS.items():
            self.assertLessEqual(set(cfg), KNOWN, name)

    def test_photos_from_one_spot_count_as_one_distinct_view(self):
        same = _rec([(0, 0, 10)] * 8)
        self.assertEqual(matching_sweep.distinct_views(same), 1)
        # 5 degrees apart around the point: every photo is its own view.
        ring = [(10 * np.sin(np.radians(a)), 0, 10 * np.cos(np.radians(a))) for a in (0, 5, 10)]
        self.assertEqual(matching_sweep.distinct_views(_rec(ring)), 3)
        self.assertEqual(matching_sweep.distinct_views(_rec(ring + [ring[1]])), 3)

    def test_refuses_to_write_into_an_existing_run(self):
        with TemporaryDirectory() as root:
            out = Path(root, "out")
            out.mkdir()
            (out / "keep.json").write_text("{}")
            with self.assertRaisesRegex(SystemExit, "refusing"):
                matching_sweep.main(["--images", root, "--out", str(out)])
            self.assertEqual((out / "keep.json").read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
