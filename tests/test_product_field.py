"""The experiment record, continuing after a build, guidance over HTTP and the experimental check."""

import json
import time
import unittest
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from unittest.mock import patch
from zipfile import ZipFile

from backend.product_server import API, save
from tests.test_product_reliability import FAILED, PASSED, Case, built, turntable

CONSENT = dict(
    consent=True,
    mode="GUIDED_MANUAL",
    tracking="MARKER_BASED",
    device=dict(videoWidth=1920, torch=False, browser="Safari"),
)


def spot(at=1000, **fields):
    return dict(
        kind="pose", at=at, knowledge="estimated", coordinateFrame="sheet_z_up_mm",
        azimuth=10.0, elevation=40.0, distance=300.0, trackingConfidence=0.9,
    ) | fields  # fmt: skip


@unittest.skipUnless(
    find_spec("cv2") and find_spec("python_multipart"), "requires the engines and HTTP packages"
)
class FieldTests(Case):
    def setUp(self):
        super().setUp()
        body = dict(dishId=self.dish_a, engine="colmap-surface-v2")
        answer = self.a.post(API + "/capture-sessions", json=body).raise_for_status()
        self.sid = answer.json()["id"]
        self.url = f"{API}/capture-sessions/{self.sid}"

    def send(self, step, **data):
        photo = {"image": ("a.jpg", turntable(step * 30, 0, 800), "image/jpeg")}
        return self.a.post(self.url + "/frames", files=photo, data=data)

    def log(self, kind):
        entries = self.a.get(self.url + "/log").json()["entries"]
        return [json.loads(item["body"]) for item in entries if item["kind"] == kind]

    def make(self, check=PASSED, engine=built):
        with (
            patch("backend.product_rebuild.run_engine", engine),
            patch("backend.product_rebuild.verify_geometry", lambda *_: dict(check)),
        ):
            job = self.a.post(API + "/jobs", json={"sessionId": self.sid}).raise_for_status()
            return self.ended(self.a, job.json())

    def test_nothing_is_recorded_without_consent_and_unknown_fields_are_dropped(self):
        post = lambda path, body: self.a.post(f"{self.url}/{path}", json=body)  # noqa: E731
        refused = post("records", dict(records=[spot()]))
        self.assertEqual(refused.json()["error"]["reason"], "no_recording_consent")
        self.assertEqual(post("experiment", CONSENT | dict(mode="AI")).status_code, 422)
        started = post("experiment", CONSENT).raise_for_status().json()
        rows = [
            spot(camera="Jane's phone"),
            dict(kind="pose", at=2000, knowledge="unknown", reason="no_marker"),
            dict(kind="instruction", at=2100, code="move_left"),
        ]
        self.assertEqual(post("records", dict(records=rows)).json(), dict(kept=3))
        kept = self.log("LIVE_TRACK")[0]
        self.assertEqual(kept["experimentId"], started["id"])
        self.assertNotIn("Jane", json.dumps(kept))
        self.assertEqual(
            [r.get("category") for r in kept["records"]], ["ESTIMATED_POSE", None, None]
        )
        invented = dict(kind="pose", at=1, knowledge="unknown", reason="x", azimuth=3)
        for bad in (spot(knowledge="reconstructed"), spot(azimuth=None), invented):
            self.assertEqual(post("records", dict(records=[bad])).status_code, 422, bad)
        post("experiment", dict(consent=False)).raise_for_status()
        self.assertEqual(post("records", dict(records=rows)).status_code, 409)
        b, _ = self.restaurant("b")
        self.assertEqual(b.post(self.url + "/experiment", json=CONSENT).status_code, 404)

    def test_an_ordinary_photo_keeps_the_place_that_the_phone_measured(self):
        pose = spot(timestamp=5000)
        self.send(0, pose=json.dumps(pose)).raise_for_status()
        self.send(1).raise_for_status()
        self.assertEqual(self.send(2, pose=json.dumps(dict(azimuth=1))).status_code, 422)
        first, second = self.log("LIVE_MEASUREMENT")
        self.assertEqual(
            (first["place"]["category"], first["place"]["at"]), ("ESTIMATED_POSE", 5000)
        )
        self.assertIsNone(second["place"])

    def test_a_pause_says_why_and_a_forgotten_capture_ends_as_a_limit(self):
        from backend.product_lifecycle import end_forgotten

        change = lambda **body: self.a.patch(self.url, json=body)  # noqa: E731
        paused = change(status="paused", reason="DEVICE_UNAVAILABLE").json()
        self.assertEqual(paused["operationalStatus"], "DEVICE_UNAVAILABLE")
        self.assertIsNone(paused["stop"])
        self.assertEqual(change(status="active").json()["operationalStatus"], "CAPTURING")
        self.assertEqual(change(status="paused", reason="RESEARCH_COMPLETE").status_code, 422)
        end_forgotten(self.root / "product.sqlite")
        self.assertEqual(self.a.get(self.url).json()["status"], "active")
        with self.database() as db, db:
            for (data,) in db.execute("SELECT data FROM owners").fetchall():
                state = json.loads(data)
                for row in state["sessions"]:
                    row["updatedAt"] = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
                save(db, state)
        end_forgotten(self.root / "product.sqlite")
        found = self.a.get(self.url).json()
        self.assertEqual(
            (found["operationalStatus"], found["stop"]["detail"]),
            ("OPERATIONAL_LIMIT_REACHED", "time_limit"),
        )

    def test_a_person_can_add_photos_after_a_build_and_keep_the_first_version(self):
        for step in range(4):
            self.send(step).raise_for_status()
        more = self.url + "/continue"
        self.assertEqual(self.a.post(more, json={}).status_code, 409)
        self.a.patch(self.url, json=dict(status="incomplete")).raise_for_status()
        first = self.make()
        before = self.a.get(f"{API}/jobs/{first['id']}/evidence").json()
        again = self.a.post(more, json={}).raise_for_status().json()
        self.assertEqual((again["status"], again["jobId"], again["stop"]), ("active", None, None))
        self.assertEqual(again["corrections"][0]["after"], first["id"])
        self.send(4).raise_for_status()
        # Giving up the addition keeps what the earlier build came from.
        self.assertEqual(
            self.a.patch(self.url, json=dict(status="cancelled")).json()["status"], "incomplete"
        )
        second = self.make()
        self.assertEqual((first["attempt"], second["attempt"]), (1, 2))
        models = {m["id"]: m for m in self.a.get(API + "/models").json()}
        self.assertEqual([models[j["modelId"]]["photoCount"] for j in (first, second)], [4, 5])
        self.assertEqual([models[j["modelId"]]["revision"] for j in (first, second)], [1, 2])
        after = self.a.get(f"{API}/jobs/{first['id']}/evidence").json()
        self.assertEqual(after["sourceCaptureIds"], before["sourceCaptureIds"])
        self.assertEqual(len(after["sourceCaptureIds"]), 4)
        self.assertEqual([b["photoCount"] for b in self.log("RECONSTRUCTION")], [4, 5])

    def test_a_photo_can_be_taken_back_until_a_build_used_it(self):
        from backend.product_export import replay

        for step in range(5):
            self.send(step).raise_for_status()
        mark = self.a.get(self.url + "/guidance").json()
        back = lambda pos: self.a.post(f"{self.url}/frames/{pos}/withdraw", json={})  # noqa: E731
        after = back(2).raise_for_status().json()
        self.assertEqual((after["acceptedCount"], after["stateRevision"]), (4, 6))
        seen = self.a.get(self.url + "/guidance", params=dict(after=mark["mark"])).json()["event"]
        self.assertNotEqual(seen["capturesSha256"], mark["event"]["capturesSha256"])
        self.assertIsNone(seen["photo"])
        self.assertEqual(back(2).status_code, 404)
        back(4).raise_for_status()
        self.send(6).raise_for_status()
        self.send(7).raise_for_status()
        places = [p["position"] for p in self.a.get(self.url + "/frames").json()]
        self.assertEqual(places, [0, 1, 3, 5, 6])
        b, _ = self.restaurant("b")
        self.assertEqual(b.post(f"{self.url}/frames/0/withdraw", json={}).status_code, 404)
        self.a.patch(self.url, json=dict(status="incomplete")).raise_for_status()
        job = self.make()
        self.assertEqual(job["status"], "succeeded", job["error"])
        evidence = self.a.get(f"{API}/jobs/{job['id']}/evidence").json()
        ids = [p["id"] for p in self.a.get(self.url + "/frames").json()]
        self.assertEqual(evidence["sourceCaptureIds"], ids)
        self.a.post(self.url + "/continue", json={}).raise_for_status()
        self.assertEqual(back(6).json()["error"]["reason"], "photo_in_build")
        self.send(8).raise_for_status()
        back(7).raise_for_status()
        file = self.root / "a.zip"
        file.write_bytes(self.a.get(self.url + "/export").raise_for_status().content)
        found = replay(file)
        self.assertTrue(found["same"], found)
        self.assertEqual(found["photos"], 5)
        self.assertEqual(self.a.delete(self.url).status_code, 204)
        with self.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM product_withdrawn").fetchone()[0], 0)

    def test_guidance_comes_over_plain_http_too(self):
        url = self.url + "/guidance"
        first = self.a.get(url).raise_for_status().json()
        self.assertEqual(first["event"]["sessionId"], self.sid)
        with patch("backend.product_capture.WAIT_SECONDS", 0):
            self.assertEqual(self.a.get(url, params=dict(after=first["mark"])).status_code, 204)
        self.send(0).raise_for_status()
        new = self.a.get(url, params=dict(after=first["mark"])).json()
        self.assertEqual(new["event"]["photo"]["disposition"], "accepted")
        self.assertEqual(self.a.get(url, params=dict(after="[1]")).status_code, 422)
        b, _ = self.restaurant("b")
        self.assertEqual(b.get(url).status_code, 404)
        self.assertEqual(self.guest.get(url).status_code, 401)
        self.a.patch(self.url, json=dict(status="cancelled")).raise_for_status()
        self.assertEqual(self.a.get(url, params=dict(after=new["mark"])).status_code, 404)

    def test_an_export_holds_builds_notes_and_a_timeline(self):
        from hashlib import sha256

        from backend.product_export import replay, timeline

        self.a.post(self.url + "/experiment", json=CONSENT).raise_for_status()
        rows = [
            spot(at=1000),
            dict(kind="pose", at=2000, knowledge="unknown", reason="no_marker"),
            spot(at=3500),
        ]
        self.a.post(self.url + "/records", json=dict(records=rows)).raise_for_status()
        for step in range(4):
            self.send(step).raise_for_status()
        note = self.root / "e06/perception" / (sha256(self.sid.encode()).hexdigest() + ".json")
        note.parent.mkdir(parents=True)
        note.write_text("{}", "utf-8")
        self.a.patch(self.url, json=dict(status="incomplete")).raise_for_status()
        self.make(FAILED)
        file = self.root / "a.zip"
        file.write_bytes(self.a.get(self.url + "/export").raise_for_status().content)
        with ZipFile(file) as archive:
            names = archive.namelist()
            self.assertIn("RECONSTRUCTED_POSE", archive.read("manifest.json").decode())
        self.assertIn("notes/perception.json", names)
        self.assertTrue(any(name.endswith("test.glb") for name in names), names)
        self.assertTrue(any(name.endswith("evidence.json") for name in names))
        self.assertTrue(replay(file)["same"])
        found = timeline(file)
        self.assertEqual(found["trackingLost"], [dict(at=2000, ms=1500, reason="no_marker")])
        self.assertEqual(found["photosAtTargets"], 0)
        self.assertIsNone(found["directionDeg"])

    def test_the_experimental_check_is_recorded_and_changes_no_verdict(self):
        pin = dict(commit="0" * 40, module="ai.trial", sources=["ai/trial.py"])

        def runs(status, code):
            def run(args, **_):
                from hashlib import sha256
                from pathlib import Path
                from subprocess import CompletedProcess

                folder = Path(args[-2]) / args[-1]
                glb = sha256((folder / "output/test.glb").read_bytes()).hexdigest()
                report = dict(status=status, glb_sha256=glb, reasons=[], checker="trial")
                (folder / "experimental-check.json").write_text(json.dumps(report), "utf-8")
                return CompletedProcess(args, code)

            return run

        for step in range(4):
            self.send(step).raise_for_status()
        self.a.patch(self.url, json=dict(status="incomplete")).raise_for_status()
        cases = ((FAILED, "passed", 0, "passed"), (FAILED, "passed", 2, "unverified"))
        for count, (verdict, says, code, noted) in enumerate(cases, 1):
            with (
                patch("backend.product_rebuild.TRIAL_CHECKER", pin),
                patch("backend.product_rebuild.materialize"),
                patch("backend.product_rebuild.run_measured", runs(says, code)),
            ):
                job = self.make(verdict)
                end = time.monotonic() + 20
                while len(self.log("EXPERIMENTAL_CHECK")) < count:
                    self.assertLess(time.monotonic(), end, "no experimental entry")
                    time.sleep(0.05)
            entry = self.log("EXPERIMENTAL_CHECK")[-1]
            self.assertEqual((entry["status"], entry["decides"]), (noted, False))
            now = self.a.get(f"{API}/jobs/{job['id']}").json()
            self.assertEqual((now["status"], now["modelId"]), ("failed", None))
            found = self.a.get(f"{API}/jobs/{job['id']}/evidence").json()
            self.assertEqual(found["verificationStatus"], "failed")
            self.assertEqual(found["experimentalCheck"] is None, noted == "unverified")
            self.a.post(self.url + "/continue", json={}).raise_for_status()
            self.a.patch(self.url, json=dict(status="incomplete")).raise_for_status()
        self.assertEqual(self.a.get(API + "/models").json(), [])


if __name__ == "__main__":
    unittest.main()
