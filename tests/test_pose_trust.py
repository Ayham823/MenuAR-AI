import importlib.util
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HAS_SCIPY = importlib.util.find_spec("scipy") is not None


def _turn(degrees):
    a = np.radians(degrees)
    return np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])


def _orbit(angles, radius=5.0):
    """Cameras on a circle that look at the origin."""
    result = {}
    for index, angle in enumerate(angles):
        rotation = _turn(angle)
        result[f"{index:02d}.jpg"] = (rotation, -rotation.T @ np.array([0, 0, radius]))
    return result


def _moved(cameras, scale=2.5):
    """The same cameras in another world frame."""
    world, shift = _turn(37), np.array([1.0, -2, 3])
    return {n: (r @ world.T, scale * world @ c + shift) for n, (r, c) in cameras.items()}


class PoseDifferenceTest(unittest.TestCase):
    def setUp(self):
        from ai import pose_trust

        self.trust = pose_trust
        self.names = [f"{i:02d}.jpg" for i in range(6)]
        self.first = _orbit([0, 10, 20, 30, 40, 50])

    def test_same_cameras_in_another_frame_agree(self):
        diff = self.trust.pose_differences(self.first, _moved(self.first), np.zeros(3))
        rows = self.trust.judge(self.names, diff, 3.0)
        self.assertEqual({r["verdict"] for r in rows}, {"agree"})
        self.assertLess(max(r["viewpoint_deg"] for r in rows), 1e-4)

    def test_one_wrong_photo_is_the_only_conflict(self):
        other = _moved(_orbit([0, 10, 20, 30, 40, 80]))
        diff = self.trust.pose_differences(self.first, other, np.zeros(3))
        rows = self.trust.judge(self.names, diff, 3.0)
        self.assertEqual([r["photo"] for r in rows if r["verdict"] == "conflict"], ["05.jpg"])

    def test_photo_missing_from_a_half_is_unsupported(self):
        other = _moved(self.first)
        del other["02.jpg"]
        diff = self.trust.pose_differences(self.first, other, np.zeros(3))
        rows = self.trust.judge(self.names, diff, 3.0)
        self.assertEqual([r["photo"] for r in rows if r["verdict"] != "agree"], ["02.jpg"])

    def test_too_few_common_photos_support_nothing(self):
        other = {k: v for k, v in _moved(self.first).items() if k in {"00.jpg", "01.jpg"}}
        self.assertEqual(self.trust.pose_differences(self.first, other, np.zeros(3)), {})


class RepeatTest(unittest.TestCase):
    def test_a_photo_no_split_confirms_is_rejected(self):
        from ai.pose_trust import summarise

        rows = summarise({"a.jpg": 5, "b.jpg": 2, "c.jpg": 0}, 5)
        self.assertEqual([r["verdict"] for r in rows], ["confirmed", "weak", "rejected"])


@unittest.skipUnless(HAS_SCIPY, "needs the engines group")
class SplitTest(unittest.TestCase):
    def test_halves_share_no_track_and_source_is_unchanged(self):
        from ai import pose_trust as trust

        chain = np.stack([np.arange(200), np.arange(200)], 1).astype(np.uint32)
        with TemporaryDirectory() as folder:
            source = Path(folder) / "database.db"
            db = sqlite3.connect(source)
            for table in ("matches", "two_view_geometries"):
                db.execute(
                    f"CREATE TABLE {table} (pair_id INTEGER, rows INTEGER, cols INTEGER, data BLOB)"
                )
                for a, b in ((1, 2), (2, 3)):
                    pid = a * trust.MAX_PAIR_ID + b
                    db.execute(f"INSERT INTO {table} VALUES (?, 200, 2, ?)", (pid, chain.tobytes()))
            db.commit()
            db.close()
            before = source.read_bytes()
            paths = trust.split_database(source, Path(folder) / "split")
            self.assertEqual(source.read_bytes(), before)
            kept = []
            for path in paths:
                db = sqlite3.connect(path)
                data = db.execute("SELECT data FROM two_view_geometries ORDER BY pair_id")
                pairs = [np.frombuffer(d, np.uint32).reshape(-1, 2) for (d,) in data]
                db.close()
                np.testing.assert_array_equal(pairs[0], pairs[1])  # a track stays whole
                kept.append(set(pairs[0][:, 0].tolist()))
        self.assertFalse(kept[0] & kept[1])
        self.assertEqual(len(kept[0] | kept[1]), 200)


if __name__ == "__main__":
    unittest.main()
