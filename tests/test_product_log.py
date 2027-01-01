"""The capture log, operational stops, the export and its replay."""

import json
import os
import sqlite3
import time
import unittest
from hashlib import sha256
from importlib.util import find_spec
from unittest.mock import patch
from zipfile import ZipFile

from backend import product_log
from backend.product_server import API, create_app
from tests.test_product_reliability import Case, picture, turntable


@unittest.skipUnless(
    find_spec("cv2") and find_spec("python_multipart"), "requires the engines and HTTP packages"
)
class LogTests(Case):
    def start(self, **fields):
        body = dict(dishId=self.dish_a) | fields
        return self.a.post(API + "/capture-sessions", json=body).raise_for_status().json()["id"]

    def send(self, sid, step):
        photo = {"image": ("a.jpg", turntable(step * 30, 0, 800), "image/jpeg")}
        url = f"{API}/capture-sessions/{sid}/frames"
        return self.a.post(url, files=photo).raise_for_status().json()

    def log(self, sid):
        return self.a.get(f"{API}/capture-sessions/{sid}/log").raise_for_status().json()

    def advise(self, sid, count, **fields):
        name = sha256(sid.encode()).hexdigest() + ".json"
        file = self.root / "e06" / "live" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(dict(format="menuar.e06-live.v1", acceptedCount=count) | fields)
        file.write_text(text, "utf-8")
        return text

    def watch(self, sid):
        url = f"ws://127.0.0.1:5181{API}/capture-sessions/{sid}/guidance"
        with self.a.websocket_connect(url) as socket:
            return socket.receive_json()

    def test_states_photos_and_the_person_who_ended_it_are_logged_in_order(self):
        sid = self.start()
        self.send(sid, 0)
        for status in ("paused", "active", "incomplete"):
            answer = self.a.patch(f"{API}/capture-sessions/{sid}", json=dict(status=status))
        self.assertEqual(
            (answer.json()["stop"]["owner"], answer.json()["stop"]["status"]),
            ("product", "USER_FINISHED"),
        )
        found = self.log(sid)
        kinds = [item["kind"] for item in found["entries"]]
        self.assertEqual(kinds, ["STATE", "LIVE_MEASUREMENT"] + 3 * ["STATE"])
        self.assertIsNone(found["brokenAt"])
        b, _ = self.restaurant("b")
        for browser, status in ((b, 404), (self.guest, 401)):
            for name in ("log", "export"):
                answer = browser.get(f"{API}/capture-sessions/{sid}/{name}")
                self.assertEqual(answer.status_code, status)

    def test_the_photo_plan_ends_a_capture_but_advice_to_stop_does_not(self):
        sid = self.start()
        self.send(sid, 0)
        with patch.dict(os.environ, MENUAR_E06="1"):
            raw = self.advise(sid, 1, action="stop")
            first, again = self.watch(sid), self.watch(sid)
            self.assertEqual(first["experimental"]["action"], "stop")
            self.assertEqual(again["experimental"], first["experimental"])
            self.assertEqual(self.a.get(f"{API}/capture-sessions/{sid}").json()["status"], "active")
            self.advise(sid, 1, action="move")
            self.watch(sid)
            self.advise(sid, 7, action="stale")
            self.assertIsNone(self.watch(sid)["experimental"])
        shown = [
            json.loads(i["body"]) for i in self.log(sid)["entries"] if i["kind"] == "LIVE_DECISION"
        ]
        self.assertEqual([json.loads(i["raw"])["action"] for i in shown], ["stop", "move"])
        self.assertEqual((shown[0]["raw"], shown[0]["acceptedCount"]), (raw, 1))
        for step in range(1, 12):
            session = self.send(sid, step)
        self.assertEqual(session["status"], "incomplete")
        self.assertEqual(session["stop"]["status"], "OPERATIONAL_LIMIT_REACHED")

    def test_the_database_refuses_changes_and_the_chain_shows_them(self):
        sid = self.start()
        self.send(sid, 0)
        with self.database() as db:
            for command in ("UPDATE product_log SET body='{}'", "DELETE FROM product_log"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(command)
            entries = product_log.entries(db, sid)
            self.assertIsNone(product_log.broken(sid, entries))
            self.assertEqual(product_log.broken(sid, entries[1:]), 1)
        from scripts.product_check import storage

        self.assertFalse([i for i in storage(self.root)[1] if "logs" in i])
        with self.database() as db:
            db.execute("DROP TRIGGER product_log_fixed")
            db.execute("UPDATE product_log SET body='{}' WHERE seq=1")
            db.commit()
            self.assertEqual(len([i for i in storage(self.root)[1] if "logs" in i]), 1)
            entries[0]["body"] = "{}"
            self.assertEqual(product_log.broken(sid, entries), 1)

    def test_a_deleted_capture_takes_its_log_with_it_and_no_other(self):
        gone, kept = self.start(), self.start()
        answer = self.a.delete(f"{API}/capture-sessions/{gone}")
        self.assertEqual(answer.status_code, 204, answer.text)
        with self.database() as db:
            left = {row[0] for row in db.execute("SELECT sid FROM product_log")}
        self.assertEqual(left, {kept})

    def test_a_capture_and_a_repeated_upload_survive_a_restart(self):
        sid, url = self.start(), API + "/capture-sessions/"
        photo = {"image": ("a.jpg", turntable(0, 0, 800), "image/jpeg")}
        key = {"Idempotency-Key": "photo-0001"}
        first = self.a.post(f"{url}{sid}/frames", files=photo, headers=key).json()
        self.app = create_app(self.root)
        phone = self.browser()
        phone.cookies = self.a.cookies
        again = phone.post(f"{url}{sid}/frames", files=photo, headers=key).raise_for_status()
        self.assertEqual(again.json(), first)
        self.assertEqual(phone.get(url + sid).json()["acceptedCount"], 1)
        photo = {"image": ("b.jpg", turntable(30, 0, 800), "image/jpeg")}
        more = phone.post(f"{url}{sid}/frames", files=photo).raise_for_status().json()
        self.assertEqual((more["acceptedCount"], more["rejectedCount"]), (2, 0))
        self.assertIsNone(phone.get(f"{url}{sid}/log").json()["brokenAt"])

    def test_an_export_replays_the_same_and_shows_a_changed_photo(self):
        from backend.product_export import replay

        sid = self.start()
        for step in range(4):
            self.send(sid, step)
        answer = self.a.get(f"{API}/capture-sessions/{sid}/export").raise_for_status()
        self.assertEqual(list(self.root.glob("export-*")), [])
        file, bad = self.root / "a.zip", self.root / "b.zip"
        file.write_bytes(answer.content)
        found = replay(file)
        self.assertTrue(found["same"], found)
        self.assertEqual(found["photos"], 4)
        self.assertNotIn(b"example.test", answer.content)
        with ZipFile(file) as source, ZipFile(bad, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                target.writestr(name, picture(1)["image"][1] if "photos/002" in name else data)
        found = replay(bad)
        self.assertEqual((found["same"], found["changedFiles"]), (False, ["photos/002.jpg"]))
        self.assertFalse(found["photosMatchLog"])

    def test_a_failing_defect_list_changes_nothing_and_a_written_one_is_passed_on(self):
        from unittest.mock import patch as replace

        from tests.test_product_reliability import PASSED

        made = dict(modelId="m", observedDefects=[], sourceCaptureIds=[])
        url = API + "/jobs/{}/evidence"
        with replace("ai.model_evidence.evidence", return_value=made):
            job = self.build(self.a, self.dish_a, PASSED)
            # The list follows the result, so that nobody waits for it.
            end = time.monotonic() + 20
            while (found := self.a.get(url.format(job["id"])).json()["defects"]) is None:
                self.assertLess(time.monotonic(), end, "no defect list")
                time.sleep(0.05)
        self.assertEqual(found, made)
        with replace("ai.model_evidence.evidence", side_effect=ValueError("broken")) as tried:
            job = self.build(self.a, self.dish_a, PASSED)
            end = time.monotonic() + 20
            while not tried.called:
                self.assertLess(time.monotonic(), end, "never tried")
                time.sleep(0.05)
        self.assertEqual(job["status"], "succeeded")
        self.assertIsNone(self.a.get(url.format(job["id"])).json()["defects"])

    def test_a_refused_build_still_gives_its_measured_evidence_to_its_owner_only(self):
        from tests.test_product_reliability import FAILED, PASSED

        for verdict, status in ((PASSED, "passed"), (FAILED, "failed")):
            job = self.build(self.a, self.dish_a, verdict)
            found = self.a.get(f"{API}/jobs/{job['id']}/evidence").raise_for_status().json()
            self.assertEqual(
                (found["verificationStatus"], found["modelId"]), (status, job["modelId"])
            )
            self.assertEqual(found["poseSource"], "RECONSTRUCTED_POSE")
            self.assertIsNone(found["defects"])
        b, _ = self.restaurant("b")
        self.assertEqual(b.get(f"{API}/jobs/{job['id']}/evidence").status_code, 404)
        self.assertEqual(self.guest.get(f"{API}/jobs/{job['id']}/evidence").status_code, 401)


if __name__ == "__main__":
    unittest.main()
