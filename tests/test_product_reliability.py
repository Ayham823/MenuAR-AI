"""Builds, deletion, isolation and the geometry gate of the product server."""

import json
import sqlite3
import subprocess
import sys
import threading
import unittest
from contextlib import closing
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import product_records as records
from backend import product_store
from backend.product_engines import ENGINES, unverified, verification
from backend.product_lifecycle import SingleServer, cleanup
from backend.product_server import API, Throttle, create_app

ORIGIN = "http://127.0.0.1:5181"
PASSED = unverified("x") | dict(status="passed", reason=None, reasons=[])
FAILED = unverified("no_food_geometry") | dict(status="failed")


def built(folder, level, trial, images):
    output = folder / level / "output"
    output.mkdir(parents=True)
    for ext in ("glb", "usdz"):
        (output / ("test." + ext)).write_bytes(b"fixture " + ext.encode())
    trial.update(status="succeeded", model="test", metrics={"triangles": 44, "registered": 4})


def picture(seed, **options):
    from PIL import Image

    image, out = Image.effect_noise((120, 120), 40 + seed), BytesIO()
    image.save(out, "JPEG", **options)
    return {"image": ("a.jpg", out.getvalue(), "image/jpeg")}


class Case(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.app = create_app(self.root)
        self.guest = self.browser()
        self.a, self.dish_a = self.restaurant("a")

    def browser(self):
        return self.enterContext(TestClient(self.app, base_url=ORIGIN, headers={"Origin": ORIGIN}))

    def database(self):
        return closing(sqlite3.connect(self.root / "product.sqlite"))

    def restaurant(self, name):
        api = self.browser()
        api.post(
            API + "/account/sign-up",
            json=dict(email=f"{name}@example.test", password="local-test-password", name=name),
        ).raise_for_status()
        form = api.get(API + "/restaurant").json()
        del form["id"], form["onboarded"]
        api.put(API + "/restaurant", json=form | dict(name=name, slug=name)).raise_for_status()
        category = api.post(API + "/categories", json={"name": "Lunch"}).json()["id"]
        fields = dict(categoryId=category, name="Pie", description="", priceMinor=800)
        lists = dict(ingredients=[], allergens=[], allergensConfirmed=True, diets=[])
        answer = api.post(API + "/dishes", json=fields | lists | dict(available=True))
        return api, answer.raise_for_status().json()["id"]

    def ready(self, api, dish):
        """A capture that can be built, without sending photos."""
        sid = api.post(API + "/capture-sessions", json={"dishId": dish}).json()["id"]
        with self.database() as db, db:
            from backend.product_server import save

            for (data,) in db.execute("SELECT data FROM owners").fetchall():
                state = json.loads(data)
                for row in state["sessions"]:
                    if row["id"] == sid:
                        row.update(status="incomplete", acceptedCount=4)
                        for i in range(4):
                            jpeg = picture(i)["image"][1]
                            from hashlib import sha256

                            db.execute(
                                "INSERT INTO product_frames VALUES(?,?,?,?)",
                                (sid, i, sha256(jpeg).hexdigest(), jpeg),
                            )
                        save(db, state)
        return sid

    def until(self, test, seconds=20):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            value = test()
            if value:
                return value
            sleep(0.02)
        self.fail("Nothing changed in time")

    def ended(self, api, job):
        def look():
            now = api.get(API + "/jobs/" + job["id"]).json()
            return now["status"] not in ("queued", "running") and now

        return self.until(look)

    def build(self, api, dish, check=PASSED, engine=built):
        with (
            patch("backend.product_rebuild.run_engine", engine),
            patch("backend.product_rebuild.verify_geometry", lambda *_: dict(check)),
        ):
            sid = self.ready(api, dish)
            job = api.post(API + "/jobs", json={"sessionId": sid}).raise_for_status().json()
            return self.ended(api, job)


class BuildTests(Case):
    def test_another_restaurant_can_delete_during_a_build(self):
        b, dish_b = self.restaurant("b")
        running, go = threading.Event(), threading.Event()

        def slow(*args):
            running.set()
            go.wait(20)
            built(*args)

        with (
            patch("backend.product_rebuild.run_engine", slow),
            patch("backend.product_rebuild.verify_geometry", lambda *_: dict(PASSED)),
        ):
            sid = self.ready(self.a, self.dish_a)
            job = self.a.post(API + "/jobs", json={"sessionId": sid}).json()
            self.assertTrue(running.wait(10))
            other = b.post(API + "/capture-sessions", json={"dishId": dish_b}).json()["id"]
            try:
                self.assertEqual(b.delete(f"{API}/capture-sessions/{other}").status_code, 204)
                refused = self.a.delete(f"{API}/capture-sessions/{sid}")
                self.assertEqual(refused.status_code, 409)
                self.assertEqual(refused.json()["error"]["reason"], "build_running")
            finally:
                go.set()
            self.assertEqual(self.ended(self.a, job)["status"], "succeeded")

    def test_delete_succeeds_while_a_model_is_being_downloaded(self):
        job = self.build(self.a, self.dish_a)
        file = self.root / "assets" / (job["modelId"] + ".glb")
        path = f"{API}/capture-sessions/{job['sessionId']}"
        unlink = Path.unlink

        def busy(target, missing_ok=False):
            if target == file:
                raise PermissionError("in use")
            unlink(target, missing_ok)

        with patch.object(Path, "unlink", busy):
            self.assertEqual(self.a.delete(path).status_code, 204)
            self.assertEqual(cleanup(self.root / "product.sqlite", self.root), 1)
        self.assertTrue(file.exists())
        self.assertEqual(self.a.delete(path).status_code, 404)
        self.assertEqual(self.a.get(f"{API}/assets/{file.name}").status_code, 404)
        self.assertEqual(cleanup(self.root / "product.sqlite", self.root), 0)
        self.assertFalse(file.exists())

    @unittest.skipUnless(sys.platform == "win32", "Only Windows refuses to delete an open file")
    def test_delete_with_a_really_open_file(self):
        job = self.build(self.a, self.dish_a)
        with (self.root / "assets" / (job["modelId"] + ".glb")).open("rb"):
            path = f"{API}/capture-sessions/{job['sessionId']}"
            self.assertEqual(self.a.delete(path).status_code, 204)

    def test_deleting_a_cancelled_build_leaves_no_files(self):
        running, go = threading.Event(), threading.Event()

        def slow(*args):
            running.set()
            go.wait(20)
            built(*args)

        with patch("backend.product_rebuild.run_engine", slow):
            sid = self.ready(self.a, self.dish_a)
            job = self.a.post(API + "/jobs", json={"sessionId": sid}).json()
            self.assertTrue(running.wait(10))
            self.a.post(f"{API}/jobs/{job['id']}/cancel").raise_for_status()
            self.assertEqual(self.a.delete(f"{API}/capture-sessions/{sid}").status_code, 204)
            go.set()
            self.until(lambda: not (self.root / "runs" / job["id"]).exists())
        self.assertEqual(self.a.get(API + "/models").json(), [])
        self.assertEqual(list(self.root.glob("assets/*")), [])

    def test_waiting_builds_run_in_order_and_a_cancelled_one_never_starts(self):
        started, go = [], threading.Event()

        def engine(folder, *args):
            started.append(folder.name)
            go.wait(20)
            built(folder, *args)

        with (
            patch("backend.product_rebuild.run_engine", engine),
            patch("backend.product_rebuild.verify_geometry", lambda *_: dict(PASSED)),
        ):
            jobs = [
                self.a.post(
                    API + "/jobs", json={"sessionId": self.ready(self.a, self.dish_a)}
                ).json()
                for _ in range(3)
            ]
            full = self.a.post(API + "/jobs", json={"sessionId": self.ready(self.a, self.dish_a)})
            self.assertEqual(full.json()["error"]["reason"], "too_many_builds")
            self.a.post(f"{API}/jobs/{jobs[1]['id']}/cancel").raise_for_status()
            go.set()
            self.ended(self.a, jobs[2])
        self.assertEqual(started, [jobs[0]["id"], jobs[2]["id"]])

    def test_stopping_the_server_reports_an_interrupted_build(self):
        running = threading.Event()

        def engine(folder, level, trial, images):
            from backend.playground import cancelled

            running.set()
            while not cancelled.get()():
                sleep(0.01)
            trial.update(status="failed", reason="engine_error")

        with patch("backend.product_rebuild.run_engine", engine):
            sid = self.ready(self.a, self.dish_a)
            job = self.a.post(API + "/jobs", json={"sessionId": sid}).json()
            self.assertTrue(running.wait(10))
            self.app.state.worker.stop()
        after = self.a.get(f"{API}/jobs/{job['id']}").json()
        self.assertEqual(after["error"]["reason"], "server_restarted")
        self.assertEqual(self.a.get(API + "/health").status_code, 503)

    def test_stages_come_only_from_the_engine(self):
        seen = []

        def engine(folder, level, trial, images):
            from backend.playground import cancelled

            (folder / level).mkdir()
            stopped = cancelled.get()
            stopped()
            seen.append(self.a.get(API + "/jobs").json()[0])
            for word in ("shape", "align", "nonsense", "package"):
                (folder / level / "stage.txt").write_text(word)
                stopped()
                seen.append(self.a.get(API + "/jobs").json()[0])
            built(folder, level, trial, images)

        def check(*_):
            seen.append(self.a.get(API + "/jobs").json()[0])
            return dict(PASSED)

        def record(*args):
            at_record.append(self.a.get(API + "/jobs").json()[0]["status"])
            write(*args)

        at_record, write = [], records.write
        with (
            patch("backend.product_records.write", record),
            patch("backend.product_rebuild.run_engine", engine),
            patch("backend.product_rebuild.verify_geometry", check),
        ):
            sid = self.ready(self.a, self.dish_a)
            job = self.a.post(API + "/jobs", json={"sessionId": sid}).json()
            job = self.ended(self.a, job)
        self.assertEqual([x["stage"] for x in seen], ["prepare", *["shape"] * 4, "verify"])
        self.assertEqual({x["progress"] for x in [*seen, job]}, {None})
        self.assertEqual(job["diagnostics"]["registeredPhotos"], 4)
        self.assertIsNone(job["diagnostics"]["reprojectionErrorPx"])
        self.assertIsNotNone(job["diagnostics"]["waitSeconds"])
        self.assertEqual(at_record, ["running"])
        self.assertTrue((self.root / "runs" / job["id"] / "record.json").is_file())

    def test_a_stopped_engine_leaves_no_process(self):
        from backend.playground import cancelled, run_measured

        beat = self.root / "beat"
        code = (
            "import sys,time,pathlib\n"
            "while True: pathlib.Path(sys.argv[1]).write_text(str(time.time())); time.sleep(.05)"
        )
        token = cancelled.set(beat.exists)
        try:
            run_measured([sys.executable, "-c", code, str(beat)], timeout=20)
        finally:
            cancelled.reset(token)
        sleep(0.3)
        last = beat.read_text()
        sleep(0.5)
        self.assertEqual(beat.read_text(), last)

    def test_only_one_server_uses_a_data_folder(self):
        with SingleServer(self.root), self.assertRaises(SystemExit), SingleServer(self.root):
            pass
        with SingleServer(self.root):
            pass


class GeometryGateTests(Case):
    def publish(self):
        self.a.put(f"{API}/dishes/{self.dish_a}/publication", json={"published": True})
        self.a.put(API + "/publication", json={"published": True}).raise_for_status()

    def shown(self):
        return self.guest.get(API + "/public/menus/a").json()["dishes"][0]["model"]

    def test_failed_geometry_is_a_failed_build_without_a_model(self):
        job = self.build(self.a, self.dish_a, FAILED)
        self.assertEqual(job["status"], "failed")
        self.assertEqual(
            job["error"],
            dict(code="geometry_rejected", retryable=True, reason="no_food_geometry"),
        )
        self.assertEqual(self.a.get(API + "/models").json(), [])
        self.assertEqual(list(self.root.glob("assets/*")), [])

    def test_an_unverified_model_can_be_seen_but_not_approved(self):
        job = self.build(self.a, self.dish_a, unverified("cameras_unavailable"))
        model = self.a.get(f"{API}/models/{job['modelId']}").json()
        self.assertEqual(model["verification"]["reason"], "cameras_unavailable")
        self.assertEqual(self.a.get(model["assets"]["glbUrl"]).status_code, 200)
        answer = self.a.post(f"{API}/models/{model['id']}/review", json={"approve": True})
        self.assertEqual(answer.status_code, 409)
        self.assertEqual(answer.json()["error"]["reason"], "geometry_not_verified")
        rejected = self.a.post(
            f"{API}/models/{model['id']}/review",
            json=dict(approve=False, note="Table only", defects=["missing_food"]),
        ).json()
        self.assertEqual((rejected["review"], rejected["defects"]), ("rejected", ["missing_food"]))

    def test_a_model_approved_before_the_check_is_no_longer_public(self):
        job = self.build(self.a, self.dish_a)
        self.publish()
        self.a.post(
            f"{API}/models/{job['modelId']}/review", json=dict(approve=True, note="Private note")
        ).raise_for_status()
        shown = self.shown()
        self.assertEqual(shown["id"], job["modelId"])
        self.assertEqual((shown["reviewNote"], shown["sessionId"]), (None, None))
        self.assertNotIn("defects", shown)
        with self.database() as db, db:
            data = db.execute("SELECT data FROM owners WHERE slug='a'").fetchone()[0]
            state = json.loads(data)
            del state["models"][0]["verification"]
            db.execute("UPDATE owners SET data=? WHERE slug='a'", (json.dumps(state),))
        self.assertIsNone(self.shown())
        self.assertEqual(self.guest.get(shown["assets"]["glbUrl"]).status_code, 404)
        reason = self.a.get(API + "/models").json()[0]["verification"]["reason"]
        self.assertEqual(reason, "not_checked")

    def test_unexpected_check_results_never_pass(self):
        good = dict(format="menuar.geometry-check.v1", status="passed", reason=None, reasons=[])
        good |= dict(glb_sha256="a", warnings=["low_texture"], metrics={"components": 1, "x": "y"})
        result = verification(good, 0, "a")
        self.assertEqual((result["status"], result["warnings"]), ("passed", ["low_texture"]))
        self.assertEqual(result["metrics"], {"components": 1, "x": None})
        hint = good | dict(checks=[dict(id="texture", status="warning", value=0.4)])
        result = verification(hint, 0, "a")
        self.assertEqual((result["status"], result["checks"][0]["status"]), ("passed", "warning"))
        for report, code, digest in (
            (good, 1, "a"),
            (good, 2, "a"),
            (good, 0, "b"),
            (good | dict(reasons=["background_only"]), 0, "a"),
            (good | dict(checks=[dict(id="food", status="failed")]), 0, "a"),
            (good | dict(format="other"), 0, "a"),
            (None, 0, "a"),
        ):
            with self.subTest(report=report, code=code):
                self.assertEqual(verification(report, code, digest), unverified("check_error"))

    def test_old_model_versions_can_be_removed(self):
        first, second = (self.build(self.a, self.dish_a)["modelId"] for _ in range(2))
        self.a.post(f"{API}/models/{second}/review", json={"approve": True}).raise_for_status()
        self.assertEqual(self.a.delete(f"{API}/models/{second}").status_code, 409)
        self.assertEqual(self.a.delete(f"{API}/models/{first}").status_code, 204)
        self.assertEqual(
            sorted(p.name for p in self.root.glob("assets/*")), [second + ".glb", second + ".usdz"]
        )
        self.assertEqual(self.build(self.a, self.dish_a)["status"], "succeeded")
        self.assertEqual(self.a.get(API + "/models").json()[0]["revision"], 3)


class PlatformTests(Case):
    def test_engines_describe_what_the_product_offers(self):
        self.assertEqual(self.guest.get(API + "/engines").status_code, 401)
        found = self.a.get(API + "/engines").raise_for_status().json()
        self.assertEqual([e["id"] for e in found], list(ENGINES))
        orbit = next(e for e in found if e["id"] == "plate-orbit-v1")
        self.assertEqual((orbit["minimumPhotos"], orbit["rounds"]), (24, [12, 12]))
        for engine in found:
            self.assertTrue(engine["limitations"])
            self.assertEqual(
                engine["availability"]["available"], not engine["availability"]["reasons"]
            )

    @unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
    def test_cover_images_belong_to_one_restaurant(self):
        b, _ = self.restaurant("b")
        done = self.a.post(API + "/restaurant/cover", files=picture(1)).raise_for_status().json()
        url = done["branding"]["coverImageUrl"]
        self.assertEqual(self.a.get(url).status_code, 200)
        self.assertEqual(b.get(url).status_code, 404)
        form = b.get(API + "/restaurant").json()
        del form["id"], form["onboarded"]
        form["branding"]["coverImageUrl"] = url
        stolen = b.put(API + "/restaurant", json=form)
        self.assertEqual(stolen.status_code, 422)
        self.assertEqual(stolen.json()["error"]["reason"], "not_your_image")
        self.assertIsNone(b.get(API + "/restaurant").json()["branding"]["coverImageUrl"])
        form["branding"]["coverImageUrl"] = "https://elsewhere.test/a.jpg"
        self.assertEqual(b.put(API + "/restaurant", json=form).status_code, 422)
        self.assertEqual(self.guest.get(url).status_code, 404)
        self.a.put(f"{API}/dishes/{self.dish_a}/publication", json={"published": True})
        self.a.put(API + "/publication", json={"published": True}).raise_for_status()
        self.assertEqual(self.guest.get(url).status_code, 200)
        second = self.a.post(API + "/restaurant/cover", files=picture(2)).json()
        self.assertNotEqual(second["branding"]["coverImageUrl"], url)
        self.assertEqual(self.a.get(url).status_code, 404)
        self.a.delete(API + "/restaurant/cover").raise_for_status()
        self.assertIsNone(self.a.get(API + "/restaurant").json()["branding"]["coverImageUrl"])

    @unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
    def test_capture_photos_are_private_and_a_repeated_request_counts_once(self):
        b, _ = self.restaurant("b")
        sid = self.a.post(API + "/capture-sessions", json={"dishId": self.dish_a}).json()["id"]
        path = f"{API}/capture-sessions/{sid}/frames"
        key = {"Idempotency-Key": "photo-0001"}
        photo = picture(1)
        first = self.a.post(path, files=photo, headers=key).raise_for_status().json()
        again = self.a.post(path, files=photo, headers=key).raise_for_status().json()
        self.assertEqual((again["acceptedCount"], again["rejectedCount"]), (1, 0))
        self.assertEqual(first, again)
        other = self.a.post(path, files=picture(2), headers=key)
        self.assertEqual(other.status_code, 422)
        photos = self.a.get(path).json()
        self.assertEqual([p["position"] for p in photos], [0])
        self.assertEqual(photos[0]["quality"]["original"]["state"], "kept")
        self.assertIn("distance", photos[0]["quality"]["unknown"])
        self.assertEqual(self.a.get(photos[0]["url"]).headers["content-type"], "image/jpeg")
        for client, status in ((b, 404), (self.guest, 401)):
            self.assertEqual(client.get(path).status_code, status)
            self.assertEqual(client.get(photos[0]["url"]).status_code, status)
        self.assertGreater(self.a.get(API + "/storage").json()["captureBytes"], 0)
        with patch.object(product_store, "RESTAURANT_BYTES", 10):
            full = self.a.post(path, files=picture(3)).raise_for_status().json()
        self.assertEqual((full["acceptedCount"], full["status"]), (1, "incomplete"))
        self.assertEqual(full["stop"]["detail"], "storage_full")
        self.assertEqual(full["operationalStatus"], "OPERATIONAL_LIMIT_REACHED")

    @unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
    def test_a_photo_with_a_location_is_not_kept_as_sent(self):
        from PIL import Image

        exif = Image.Exif()
        exif.get_ifd(0x8825)[1] = "N"
        sid = self.a.post(API + "/capture-sessions", json={"dishId": self.dish_a}).json()["id"]
        path = f"{API}/capture-sessions/{sid}/frames"
        self.a.post(path, files=picture(1, exif=exif)).raise_for_status()
        photo = self.a.get(path).json()[0]
        self.assertEqual(photo["quality"]["original"]["state"], "not_kept_location")
        with self.database() as db:
            self.assertEqual(db.execute("SELECT * FROM product_originals").fetchall(), [])
        with Image.open(BytesIO(self.a.get(photo["url"]).content)) as saved:
            self.assertFalse(saved.getexif())

    @unittest.skipUnless(
        find_spec("python_multipart") and find_spec("cv2"), "requires product HTTP extras"
    )
    def test_a_blurred_photo_is_refused_with_its_measurement(self):
        from PIL import Image, ImageFilter

        out = BytesIO()
        image = Image.new("L", (1280, 960), 60)
        image.paste(200, (400, 300, 900, 700))
        image.filter(ImageFilter.GaussianBlur(16)).save(out, "JPEG", quality=95)
        sid = self.a.post(API + "/capture-sessions", json={"dishId": self.dish_a}).json()["id"]
        answer = self.a.post(
            f"{API}/capture-sessions/{sid}/frames",
            files={"image": ("a.jpg", out.getvalue(), "image/jpeg")},
        ).json()
        self.assertEqual((answer["acceptedCount"], answer["rejectedCount"]), (0, 1))
        with self.database() as db:
            record = json.loads(db.execute("SELECT record FROM product_decisions").fetchone()[0])
        self.assertEqual(record["quality"]["focus"], "bad")
        self.assertEqual(record["output"]["selected"]["action"], "retake")
        self.assertEqual(record["output"]["selected"]["reason"], "too_blurry")

    @unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
    def test_small_pictures_and_posters_follow_the_same_access_rules(self):
        from PIL import Image

        out = BytesIO()
        Image.effect_noise((1600, 1200), 60).save(out, "JPEG")
        files = {"image": ("a.jpg", out.getvalue(), "image/jpeg")}
        url = self.a.post(f"{API}/dishes/{self.dish_a}/images", files=files).json()["url"]
        small = self.a.get(url + "?w=400")
        with Image.open(BytesIO(small.content)) as image:
            self.assertEqual(image.size, (400, 300))
        self.assertEqual(self.a.get(url + "?w=401").status_code, 422)
        self.assertEqual(self.guest.get(url + "?w=400").status_code, 404)
        mid = self.build(self.a, self.dish_a)["modelId"]
        model = self.a.post(f"{API}/models/{mid}/poster", files=picture(1)).json()
        poster = model["assets"]["posterUrl"]
        self.a.patch(API + "/dishes", json=dict(ids=[self.dish_a], published=True))
        self.a.put(API + "/publication", json={"published": True}).raise_for_status()
        self.assertEqual(self.guest.get(url + "?w=400").status_code, 200)
        self.assertEqual(self.guest.get(poster).status_code, 404)
        review = f"{API}/models/{mid}/review"
        self.a.post(review, json={"approve": True}).raise_for_status()
        self.assertEqual(self.guest.get(poster).status_code, 200)
        self.a.post(review, json={"approve": False}).raise_for_status()
        self.a.delete(f"{API}/models/{mid}").raise_for_status()
        self.assertEqual(self.a.get(poster).status_code, 404)

    def test_compressed_copies_are_sent_only_to_clients_that_read_them(self):
        ui = self.root / "ui" / "assets"
        ui.mkdir(parents=True)
        (ui / "app.js").write_bytes(b"original")
        (ui / "app.js.br").write_bytes(b"packed")
        for wanted, coding in (
            ("gzip, br", "br"),
            ("br;q=0", None),
            ("identity", None),
        ):
            with self.guest.stream(
                "GET", "/assets/app.js", headers={"Accept-Encoding": wanted}
            ) as answer:
                self.assertEqual(answer.headers.get("content-encoding"), coding)
                self.assertEqual(answer.headers["vary"], "Accept-Encoding")
                self.assertIn("javascript", answer.headers["content-type"])
                self.assertIn("immutable", answer.headers["cache-control"])
                self.assertEqual(b"".join(answer.iter_raw()), b"packed" if coding else b"original")
        self.assertEqual(self.guest.get("/assets/app.js.br").status_code, 404)

    def test_notes_of_the_research_observer_go_with_the_capture(self):
        from hashlib import sha256

        kept, gone = "b" * 32, "a" * 32
        notes = [
            self.root / "e06" / place / (sha256(sid.encode()).hexdigest() + ".json")
            for sid in (gone, kept)
            for place in ("live", "sessions", "decisions", "perception", "feedback")
        ]
        for note in notes:
            note.parent.mkdir(parents=True, exist_ok=True)
            note.write_text("{}")
        with closing(product_store.connect(self.root / "product.sqlite")) as db, db:
            db.execute("INSERT INTO product_cleanup VALUES('run',?)", (gone,))
        cleanup(self.root / "product.sqlite", self.root)
        self.assertEqual([note.exists() for note in notes], 5 * [False] + 5 * [True])

    def test_a_model_travels_compressed_and_leaves_nothing_behind(self):
        from backend.product_rebuild import publish_files

        mid, output = "a" * 32, self.root / "run" / "level" / "output"
        output.mkdir(parents=True)
        for ext in ("glb", "usdz"):
            (output / ("m." + ext)).write_bytes(b"geometry" * 1000)
        assets, _ = publish_files(self.root, self.root / "run", "level", {"model": "m"}, mid)
        self.assertEqual(assets["glbBytes"], 8000)
        email = "a@example.test"
        with closing(product_store.connect(self.root / "product.sqlite")) as db, db:
            db.execute("INSERT INTO assets VALUES(?,?)", (mid, email))
        url = f"{API}/assets/{mid}."
        packed = self.a.get(url + "glb", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(packed.headers["content-encoding"], "gzip")
        self.assertLess(int(packed.headers["content-length"]), 1000)
        self.assertEqual(packed.content, b"geometry" * 1000)
        for ext, headers in (("glb", {"Accept-Encoding": "identity"}), ("usdz", {})):
            answer = self.a.get(url + ext, headers=headers)
            self.assertNotIn("content-encoding", answer.headers)
            self.assertEqual(answer.content, b"geometry" * 1000)
        self.assertEqual(self.guest.get(url + "glb").status_code, 404)
        with closing(product_store.connect(self.root / "product.sqlite")) as db, db:
            db.execute("INSERT INTO product_cleanup VALUES('model',?)", (mid,))
        cleanup(self.root / "product.sqlite", self.root)
        self.assertEqual(list((self.root / "assets").iterdir()), [])

    def test_several_dishes_change_together_or_not_at_all(self):
        dish = self.a.get(f"{API}/dishes/{self.dish_a}").json()
        fields = {k: dish[k] for k in ("categoryId", "description", "ingredients", "allergens")}
        fields |= dict(name="Tea", priceMinor=0, allergensConfirmed=True, diets=[], available=True)
        free = self.a.post(API + "/dishes", json=fields).raise_for_status().json()["id"]
        both = [self.dish_a, free]
        answer = self.a.patch(API + "/dishes", json=dict(ids=both, published=True))
        self.assertEqual(answer.status_code, 409)
        self.assertFalse(any(d["published"] for d in self.a.get(API + "/dishes").json()))
        done = self.a.patch(API + "/dishes", json=dict(ids=both, available=False)).json()
        self.assertEqual([d["available"] for d in done], [False, False])
        other = self.a.post(API + "/categories", json={"name": "Drinks"}).json()["id"]
        moved = self.a.patch(API + "/dishes", json=dict(ids=both, categoryId=other)).json()
        self.assertEqual({d["categoryId"] for d in moved}, {other})
        self.assertEqual([d["available"] for d in moved], [False, False])
        lost = self.a.patch(API + "/dishes", json=dict(ids=both, categoryId="none"))
        self.assertEqual(lost.status_code, 404)
        b, _ = self.restaurant("b")
        stolen = b.patch(API + "/dishes", json=dict(ids=[self.dish_a], available=True))
        self.assertEqual(stolen.status_code, 404)

    def test_nutrition_is_only_what_the_restaurant_states(self):
        path = f"{API}/dishes/{self.dish_a}"
        self.assertIsNone(self.a.get(path).json()["nutrition"])
        stated = {"energyKcal": 640, "proteinG": 21.5}
        self.a.patch(path, json={"nutrition": stated}).raise_for_status()
        expected = stated | {"carbohydrateG": None, "fatG": None}
        self.assertEqual(self.a.get(path).json()["nutrition"], expected)
        self.a.patch(path, json={"name": "Large pie"}).raise_for_status()
        self.assertEqual(self.a.get(path).json()["nutrition"], expected)
        for wrong in ({"energyKcal": -1}, {"fatG": "2"}, {"salt": 1}):
            answer = self.a.patch(path, json={"nutrition": wrong})
            self.assertEqual(answer.status_code, 422)

    def test_password_guessing_is_slowed_down(self):
        self.app.state.throttle = Throttle(limit=3)
        guess = dict(email="a@example.test", password="wrong-password")
        codes = [
            self.guest.post(API + "/account/sign-in", json=guess).status_code for _ in range(4)
        ]
        self.assertEqual(codes, [401, 401, 401, 429])
        self.assertEqual(self.a.get(API + "/dishes").status_code, 200)

    def test_a_new_password_ends_the_other_sign_ins(self):
        second = self.browser()
        login = dict(email="a@example.test", password="local-test-password")
        second.post(API + "/account/sign-in", json=login).raise_for_status()
        change = dict(current="wrong-password", password="another-password")
        self.assertEqual(self.a.post(API + "/account/password", json=change).status_code, 409)
        change["current"] = login["password"]
        self.assertEqual(self.a.post(API + "/account/password", json=change).status_code, 204)
        self.assertEqual(second.get(API + "/dishes").status_code, 401)
        self.assertEqual(self.a.get(API + "/dishes").status_code, 200)
        self.assertEqual(second.post(API + "/account/sign-in", json=login).status_code, 401)

    def test_built_files_are_cached_and_have_the_right_type(self):
        for name in ("index.html", "assets/app-1a2b.js", "demo/models/pie.usdz"):
            file = self.root / "ui" / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(b"x")
        script = self.guest.get("/assets/app-1a2b.js")
        self.assertIn("immutable", script.headers["cache-control"])
        demo = self.guest.get("/demo/models/pie.usdz")
        self.assertEqual(demo.headers["content-type"], "model/vnd.usdz+zip")
        self.assertEqual(self.guest.get("/menu/any").headers["cache-control"], "no-cache")
        self.assertEqual(self.a.get(API + "/dishes").headers["cache-control"], "no-store")


class TraceTests(unittest.TestCase):
    def test_only_surface_engines_are_traced_and_their_command_stays_recorded(self):
        from backend import playground

        seen = {}
        for level in ("colmap-surface-v2", "outline-hull-v1", "burger-profile-v1"):
            folder = Path(self.enterContext(TemporaryDirectory()))
            (folder / "input").mkdir()
            (folder / "input" / "00.jpg").write_bytes(b"x")
            photo = dict(name="00.jpg", input_sha256=playground.digest(folder / "input/00.jpg"))
            trial = dict(commit=playground.VERSIONS[level])

            def checkout(level, directory):
                (directory / "ai").mkdir()
                return {}

            def measured(args, **_):
                seen[level] = args[4:6]
                return subprocess.CompletedProcess(args, 1)

            with (
                patch.object(playground, "checkout", checkout),
                patch.object(playground, "run_measured", measured),
                patch.object(playground, "PROFILES", folder),
            ):
                (folder / (photo["input_sha256"] + ".json")).write_text("{}")
                playground.run_engine(folder, level, trial, [photo])
            self.assertNotIn("ai.engine_trace", trial["command"])
            self.assertEqual(playground.TRACE in trial["measured_by"], level != "burger-profile-v1")
        self.assertEqual(seen["colmap-surface-v2"], ["ai.engine_trace", "scripts.surface"])
        self.assertEqual(seen["outline-hull-v1"], ["ai.engine_trace", "backend.outline_trial"])
        self.assertEqual(seen["burger-profile-v1"][0], "ai.burger_profile")


def turntable(angle, shift=0, width=640):
    """A patterned table that holds still, with a patterned plate that turns on it."""
    import numpy as np
    from PIL import Image, ImageDraw

    def pattern(seed, low, high, shape, cell):
        cells = np.random.default_rng(seed).integers(low, high, shape, "uint8")
        return Image.fromarray(np.kron(cells, np.ones((cell, cell), "uint8")))

    table, plate = pattern(3, 30, 250, (24, 32), 20), pattern(4, 60, 250, (30, 30), 8)
    mask, out = Image.new("L", (240, 240)), BytesIO()
    ImageDraw.Draw(mask).ellipse((0, 0, 239, 239), fill=255)
    table.paste(plate.rotate(angle), (200 + shift, 120), mask)
    table = table.resize((width, width * 3 // 4))
    table.save(out, "JPEG", quality=90)
    return out.getvalue()


@unittest.skipUnless(find_spec("cv2"), "requires OpenCV")
class RepeatTests(unittest.TestCase):
    def test_a_turned_plate_is_a_new_view_and_the_same_view_is_a_repeat(self):
        from ai.frame_selection import Limits
        from backend.product_quality import compare

        moved, _, repeat = compare(turntable(0), turntable(30))
        self.assertLess(moved, Limits().repeat)
        self.assertFalse(repeat)
        self.assertTrue(compare(turntable(0), turntable(0, 1))[2])
        # The same small step is a new view on a walk only when the camera moved enough.
        self.assertTrue(compare(turntable(0), turntable(0, 1), walk=True)[2])
        self.assertTrue(compare(turntable(0), turntable(0, 3))[2])
        self.assertFalse(compare(turntable(0), turntable(0, 3), walk=True)[2])


WALK = dict(
    minimumPhotos=30,
    recommendedPhotos=40,
    maximumPhotos=40,
    rounds=None,
    walk=dict(secondsBetweenPhotos=0.5, longestSide=640),
)


@unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
class WalkTests(Case):
    def test_a_walk_takes_more_photos_in_order_and_other_engines_do_not(self):
        from backend.product_engines import PRODUCT

        names = []

        def engine(folder, level, trial, images):
            from PIL import Image

            names.extend(image["name"] for image in images)
            with Image.open(folder / "input" / "00.jpg") as first:
                names.append(first.size)
            built(folder, level, trial, images)

        level = "outline-hull-v1"
        with (
            patch.dict(PRODUCT, {level: PRODUCT[level] | WALK}),
            patch("backend.product_rebuild.run_engine", engine),
            patch("backend.product_rebuild.verify_geometry", lambda *_: dict(PASSED)),
        ):
            sid = self.a.post(
                API + "/capture-sessions", json=dict(dishId=self.dish_a, engine=level)
            ).json()["id"]
            for step in range(40):
                photo = {"image": ("a.jpg", turntable(step * 9, 0, 800), "image/jpeg")}
                url = f"{API}/capture-sessions/{sid}/frames"
                session = self.a.post(url, files=photo).raise_for_status().json()
            self.assertEqual((session["acceptedCount"], session["status"]), (40, "incomplete"))
            job = self.a.post(API + "/jobs", json={"sessionId": sid}).raise_for_status().json()
            job = self.ended(self.a, job)
        self.assertEqual(job["status"], "succeeded", job["error"])
        self.assertEqual(names, [f"{i:02d}.jpg" for i in range(40)] + [(640, 480)])

    def test_only_a_walk_engine_may_ask_for_more_than_24_photos(self):
        from backend.product_engines import CONFIG, load

        data = json.loads(CONFIG.read_text("utf-8"))
        item = data["engines"]["outline-hull-v1"]
        for change, good in ((WALK, True), (WALK | dict(walk=None), False)):
            path = self.root / "engines.json"
            path.write_text(
                json.dumps(data | dict(engines={"outline-hull-v1": item | change})), "utf-8"
            )
            if good:
                self.assertEqual(load(path)[1]["outline-hull-v1"]["recommendedPhotos"], 40)
            else:
                self.assertRaises(ValueError, load, path)


@unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
class SizeTests(Case):
    FOUND = dict(
        status="estimated", spread=0.01, dimensions_m=[0.12, 0.11, 0.07], display_factor=0.5
    )

    def sized(self, result, card=50):
        """A finished model whose engine reads the card, with a stand-in for the photo step."""
        from backend.product_engines import PRODUCT

        level = "outline-hull-v1"
        with (
            patch.dict(
                PRODUCT, {level: PRODUCT[level] | dict(sizeCard=dict(markerId=0, sideMm=50))}
            ),
            patch("ai.real_size.measure_run", side_effect=result) as step,
            patch("backend.product_rebuild.run_engine", built),
            patch("backend.product_rebuild.verify_geometry", lambda *_: dict(PASSED)),
        ):
            new = dict(dishId=self.dish_a, engine=level) | ({"sizeCardMm": card} if card else {})
            session = self.a.post(API + "/capture-sessions", json=new).raise_for_status().json()
            self.assertEqual(session["sizeCardMm"], card)
            url = f"{API}/capture-sessions/{session['id']}"
            for i in range(4):
                self.a.post(url + "/frames", files=picture(i)).raise_for_status()
            self.a.patch(url, json={"status": "incomplete"}).raise_for_status()
            job = self.a.post(API + "/jobs", json={"sessionId": session["id"]}).json()
            job = self.ended(self.a, job)
        self.assertEqual(job["status"], "succeeded", job["error"])
        return self.a.get(f"{API}/models/{job['modelId']}").json(), step

    def test_a_size_is_verified_only_by_a_ruler_and_only_then_public(self):
        model, step = self.sized(lambda *_: dict(self.FOUND))
        self.assertEqual(step.call_args.args[2:], (50, 0))
        self.assertEqual(model["measurement"]["status"], "estimated")
        self.assertEqual(model["assets"]["scale"], "display_only")
        path = f"{API}/models/{model['id']}"
        self.a.post(path + "/review", json={"approve": True}).raise_for_status()
        self.a.put(f"{API}/dishes/{self.dish_a}/publication", json={"published": True})
        self.a.put(API + "/publication", json={"published": True}).raise_for_status()

        def shown():
            menu = self.guest.get(API + "/public/menus/a").raise_for_status().json()
            return menu["dishes"][0]["model"]["measurement"]

        self.assertIsNone(shown()["dimensionsM"]["value"])

        def resize(source, factor, folder, name):
            self.assertEqual((source.name, factor), (model["id"] + ".glb", 0.5))
            for ext in ("glb", "usdz"):
                (folder / f"{name}.{ext}").write_bytes(b"real size")

        for length, status in ((0.15, "estimated"), (0.118, "verified"), (0.15, "estimated")):
            with patch("ai.real_size.resize", resize):
                answer = self.a.put(path + "/measurement", json={"lengthM": length}).json()
            metric = status == "verified"
            self.assertEqual(answer["assets"]["scale"], "metric" if metric else "display_only")
            for ext in ("glb", "usdz"):
                data = self.guest.get(answer["assets"][ext + "Url"]).raise_for_status().content
                self.assertEqual(data == b"real size", metric)
                self.assertEqual(len(data), answer["assets"][ext + "Bytes"])
            measured = answer["measurement"]
            self.assertEqual(measured["status"], status)
            self.assertEqual(shown()["status"] == "verified", status == "verified")
            if status == "estimated":
                self.assertEqual(measured["dimensionsM"]["reason"], "size_card_disagrees")
                self.assertIsNone(measured["reference"])
                self.assertIsNone(shown()["dimensionsM"]["value"])
        for wrong in (0, -1, 5, "0.1", True, None):
            answer = self.a.put(path + "/measurement", json={"lengthM": wrong})
            self.assertEqual(answer.status_code, 422)
        with patch("ai.real_size.resize", side_effect=OSError("disk")):
            for file in (self.root / "assets").glob("*-m.*"):
                file.unlink()
            answer = self.a.put(path + "/measurement", json={"lengthM": 0.12}).json()
        self.assertEqual(answer["measurement"]["status"], "verified")
        self.assertEqual(answer["assets"]["scale"], "display_only")
        self.guest.get(answer["assets"]["glbUrl"]).raise_for_status()

    def test_a_missing_card_or_a_failed_step_never_costs_the_model(self):
        unclear = dict(status="needs_calibration", reason="marker_not_seen_enough")
        for result, card, reason in (
            (lambda *_: dict(unclear), 50, "size_card_not_seen"),
            (ValueError("broken"), 50, "size_card_unclear"),
            (lambda *_: dict(self.FOUND), None, "no_size_card"),
        ):
            model, _ = self.sized(result, card)
            self.assertEqual(model["measurement"]["dimensionsM"]["reason"], reason)
            answer = self.a.put(f"{API}/models/{model['id']}/measurement", json={"lengthM": 0.1})
            self.assertEqual(answer.json()["error"]["reason"], "no_size_card")

    def test_the_card_needs_an_engine_that_reads_it_and_a_sane_side(self):
        for level, side, reason in (
            ("plate-orbit-v1", 50, "size_card_not_supported"),
            ("outline-hull-v2", 30, "size_card_range"),
            ("outline-hull-v2", "50", "size_card_range"),
        ):
            new = dict(dishId=self.dish_a, engine=level, sizeCardMm=side)
            answer = self.a.post(API + "/capture-sessions", json=new)
            self.assertEqual(answer.status_code, 422)
            self.assertEqual(answer.json()["error"]["reason"], reason)


class AdviceTests(Case):
    def test_research_advice_is_off_by_default_and_changes_nothing_else(self):
        import os
        from hashlib import sha256

        from backend.product_capture import ADVICE, ADVICE_BYTES, snapshot
        from backend.product_server import token_hash

        new = self.a.post(API + "/capture-sessions", json={"dishId": self.dish_a}).json()
        token, sid = token_hash(self.a.cookies["product_session"]), new["id"]
        database = self.root / "product.sqlite"
        file = self.root / "e06" / "live" / (sha256(sid.encode()).hexdigest() + ".json")
        file.parent.mkdir(parents=True)
        good = dict(format=ADVICE, acceptedCount=0, state="advice", target=dict(az=1.0))

        def event(previous=None):
            return snapshot(database, token, sid, previous, None)

        file.write_text(json.dumps(good))
        with patch.dict(os.environ):
            os.environ.pop("MENUAR_E06", None)
            marker, plain = event()
        self.assertIsNone(plain["experimental"])
        with patch.dict(os.environ, MENUAR_E06="1"):
            marker, told = event()
            self.assertEqual(told["experimental"], good)
            same = ("pose", "target", "automaticCapture", "action", "code", "viewpoints")
            self.assertEqual([plain[k] for k in same], [told[k] for k in same])
            self.assertIsNone(event(marker))
            file.write_text(json.dumps(good | dict(state="no_pose")))
            os.utime(file, ns=(1, 1))
            marker, told = event(marker)
            self.assertEqual(told["experimental"]["state"], "no_pose")
            self.assertIsNone(told["photo"])
            large = json.dumps(good | dict(note="x" * ADVICE_BYTES))
            for text in (json.dumps(good | dict(acceptedCount=1)), "{", "[]", "null", large):
                file.write_text(text)
                self.assertIsNone(event()[1]["experimental"], text[:40])
            file.unlink()
            self.assertIsNone(event()[1]["experimental"])


class ResearchPageTests(Case):
    def test_the_comparison_needs_the_switch_and_a_signed_in_owner(self):
        import os

        folder = self.root / "outer"
        app = create_app(folder / "product")
        path, file = API + "/research/e06", folder / "e06" / "dashboard.json"
        with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as owner:
            account = dict(email="r@example.test", password="local-test-password", name="r")
            with patch.dict(os.environ, MENUAR_E06="1"):
                self.assertEqual(owner.get(path).status_code, 401)
                owner.post(API + "/account/sign-up", json=account).raise_for_status()
                self.assertEqual(owner.get(path).json()["error"]["reason"], "no_data")
                file.parent.mkdir(parents=True)
                file.write_bytes(b'{"kept": "as it is"}')
                answer = owner.get(path)
                self.assertEqual((answer.status_code, answer.content), (200, file.read_bytes()))
                self.assertEqual(answer.headers["cache-control"], "no-store")
            with patch.dict(os.environ):
                os.environ.pop("MENUAR_E06", None)
                self.assertEqual(owner.get(path).status_code, 404)


@unittest.skipUnless(find_spec("python_multipart"), "requires product HTTP extras")
class StartPageTests(Case):
    def test_a_workspace_without_restaurant_details_captures_builds_and_reviews(self):
        """What the direct capture page does: nobody typed a name, a price or allergens."""
        api = self.browser()
        account = dict(email="start-1@example.test", password="local-test-password", name="Test")
        api.post(API + "/account/sign-up", json=account).raise_for_status()
        category = api.post(API + "/categories", json={"name": "Test"}).json()["id"]
        lists = dict(ingredients=[], allergens=[], allergensConfirmed=False, diets=[])
        fields = dict(categoryId=category, name="Test", description="", priceMinor=0)
        dish = api.post(API + "/dishes", json=fields | lists | dict(available=True)).json()["id"]
        body = dict(dishId=dish, engine="outline-hull-v2")
        sid = api.post(API + "/capture-sessions", json=body).raise_for_status().json()["id"]
        photo = api.post(f"{API}/capture-sessions/{sid}/frames", files=picture(1))
        self.assertEqual(photo.status_code, 200, photo.text)
        self.assertEqual(self.a.get(f"{API}/capture-sessions/{sid}").status_code, 404)
        self.assertEqual(self.guest.get(f"{API}/capture-sessions/{sid}").status_code, 401)

        job = self.build(api, dish)
        self.assertEqual(job["status"], "succeeded", job["error"])
        model = api.get(API + "/models").json()[0]
        review = api.post(f"{API}/models/{model['id']}/review", json=dict(approve=True))
        self.assertEqual(review.json()["review"], "approved")
        for path in (f"dishes/{dish}/publication", "publication"):
            answer = api.put(f"{API}/{path}", json=dict(published=True))
            self.assertEqual(answer.status_code, 409)

    def test_many_new_workspaces_from_one_phone_are_not_slowed_down(self):
        for i in range(12):
            account = dict(email=f"s{i}@example.test", password="local-test-password", name="Test")
            answer = self.browser().post(API + "/account/sign-up", json=account)
            self.assertEqual(answer.status_code, 200)


class CheckerTests(unittest.TestCase):
    """The geometry check runs from a pinned commit, so an edit cannot change a verdict."""

    def pinned(self, name):
        from backend.product_engines import CHECKER, ROOT

        answer = subprocess.run(
            ["git", "show", f"{CHECKER['commit']}:{name}"], cwd=ROOT, capture_output=True
        )
        if answer.returncode:
            self.skipTest("the pinned commit is not in this checkout")
        return answer.stdout

    def test_the_pin_holds_every_project_file_the_checker_imports(self):
        import ast

        from backend.product_engines import CHECKER, ROOT

        for name in CHECKER["sources"]:
            needed = set()
            # The checker imports inside functions too, which the engine catalog does not look at.
            for node in ast.walk(ast.parse(self.pinned(name))):
                if isinstance(node, ast.Import):
                    needed |= {alias.name for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    needed |= {node.module, *(f"{node.module}.{a.name}" for a in node.names)}
            files = {module.replace(".", "/") + ".py" for module in needed}
            local = {file for file in files if "/" in file and (ROOT / file).is_file()}
            self.assertLessEqual(local, set(CHECKER["sources"]), name)

    def test_the_trace_is_written_by_the_version_the_checker_was_pinned_with(self):
        from backend.playground import ROOT, TRACE

        on_disk = (ROOT / TRACE).read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(on_disk, self.pinned(TRACE), "pin a new checker commit")

    @unittest.skipUnless(find_spec("cv2") and find_spec("scipy"), "requires the engines group")
    def test_the_pinned_checker_runs_and_is_recorded(self):
        from backend.product_engines import CHECKER
        from backend.product_rebuild import verify_geometry

        self.pinned(CHECKER["sources"][0])
        folder = Path(self.enterContext(TemporaryDirectory()))
        output = folder / "colmap-surface-v2" / "output"
        output.mkdir(parents=True)
        (output / "test.glb").write_bytes(b"not a model")
        trial = dict(model="test")
        check = verify_geometry(folder, "colmap-surface-v2", trial)
        self.assertNotEqual(check["status"], "passed")
        self.assertEqual(trial["checked_by"]["commit"], CHECKER["commit"])
        log = (folder / "colmap-surface-v2" / "geometry-check.log").read_text("utf-8")
        self.assertNotIn("ModuleNotFoundError", log)
        self.assertTrue((folder / "colmap-surface-v2" / "geometry-check.json").is_file(), log)


class RecordTests(unittest.TestCase):
    def test_private_data_never_becomes_training_data(self):
        private = dict(dataClass=records.PRIVATE, group="dish")
        for purpose in records.PURPOSES:
            with self.subTest(purpose=purpose), self.assertRaises(ValueError):
                records.assign(private, purpose)

    def test_purposes_need_a_licence_and_stay_apart(self):
        terms = dict(name="CC BY 4.0", permits=["training", "testing"])
        clip = dict(dataClass=records.LICENSED, group="clip-1", license=terms)
        train = records.assign(clip, "training")
        with self.assertRaises(ValueError):
            records.assign(train, "testing")
        with self.assertRaises(ValueError):
            records.assign(clip, "validation")
        with self.assertRaises(ValueError):
            records.assign(dict(dataClass=records.SYNTHETIC, group="r"), "testing")
        self.assertEqual(records.leaks([train, clip | dict(purpose="testing")]), ["clip-1"])


if __name__ == "__main__":
    unittest.main()
