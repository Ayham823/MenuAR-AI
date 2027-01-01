"""Research decisions on the server. Every decision here is a FIXTURE, not an answer of FA-MONBV."""

import json
import os
import unittest
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from backend import product_execution as execution
from backend.product_server import API
from tests.test_product_reliability import Case, turntable

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    find_spec("cv2")
    and find_spec("python_multipart")
    and (ROOT / "integration/e06/execution.py").is_file(),
    "requires the engines and HTTP packages and the E06 contract",
)
class ExecutionTests(Case):
    def setUp(self):
        super().setUp()
        on = patch.dict(os.environ, MENUAR_E06="1")
        on.start()
        self.addCleanup(on.stop)
        self.pin = execution.rules()["pin"]
        self.sid = self.start()
        self.url = f"{API}/capture-sessions/{self.sid}"
        self.send(0)

    def start(self):
        answer = self.a.post(API + "/capture-sessions", json=dict(dishId=self.dish_a))
        return answer.raise_for_status().json()["id"]

    def send(self, step, did=None, image=None, **pose):
        data = {}
        if did:
            data = dict(decisionId=did, pose=json.dumps(self.pose(**pose)))
        photo = {"image": ("a.jpg", image or turntable(step * 30, 0, 800), "image/jpeg")}
        return self.a.post(self.url + "/frames", files=photo, data=data)

    def pose(self, **fields):
        return dict(
            knowledge="measured", measurementSource="marker", coordinateFrame="sheet_z_up_mm",
            position=[1, 2, 3], orientation=[[1, 0, 0], [0, 1, 0], [0, 0, 1]],
            captureCentre=[0, 0, 0], azimuth=92.0, elevation=31.0, distance=400.0,
            timestamp=execution.clock(), calibrationId="lens-1",
        ) | fields  # fmt: skip

    def decide(self, did, sid=None, capabilities=None, **fields):
        event, sid = self.watch(), sid or self.sid
        now = execution.clock()
        decision = dict(
            sessionId=sha256(sid.encode()).hexdigest(), decisionId=did, observationId="o1",
            stateRevision=event["stateRevision"], capturesSha256=event["capturesSha256"],
            calibrationId="lens-1", provider="fixture", researchVersion=self.pin,
            strategy="support", action="MOVE_TO_TARGET", issuedAt=now, validUntil=now + 120_000,
            targetPose=dict(coordinateFrame="sheet_z_up_mm", azimuth=90.0, elevation=30.0),
        ) | fields  # fmt: skip
        self.put(dict(decision=decision, unavailable=None, capabilities=capabilities))
        return self.watch()["research"]

    def put(self, body):
        file = execution.file_of(self.root / "product.sqlite", self.sid)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(dict(format=execution.FORMAT, calibration=None) | body), "utf-8")

    def watch(self):
        url = f"ws://127.0.0.1:5181{self.url}/guidance"
        with self.a.websocket_connect(url) as socket:
            return socket.receive_json()

    def tell(self, did, event, **fields):
        body = dict(decisionId=did, event=event) | fields
        return self.a.post(self.url + "/decision-events", json=body)

    def states(self, did):
        rows = self.a.get(self.url + "/log").json()["entries"]
        bodies = [json.loads(r["body"]) for r in rows if r["kind"] == "DECISION_EVENT"]
        return [(b["state"], b["reason"]) for b in bodies if b["decisionId"] == did]

    def kinds(self, kind):
        return sum(r["kind"] == kind for r in self.a.get(self.url + "/log").json()["entries"])

    def test_a_decision_is_followed_once_and_acknowledged_by_the_next_one(self):
        self.assertEqual(self.decide("d1")["state"], "ACTIVE")
        self.assertEqual(self.send(3, "d1").status_code, 409)
        away = self.tell("d1", "REACHED", pose=self.pose(azimuth=120.0)).json()
        self.assertEqual((away["accepted"], away["reason"]), (False, "not_arrived"))
        self.assertTrue(self.tell("d1", "REACHED", pose=self.pose()).json()["accepted"])
        # a photo that quality refuses leaves the decision open
        refused = self.send(0, "d1").raise_for_status().json()
        self.assertEqual((refused["acceptedCount"], refused["rejectedCount"]), (1, 1))
        self.assertEqual(self.watch()["research"]["state"], "REACHED")
        taken = self.send(3, "d1").raise_for_status().json()
        self.assertEqual((taken["acceptedCount"], taken["stateRevision"]), (2, 2))
        again = self.send(5, "d1")
        self.assertEqual(again.json()["error"]["reason"], "decision_already_used")
        self.assertIsNone(self.watch()["research"]["decision"])
        self.assertEqual(self.a.get(self.url).json()["acceptedCount"], 2)
        self.decide("d2")
        names = [state for state, _ in self.states("d1")]
        ends = ["ACTIVE", "REACHED", "EXECUTED", "ACKNOWLEDGED"]
        self.assertEqual(names, ["RECEIVED", "VALIDATED", *ends])
        photos = [json.loads(r["body"]) for r in self.a.get(self.url + "/log").json()["entries"]
                  if r["kind"] == "LIVE_MEASUREMENT"]  # fmt: skip
        self.assertEqual(photos[-1]["answers"]["decisionId"], "d1")
        self.assertEqual(photos[-1]["answers"]["deviation"]["elevationDeg"], 1.0)

    def test_a_target_photo_shows_the_whole_dish_and_an_ordinary_one_is_marked(self):
        from tests.test_capture_check import camera, draw_page, jpeg, photo

        page = draw_page()
        cut = jpeg(photo(page, camera(-90, 60, 420, aim=(140, 0, 0))))
        whole = jpeg(photo(page, camera(-60, 60, 420)))
        self.decide("d1")
        self.assertTrue(self.tell("d1", "REACHED", pose=self.pose()).json()["accepted"])
        self.assertEqual(self.send(0, "d1", cut).raise_for_status().json()["acceptedCount"], 1)
        rows = self.a.get(self.url + "/log").json()["entries"]
        photos = [json.loads(r["body"]) for r in rows if r["kind"] == "LIVE_MEASUREMENT"]
        self.assertEqual(photos[-1]["code"], "farther")
        self.assertEqual(self.watch()["research"]["state"], "REACHED")
        self.assertEqual(self.send(0, "d1", whole).raise_for_status().json()["acceptedCount"], 2)
        self.assertEqual(self.send(0, None, cut).raise_for_status().json()["acceptedCount"], 3)
        views = [p["quality"]["foodView"] for p in self.a.get(self.url + "/frames").json()]
        self.assertEqual([v["state"] for v in views], ["unknown", "whole", "cut_off"])
        self.assertEqual(views[1]["food"]["foodId"], self.dish_a)
        execution.RULES["contract"].FoodObservation(**views[1]["food"])
        execution.RULES["contract"].FrameQuality(**views[1]["quality"])

    def test_stale_foreign_and_unreadable_decisions_are_never_shown(self):
        now = execution.clock()
        cases = dict(
            expired=(dict(issuedAt=now - 9000, validUntil=now - 1), "too_old"),
            photos=(dict(stateRevision=9), "photos_changed"),
            other=(dict(capturesSha256="0" * 64), "photos_changed"),
            version=(dict(researchVersion="else"), "other_research_version"),
            future=(dict(issuedAt=now + 60_000, validUntil=now + 90_000), "issued_in_the_future"),
        )
        for name, (fields, reason) in cases.items():
            self.assertIsNone(self.decide(name, **fields)["decision"], name)
            self.assertEqual(self.states(name)[-1][1], reason)
            self.watch()
            self.assertEqual(len(self.states(name)), 2, name)
        other = self.start()
        self.assertIsNone(self.decide("foreign", sid=other)["decision"])
        self.assertEqual(self.states("foreign"), [])
        self.assertIsNone(self.decide("bad", score="NaN-text")["decision"])
        self.assertEqual(self.kinds("LIVE_DECISION"), 0)
        self.assertEqual(self.tell("foreign", "REACHED", pose=self.pose()).status_code, 404)

    def test_an_older_answer_that_comes_late_does_not_replace_a_newer_one(self):
        now = execution.clock()
        self.decide("new", issuedAt=now - 1000)
        self.assertEqual(self.decide("old", issuedAt=now - 5000)["decision"]["decisionId"], "new")
        self.assertEqual(self.states("old")[-1], ("REJECTED", "out_of_order"))

    def test_time_pause_and_an_ordinary_photo_end_a_decision(self):
        self.decide("d1")
        later = execution.clock() + 121_000
        with patch.object(execution, "clock", lambda: later):
            self.assertIsNone(self.watch()["research"]["decision"])
        self.assertEqual(self.states("d1")[-1], ("EXPIRED", "too_old"))
        self.decide("d2")
        self.a.patch(self.url, json=dict(status="paused")).raise_for_status()
        self.assertEqual(self.states("d2")[-1], ("CANCELLED", "session_paused"))
        self.a.patch(self.url, json=dict(status="active")).raise_for_status()
        self.assertIsNone(self.watch()["research"]["decision"])
        self.decide("d3")
        self.send(3).raise_for_status()
        self.assertEqual(self.states("d3")[-1], ("SUPERSEDED", "photos_changed"))

    def test_an_open_page_hears_that_a_decision_has_expired(self):
        self.decide("d1")
        url, later = f"ws://127.0.0.1:5181{self.url}/guidance", execution.clock() + 121_000
        with self.a.websocket_connect(url) as socket:
            self.assertEqual(socket.receive_json()["research"]["state"], "ACTIVE")
            with patch.object(execution, "clock", lambda: later):
                self.assertIsNone(socket.receive_json()["research"]["decision"])

    def test_lost_tracking_has_to_be_found_before_the_target_counts(self):
        self.decide("d1")
        for _ in range(2):
            self.assertTrue(self.tell("d1", "TRACKING_LOST").json()["accepted"])
        self.assertEqual(
            self.tell("d1", "REACHED", pose=self.pose()).json()["reason"], "does_not_follow"
        )
        self.tell("d1", "ACTIVE")
        lost = dict(knowledge="unknown", measurementSource="none", reason="no_marker",
                    timestamp=execution.clock())  # fmt: skip
        self.assertEqual(self.tell("d1", "REACHED", pose=lost).json()["reason"], "no_position")
        for fields, reason in (
            (dict(calibrationId="lens-2"), "calibration_changed"),
            (dict(coordinateFrame="display_z_up"), "other_coordinate_frame"),
            (dict(timestamp=1), "position_from_another_time"),
        ):
            answer = self.tell("d1", "REACHED", pose=self.pose(**fields)).json()
            self.assertEqual((answer["accepted"], answer["reason"]), (False, reason))
        self.assertTrue(self.tell("d1", "REACHED", pose=self.pose()).json()["accepted"])
        self.assertEqual(len(self.states("d1")), 6)

    def test_only_a_release_that_offers_stopping_ends_a_capture(self):
        stop = dict(action="STOP", targetPose=None, stoppingReason="fixture")
        offers = dict(provider="fixture", researchVersion=self.pin, strategies=["support"],
                      candidateSource="fixture")  # fmt: skip
        self.decide("s1", **stop)
        self.decide("s2", capabilities=offers, **stop)
        for did in ("s1", "s2"):
            self.assertEqual(self.states(did)[-1], ("REJECTED", "stopping_not_published"))
        self.decide("s3", capabilities=offers | dict(stopping=True), **stop)
        self.assertEqual(self.states("s3")[-1], ("REJECTED", "engine_needs_more_photos"))
        self.assertEqual(self.a.get(self.url).json()["status"], "active")
        low = self.a.get(self.url).json()["minimumPhotos"]
        for step in range(1, low):
            self.send(step).raise_for_status()
        self.decide("s4", capabilities=offers | dict(stopping=True), **stop)
        found = self.a.get(self.url).json()
        self.assertEqual(found["status"], "incomplete")
        self.assertEqual(
            (found["stop"]["owner"], found["stop"]["status"]), ("research", "RESEARCH_COMPLETE")
        )

    def test_without_research_a_capture_goes_on(self):
        for _ in range(2):
            self.put(dict(decision=None, unavailable="provider_unreachable"))
            self.assertEqual(self.watch()["research"]["unavailable"], "provider_unreachable")
        self.assertEqual(self.states(None), [("PROVIDER_UNAVAILABLE", "provider_unreachable")])
        self.send(3).raise_for_status()
        with patch.dict(os.environ, MENUAR_E06="0"):
            self.assertIsNone(self.watch()["research"])
            self.assertEqual(self.send(6, "d1").json()["error"]["reason"], "research_off")
        self.assertEqual(self.a.get(self.url).json()["acceptedCount"], 2)

    def test_events_belong_to_one_restaurant_and_go_with_the_capture(self):
        self.decide("d1")
        b, _ = self.restaurant("b")
        body = dict(decisionId="d1", event="CANCELLED")
        answer = b.post(self.url + "/decision-events", json=body)
        self.assertEqual(answer.status_code, 404)
        self.assertEqual(self.a.delete(self.url).status_code, 204)
        with self.database() as db:
            for table in ("product_execution", "product_log"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
