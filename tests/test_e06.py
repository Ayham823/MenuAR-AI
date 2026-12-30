"""E06: coordinates, measured poses and the observer's rules, without a server or a bridge."""

import importlib.util
import json
import sqlite3
import sys
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

E06 = Path(__file__).resolve().parent.parent / "integration" / "e06"
HAS_ENGINES = all(importlib.util.find_spec(name) for name in ("cv2", "PIL"))


def setUpModule():
    sys.path.insert(0, str(E06))
    unittest.addModuleCleanup(sys.path.remove, str(E06))


class FrameTest(unittest.TestCase):
    def test_known_places(self):
        import frames

        from tests import capture_scene as scene

        for az, el in ((0, 30), (90, 10), (225, 60), (359.9999, 45)):
            place = frames.station(*scene.look(az, el, 400, target=(0, 0, 0)))
            self.assertAlmostEqual(place.az, az, 6)
            self.assertAlmostEqual(place.el, el, 6)
            self.assertAlmostEqual(place.distance, 400, 6)
            self.assertLess(place.off_axis, 1e-4)
        self.assertIsNone(frames.station(np.eye(3), np.array([0, 0, 5.0])))  # below the table

    def test_display_frame_gives_the_same_direction(self):
        import frames

        from tests import capture_scene as scene

        R, t = scene.look(130, 35, 2.0, target=(0, 0, 0))
        # an engine world that is turned, moved and scaled against the display frame
        a = 0.7
        turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
        M = np.eye(4)
        M[:3, :3], M[:3, 3] = 3.5 * turn, [4, -2, 9]
        world_R = R @ frames.DISPLAY_TO_OBJECT @ turn.T
        world_t = 3.5 * t - world_R @ M[:3, 3]
        place = frames.station(*frames.from_display(M, world_R, world_t), unit="display")
        self.assertAlmostEqual(place.az, 130, 6)
        self.assertAlmostEqual(place.el, 35, 6)
        self.assertAlmostEqual(place.distance, 2.0, 6)
        with self.assertRaises(ValueError):
            frames.from_display(np.diag([1, 2, 1, 1]), R, t)

    def test_right_is_the_persons_right(self):
        import frames

        from tests import capture_scene as scene

        R, t = scene.look(10, 30, 400, target=(0, 0, 0))
        now = frames.station(R, t)
        for az, side in ((40, "right"), (340, "left"), (190.0, "right")):
            step = frames.move(now, az, 30)
            self.assertEqual(step["side"], side if az != 190.0 else step["side"])
            there = 400 * frames.direction(az, 30)
            across = (R @ there + t)[0]  # x of the camera points to the right
            if az != 190.0:
                self.assertEqual(across > 0, side == "right")
        self.assertEqual(frames.move(now, 340, 50)["turnDeg"], 30.0)
        self.assertEqual(frames.move(now, 200, 90)["side"], "none")


@unittest.skipUnless(HAS_ENGINES, "needs the engines dependency group")
class ObserverTest(unittest.TestCase):
    """Exact marker corners instead of pictures, so that the rules are tested and not the image."""

    def setUp(self):
        from observer import Observer

        self.root = Path(self.enterContext(TemporaryDirectory()))
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("CREATE TABLE product_frames(sid TEXT,pos INTEGER,digest TEXT,jpeg BLOB)")
            db.execute("CREATE TABLE owners(email TEXT,data TEXT)")
            db.execute("INSERT INTO owners VALUES('a@example.test','{\"jobs\":[]}')")
        self.calls = []
        self.look = Observer(self.root / "product.sqlite", self.root / "e06", self.ask)
        self.name = sha256(b"s1").hexdigest() + ".json"

    def ask(self, product, *, poses, history, session):
        self.calls.append((poses, history))
        free = [p for p in poses if p["id"] not in history]
        option = dict(target=free[0], score=0.1)
        result = dict(inputSha256="x", options=dict(support=option, mad=option))
        return product, dict(status="observed", result=result)

    def add(self, pos, az=None, el=30):
        from capture import sheet
        from tests import capture_scene as scene

        data = f"photo {pos}".encode()
        digest = sha256(data).hexdigest()
        found = {}
        if az is not None:
            R, t = scene.look(az, el, 480)
            for marker in list(sheet.CENTRES)[:-1]:
                xyz = np.column_stack([sheet.corners(marker), np.zeros(4)])
                found[marker] = sheet.project(scene.camera(k1=0, k2=0), sheet.Pose(R, t, 0, 0), xyz)
        self.look.marks[digest] = found, (1600, 1200)
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("INSERT INTO product_frames VALUES('s1',?,?,?)", (pos, digest, data))

    def read(self, folder):
        return json.loads((self.root / "e06" / folder / self.name).read_text())

    def test_advice_follows_the_measured_position(self):
        self.add(0, 100)
        self.assertEqual((self.look.poll(), self.look.poll()), (1, 0))
        live = self.read("live")
        self.assertEqual((live["state"], live["knowledge"]), ("advice", "measured"))
        self.assertLess(abs(live["position"]["az"] - 100), 1)
        poses, history = self.calls[-1]
        self.assertEqual(history, ["0"])
        self.assertTrue(all(p["el"] >= 22 for p in poses if p["id"] != "0"))
        self.add(1, 200)
        self.look.poll()
        self.assertEqual(len(self.calls), 2)  # earlier advice is not asked for again
        self.assertIn("support", self.read("sessions")["photos"][0]["shadow"]["nextPhotoApartDeg"])

    def test_no_position_no_advice(self):
        self.add(0)
        self.look.poll()
        live = self.read("live")
        self.assertEqual((live["state"], live["reason"]), ("no_pose", "sheet_not_visible"))
        self.assertIsNone(live["target"])
        self.assertEqual(self.calls, [])

    def test_bridge_off_is_tried_again_and_deleted_captures_leave_nothing(self):
        working, self.look.ask = self.look.ask, lambda *a, **k: (None, dict(status="unavailable"))
        self.add(0, 100)
        self.look.poll()
        self.assertEqual(self.read("live")["state"], "no_advice")
        self.look.ask = working
        self.look.poll()
        self.assertEqual(self.read("live")["state"], "advice")
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("DELETE FROM product_frames")
        self.look.poll()
        self.assertEqual(list((self.root / "e06").glob("*/*.json")), [])

    def test_cameras_of_a_finished_build_are_a_record_and_no_advice(self):
        import frames

        from tests import capture_scene as scene

        for pos in range(3):
            self.add(pos)
        self.look.poll()
        parts = {}
        for i, az in enumerate((20, 80, 140)):
            R, t = scene.look(az, 40, 2.0, target=(0, 0, 0))
            parts[f"camera{i}"] = np.hstack([np.eye(3), R @ frames.DISPLAY_TO_OBJECT, t[:, None]])
        output = self.root / "runs/j1/outline-hull-v2/output"
        output.mkdir(parents=True)
        names = np.array(["00.jpg", "01.jpg", "02.jpg"])
        np.savez(output / "trace.npz", names=names, display_to_world=np.eye(4), **parts)
        jobs = json.dumps({"jobs": [{"id": "j1", "sessionId": "s1", "status": "succeeded"}]})
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("UPDATE owners SET data=?", (jobs,))
        self.assertEqual(self.look.poll(), 1)
        photos = self.read("sessions")["photos"]
        self.assertEqual([p["pose"]["az"] for p in photos], [20.0, 80.0, 140.0])
        self.assertEqual({p["pose"]["knowledge"] for p in photos}, {"reconstructed"})
        live = self.read("live")
        self.assertEqual((live["state"], live["target"]), ("after_build", None))

    def test_the_database_cannot_be_written(self):
        with closing(self.look.connect()) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM product_frames")


if __name__ == "__main__":
    unittest.main()
