"""E06: coordinates, measured poses and the observer's rules, without a server or a bridge."""

import importlib.util
import json
import os
import sqlite3
import sys
import time
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
        from provider import PinnedRelease

        self.enterContext(patch.dict(os.environ, MENUAR_E06="1"))
        self.down = False
        provider = PinnedRelease("x" * 40, self.ask)
        self.look = Observer(self.root / "product.sqlite", self.root / "e06", provider)
        self.name = sha256(b"s1").hexdigest() + ".json"

    def ask(self, method, path, body=None):
        """A fixture in place of the research service. Its choice means nothing."""
        from provider import Unavailable

        if self.down:
            raise Unavailable("provider_unreachable")
        if method == "GET":
            rows = [(45.0 * i, el) for el in (10.0, 30.0) for i in range(8)]
            return dict(
                provider="fixture", researchVersion="x" * 40, strategies=["mad", "support"],
                candidateSource="fixture",
                views=[dict(id=f"g{i}", az=a, el=e) for i, (a, e) in enumerate(rows)],
            )  # fmt: skip
        self.calls.append((body["poses"], body["history"]))
        first = next(p for p in body["poses"] if p["id"] not in body["history"])
        option = dict(target=first, score=0.1)
        return dict(
            pin="x" * 40, advisoryOnly=True, shapeFallback=True, inputSha256="a" * 64,
            options=dict(support=option, mad=option),
        )  # fmt: skip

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
        self.assertEqual(self.calls[-1][1], ["p0"])
        self.assertGreaterEqual(live["target"]["el"], 22)  # the views at 10 went back to research
        given = self.read("sessions")["photos"][0]["shadow"]
        file = self.read("decisions")
        self.assertEqual(file["decision"]["decisionId"], given["decisionId"])
        self.assertEqual(file["decision"]["sessionId"], self.name[:64])
        self.assertEqual(file["decision"]["calibrationId"], file["calibration"]["calibrationId"])
        self.add(1, 200)
        self.look.poll()
        again = self.read("sessions")["photos"][0]["shadow"]
        again.pop("nextPhotoApartDeg")
        self.assertEqual(again, given)  # earlier advice stays as it was given
        self.assertEqual(self.read("decisions")["decision"]["stateRevision"], 2)
        self.assertIn("support", self.read("sessions")["photos"][0]["shadow"]["nextPhotoApartDeg"])

    def test_new_decision_after_a_pause_and_when_too_old(self):
        def status(value):
            data = dict(sessions=[dict(id="s1", status=value, acceptedCount=1, stateRevision=4)])
            with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
                db.execute("UPDATE owners SET data=?", (json.dumps(data | dict(jobs=[])),))
            return self.look.poll()

        self.add(0, 100)
        self.assertEqual(status("active"), 1)
        first = self.read("decisions")["decision"]
        self.assertEqual(first["stateRevision"], 4)
        self.assertEqual(status("paused"), 0)
        time.sleep(0.002)
        self.assertEqual(status("active"), 1)
        second = self.read("decisions")["decision"]
        self.assertNotEqual(first["decisionId"], second["decisionId"])
        shadow = self.read("sessions")["photos"][0]["shadow"]
        self.assertEqual(shadow["decisionId"], second["decisionId"])
        self.assertEqual([b["decisionId"] for b in shadow["before"]], [first["decisionId"]])
        self.assertEqual(self.look.poll(), 0)
        self.look.given["s1"][0] = 0  # too old
        self.assertEqual((self.look.poll(), self.look.poll()), (1, 0))

    def test_no_position_no_advice(self):
        self.add(0)
        self.look.poll()
        live = self.read("live")
        self.assertEqual((live["state"], live["reason"]), ("no_pose", "sheet_not_visible"))
        self.assertIsNone(live["target"])
        self.assertEqual(self.calls, [])

    def test_bridge_off_is_tried_again_and_deleted_captures_leave_nothing(self):
        self.down = True
        self.add(0, 100)
        self.look.poll()
        self.assertEqual(self.read("live")["state"], "no_advice")
        self.assertEqual(self.read("decisions")["unavailable"], "provider_unreachable")
        self.down = False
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
        self.assertIsNone(self.read("decisions")["decision"])

    def test_a_sheet_taped_askew_still_gives_positions(self):
        import frames
        import poses

        from capture import sheet
        from tests import capture_scene as scene

        rng = np.random.default_rng(5)
        real = {}
        for m in list(sheet.CENTRES)[:-1]:
            xyz = np.column_stack([sheet.corners(m), np.zeros(4)])
            if sheet.CENTRES[m][0] > 0:
                xyz[:, :2] += [3.6, -2.7]
            real[m] = xyz + [0, 0, rng.uniform(0, 8)]  # curls
        found, sizes, truth = {}, {}, {}
        camera = scene.camera(k1=0, k2=0, focal=1130)
        for i in range(12):
            az, el = 30.0 * i, 30.0 + 5 * (i % 4)
            R, t = scene.look(az, el, 480)
            found[str(i)] = {
                m: sheet.project(camera, sheet.Pose(R, t, 0, 0), q) for m, q in real.items()
            }
            sizes[str(i)], truth[str(i)] = camera.size, frames.station(R, t)
        lenses = {}
        out = poses.solve(found, sizes, lenses)
        for n, place in truth.items():
            self.assertEqual(out[n]["method"], "menuar-sheet-v1-as-it-lies")
            off = frames.direction(place.az, place.el) @ frames.direction(
                out[n]["station"].az, out[n]["station"].el
            )
            self.assertLess(np.degrees(np.arccos(min(1, off))), 2)
        self.assertTrue(lenses[camera.size][2])
        two = {"0": {m: found["0"][m] for m in list(found["0"])[:1]}}
        known = poses.bent(two, camera.size, None, None, lenses[camera.size])
        self.assertEqual(known["0"]["reason"], "too_few_markers")

    def test_food_quality_and_limits_travel_with_the_next_observation(self):
        from tests import test_capture_check as drawn

        page, seen = drawn.draw_page(), []
        submit = self.look.provider.submit_observation
        self.look.provider.submit_observation = lambda o: (seen.append(o), submit(o))
        for pos, az in enumerate((0, 40, 80, 120)):
            jpeg = drawn.jpeg(drawn.photo(page, drawn.camera(az, 50, 420)))
            row = ("s1", pos, sha256(jpeg).hexdigest(), jpeg)
            with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
                db.execute("INSERT INTO product_frames VALUES(?,?,?,?)", row)
            self.look.poll()
            if pos == 0:
                self.assertIsNone(seen[0].frameQuality)  # the answer never waits for it
            while self.look.look():
                pass
        last = seen[-1]
        self.assertTrue(last.frameQuality.accepted)
        self.assertEqual(last.frameQuality.imageId, last.foodObservation.imageId)
        self.assertEqual(last.foodObservation.centerFrame, "sheet_z_up_mm")
        shape = last.partialGeometry
        self.assertEqual(shape.source, "estimated_from_food_outlines")
        self.assertEqual(shape.coordinateFrame, "sheet_z_up_mm")
        self.assertGreater(shape.points, 0)
        self.assertGreater(last.physicalConstraints.distanceLimits.low, 0)
        self.assertEqual(last.physicalConstraints.elevationLimits.low, 22)
        record = self.read("perception")
        self.assertEqual(len(record["photos"]), 4)
        self.assertEqual(record["size"]["knowledge"], "estimated")
        self.assertNotIn("mask", record["photos"][0])
        self.assertFalse(self.look.look())

    def test_defects_of_a_refused_build_are_passed_on_once(self):
        self.add(0, 0)
        self.look.poll()
        job = dict(id="j1", sessionId="s1", status="failed", finishedAt=1)
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("UPDATE owners SET data=?", (json.dumps(dict(jobs=[job], sessions=[])),))
        sent = []
        self.look.provider.submit_reconstruction_evidence = lambda e: sent.append(e) or False
        self.look.poll()  # the list is not written yet
        self.assertEqual(sent, [])
        folder = self.root / "runs/j1/outline-hull-v2"
        folder.mkdir(parents=True)
        evidence = dict(
            modelId="j1", engineVersion="outline-hull-v2", coordinateFrame="display_z_up",
            geometryMeasurements=dict(holes=1), silhouetteMeasurements={},
            observedDefects=[dict(kind="hole")], verificationStatus="rejected",
            sourceCaptureIds=["p0"],
        )  # fmt: skip
        (folder / "defects.json").write_text(json.dumps(evidence))
        self.look.poll()
        self.look.poll()
        self.assertEqual([e.verificationStatus for e in sent], ["rejected"])
        record = self.read("feedback")
        self.assertFalse(record["acceptedByResearch"])
        self.assertEqual(record["reason"], "release_takes_no_feedback")

    def log(self, *bodies, kind="DECISION_EVENT"):
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS product_log(sid TEXT,seq INTEGER,stamp TEXT,kind TEXT,body TEXT)"
            )
            db.execute("CREATE TABLE IF NOT EXISTS product_execution(did TEXT,body TEXT)")
            for body in bodies:
                db.execute(
                    "INSERT INTO product_log SELECT 's1',COUNT(*)+1,'2027-01-02T00:00:00+00:00',?,? FROM product_log",
                    (kind, json.dumps(body)),
                )

    def test_a_view_the_person_refused_goes_back_to_research(self):
        sent = []
        self.look.provider.submit_execution_result = lambda e: sent.append(e.state) or False
        self.add(0, 100)
        self.look.poll()
        first = self.read("decisions")["decision"]
        did = first["decisionId"]
        self.log(
            dict(decisionId=did, state="ACTIVE", reason=None),
            dict(decisionId=did, state="CANCELLED", reason="person_refused"),
        )
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("INSERT INTO product_execution VALUES(?,?)", (did, json.dumps(first)))
        self.assertEqual(self.look.poll(), 1)  # the same photos, but research must choose again
        second = self.read("decisions")["decision"]
        self.assertNotEqual(first["targetId"], second["targetId"])
        self.assertEqual(sent, ["CANCELLED"])
        self.assertEqual(self.look.poll(), 0)
        self.add(1, 140)
        self.look.poll()  # and it stays out after the next photo
        self.assertNotEqual(self.read("decisions")["decision"]["targetId"], first["targetId"])

    def test_a_photo_taken_back_no_longer_counts(self):
        for pos, place in enumerate((0, 1, 2)):
            self.add(pos, 100 + 40 * place)
            self.look.poll()
            while self.look.look():
                pass
        with closing(sqlite3.connect(self.root / "product.sqlite")) as db, db:
            db.execute("DELETE FROM product_frames WHERE pos=1")
        self.assertEqual(self.look.poll(), 1)
        self.assertEqual(len(self.read("sessions")["photos"]), 2)
        self.assertIsNotNone(self.read("decisions")["decision"])

    def test_strategy_and_capabilities_travel_with_the_decision(self):
        self.add(0, 100)
        self.look.strategy = "mad"
        self.look.poll()
        answer = self.read("decisions")
        self.assertEqual(answer["decision"]["strategy"], "mad")
        self.assertFalse(answer["capabilities"]["stopping"])
        self.look.strategy = "hybrid"
        self.add(1, 140)
        self.look.poll()
        self.assertEqual(self.read("decisions")["unavailable"], "strategy_not_published")

    def test_a_stop_of_a_later_release_names_no_target(self):
        """FIXTURE: no published release can stop."""
        provider, real = self.look.provider, self.look.provider.request_decision

        def stop(session, strategy):
            return real(session, strategy).model_copy(
                update=dict(action="STOP", targetPose=None, targetId=None, stoppingReason="fixture")
            )

        provider.request_decision = stop
        self.add(0, 100)
        self.look.poll()
        self.assertEqual(self.read("decisions")["decision"]["action"], "STOP")
        live = self.read("live")
        self.assertEqual((live["state"], live["target"]), ("stop", None))

    def test_replay_reads_one_recorded_session(self):
        import replay

        for pos in range(2):
            self.add(pos)
        before = (self.root / "product.sqlite").read_bytes()
        with patch.object(replay.Observer, "__init__", autospec=True) as init:
            init.side_effect = lambda me, db, out, provider=None: me.__dict__.update(
                self.look.__dict__ | dict(database=db, out=out)
            )
            found = replay.replay(self.root / "product.sqlite", "s1")
        self.assertEqual(found["category"], "OFFLINE_REPLAY")
        self.assertEqual([s["unavailable"] for s in found["steps"]], ["sheet_not_visible"] * 2)
        self.assertNotIn('"s1"', json.dumps(found))
        self.assertEqual((self.root / "product.sqlite").read_bytes(), before)
        with self.assertRaises(SystemExit):
            replay.replay(self.root / "product.sqlite", "other")

    def test_the_database_cannot_be_written(self):
        with closing(self.look.connect()) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("DELETE FROM product_frames")


if __name__ == "__main__":
    unittest.main()
