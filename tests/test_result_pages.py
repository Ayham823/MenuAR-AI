"""One result page per experiment, runnable versions first, run comparison and same-session runs."""

import base64
import json
import re
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.capture_coverage import advice, coverage
from backend.level_generation import LEVEL, Generation
from frontend import models
from scripts.launch_workspace import close_settings, open_settings
from scripts.levels import load
from tests.test_models_viewer import make


def ring(count: int, skip=()) -> list[dict]:
    """Cameras on a unit circle looking at the origin, every 360/count degrees."""
    from math import cos, radians, sin

    cameras = []
    for index in range(count):
        if index in skip:
            continue
        angle = radians(index * 360 / count)
        center = [cos(angle), sin(angle), 0.2]
        cameras.append(
            {
                "name": f"{index:02d}.jpg",
                "center": center,
                "direction": [-center[0], -center[1], -0.2],
                "points": 500,
            }
        )
    return cameras


class Pages(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.state = Path(self.folder.name)
        settings, tokens = open_settings(self.state, 8765)
        self.addCleanup(close_settings, settings, tokens)
        self.app = create_app(settings)
        self.client = self.enterContext(
            TestClient(self.app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 55555))
        )
        page = self.client.get("/ai/evolution")
        self.context = re.search(r'name="workspace-context" content="([a-f0-9]+)"', page.text)[1]
        self.headers = {"X-Workspace-Context": self.context}

    def run_fixture(self, store, photos, metrics=None, lineage=None, status="succeeded"):
        """A saved run receipt with real JPEG-like bytes on disk, without starting the engine."""
        run = uuid4()
        path = store.directory(run)
        (path / "original").mkdir(parents=True)
        (path / "input").mkdir()
        recorded = []
        for index, raw in enumerate(photos):
            (path / "original" / f"{index:02d}.jpg").write_bytes(raw)
            (path / "input" / f"{index:02d}.jpg").write_bytes(raw + b"-input")
            recorded.append(
                {
                    "name": f"{index:02d}.jpg",
                    "sha256": sha256(raw).hexdigest(),
                    "input_sha256": sha256(raw + b"-input").hexdigest(),
                }
            )
        receipt = {
            "id": run.hex,
            "level": LEVEL,
            "status": status,
            "created_at": "2026-12-17T12:00:00+00:00",
            "photos": recorded,
            "elapsed_seconds": 80.0,
        }
        if metrics:
            receipt["metrics"] = metrics
        if lineage:
            receipt["lineage"] = lineage
        store.write(path, receipt)
        return run

    def test_every_saved_record_has_one_result_page_and_negatives_stay(self):
        for ident, level in load().items():
            page = self.client.get(f"/ai/results/{ident}")
            self.assertEqual(page.status_code, 200, ident)
            self.assertIn(level["outcome"], page.text)
            self.assertIn("not a version you can run", page.text)
        burger = self.client.get("/ai/results/L12-real-food-burger-pilot").text
        self.assertIn("badge--bad", burger)
        self.assertIn("Phone sharing is off for this result", burger)
        self.assertNotIn('href="/ai/qr"', burger)
        self.assertEqual(self.client.get("/ai/results/L99-missing").status_code, 404)

    def test_navigation_has_one_route_to_each_result(self):
        evolution = self.client.get("/ai/evolution").text
        nav = evolution.split('id="workspace-nav"', 1)[1].split("</nav>", 1)[0]
        self.assertNotIn("/ai/3d-ar", nav)
        self.assertNotIn("/ai/qr", nav)
        self.assertLess(evolution.index('id="versions"'), evolution.index('id="history"'))
        self.assertIn("Experiment history", evolution)
        self.assertIn('href="/ai/generate/colmap-sparse-v1"', evolution)
        for ident in load():
            self.assertIn(f'href="/ai/results/{ident}"', evolution)
        self.assertNotIn('href="/ai/qr"', self.client.get("/ai").text)
        # Earlier addresses keep working.
        self.assertEqual(self.client.get("/ai/qr").status_code, 200)
        moved = self.client.get("/ai/3d-ar", follow_redirects=False)
        self.assertEqual(moved.headers["location"], "/ai/evolution")

    def test_saved_model_opens_on_its_record_result_page(self):
        saved = make(self.state / "models")
        self.app.state.ar_models = saved
        entry = models.by_level(saved)["L05-p03-incremental-study"]
        moved = self.client.get(f"/ai/3d-ar?model={entry.ident}", follow_redirects=False)
        self.assertEqual(moved.headers["location"], "/ai/results/L05-p03-incremental-study")
        page = self.client.get("/ai/results/L05-p03-incremental-study").text
        self.assertIn(f'data-model="{entry.ident}"', page)
        self.assertIn(f"/ai/models/{entry.ident}/download/glb", page)

    def test_run_page_shows_flow_versions_guidance_and_counterparts(self):
        store = Generation(self.state)
        self.app.state.generation = store
        self.app.state.generations = {LEVEL: store}
        photos = [f"photo {index}".encode() for index in range(8)]
        cameras = ring(8, skip=(3,))
        first = self.run_fixture(
            store,
            photos,
            {"registered": 7, "points": 900, "mean_reprojection_px": 0.7, "cameras": cameras},
        )
        second = self.run_fixture(
            store, photos, {"registered": 8, "points": 1200, "mean_reprojection_px": 0.6}
        )
        page = self.client.get(f"/ai/results/run-{first.hex}").text
        for text in (
            "Original",
            "Processed for the engine",
            "3D result",
            "Generate with this version",
            "What this version changes",
            "Add photos to this session",
            "Photo 4 could not be linked",
            f"/ai/compare?a=run-{first.hex}&amp;b=run-{second.hex}",
            "same photos",
        ):
            self.assertIn(text, page)
        self.assertEqual(page.count('class="photo-pick"'), 8)
        self.assertEqual(page.count("not linked"), 1)
        compare = self.client.get(f"/ai/compare?a=run-{first.hex}&b=run-{second.hex}").text
        self.assertIn("Same 8 photos", compare)
        self.assertIn('badge--good">+1', compare)  # one more photo linked
        self.assertIn('badge--good">-0.1', compare)  # lower reprojection error
        picker = self.client.get("/ai/compare").text
        self.assertIn('id="compare-runs"', picker)
        old = self.client.get(f"/ai/generate/{LEVEL}/{first.hex}", follow_redirects=False)
        self.assertEqual(old.headers["location"], f"/ai/results/run-{first.hex}")

    def test_added_photos_reuse_the_verified_session_and_keep_the_earlier_run(self):
        store = Generation(self.state)
        earlier = self.run_fixture(store, [b"one", b"two", b"three", b"four"])
        self.assertEqual(
            [base64.b64decode(item) for item in store.originals(earlier)],
            [b"one", b"two", b"three", b"four"],
        )
        run = uuid4()
        submit = Mock(return_value=run)
        self.app.state.generation = SimpleNamespace(
            submit=submit, originals=store.originals, read=store.read
        )
        response = self.client.post(
            "/api/v1/workspace/research/generation",
            headers=self.headers,
            json={"level": LEVEL, "parent": earlier.hex, "photos": ["new"]},
        )
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["url"], f"/ai/results/run-{run.hex}")
        photos, lineage = submit.call_args.args
        self.assertEqual(len(photos), 5)
        self.assertEqual(photos[-1], "new")
        self.assertEqual(lineage, {"kind": "added", "run": earlier.hex, "earlier_photos": 4})
        empty = self.client.post(
            "/api/v1/workspace/research/generation",
            headers=self.headers,
            json={"level": LEVEL, "parent": earlier.hex, "photos": []},
        )
        self.assertEqual(empty.status_code, 422)
        (store.directory(earlier) / "original" / "01.jpg").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            store.originals(earlier)
        receipt = json.loads((store.directory(earlier) / "run.json").read_text("utf-8"))
        self.assertNotIn("lineage", receipt)

    def test_run_page_plans_the_next_photos_and_child_shows_what_they_filled(self):
        from backend.capture_plan import STEP, plan

        store = Generation(self.state)
        self.app.state.generation = store
        self.app.state.generations = {LEVEL: store}
        ground = {"normal": [0, 0, 1], "point": [0, 0, 0], "inlier_share": 0.6}
        arc = [{**camera, "points": 500} for camera in ring(36)[:7]]  # 0-60 degrees, one side
        parent_metrics = {"registered": 7, "points": 900, "cameras": arc, "ground": ground}
        parent = self.run_fixture(store, [f"p{i}".encode() for i in range(7)], parent_metrics)
        page = self.client.get(f"/ai/results/run-{parent.hex}").text
        self.assertIn("Next 8 photos to take", page)
        self.assertIn('class="capture-map"', page)
        self.assertIn("Keep walking the same way past photo 7", page)
        shots = plan(json.loads((store.directory(parent) / "run.json").read_text("utf-8")))
        first = shots["shots"][0]
        self.assertEqual(round(first["azimuth"]), 60 + STEP)
        # The child adds one photo at shot A, in a model turned by 90 degrees.
        from math import cos, radians, sin

        cameras = []
        for index, angle in enumerate([*range(0, 61, 10), 60 + STEP]):
            a = radians(angle + 90)
            center = [cos(a), sin(a), 0.2]
            cameras.append(
                {
                    "name": f"{index:02d}.jpg",
                    "center": center,
                    "direction": [-center[0], -center[1], -0.2],
                    "points": 500,
                }
            )
        child = self.run_fixture(
            store,
            [f"p{i}".encode() for i in range(7)] + [b"new"],
            {"registered": 8, "points": 1100, "cameras": cameras, "ground": ground},
            lineage={"kind": "added", "run": parent.hex, "earlier_photos": 7},
        )
        page = self.client.get(f"/ai/results/run-{child.hex}").text
        self.assertIn("What the added photos changed", page)
        self.assertIn("1 of 1 added photos linked", page)
        self.assertIn("They filled\n      1 of the 8 shots", page)
        self.assertIn("(photo 8)", page)
        self.assertEqual(page.count("still open"), 7)

    def test_v2_run_shows_its_masks_and_links_the_v1_comparison(self):
        import numpy as np
        from PIL import Image

        from ai import food_mask
        from backend.level_generation import LEVEL_V2, MASK_KINDS
        from tests.test_food_mask import plated

        v1, v2 = Generation(self.state), Generation(self.state, LEVEL_V2)
        self.app.state.generations = {LEVEL: v1, LEVEL_V2: v2}
        self.app.state.generation = v1
        photos = [b"same photo 0", b"same photo 1", b"same photo 2"]
        first = self.run_fixture(v1, photos, {"registered": 3, "points": 900})
        second = self.run_fixture(v2, photos, {"registered": 3, "points": 900})
        folder = v2.directory(second)
        receipt = json.loads((folder / "run.json").read_text("utf-8"))
        image, food, plate = plated()
        images = []
        for index, entry in enumerate(receipt["photos"]):
            buffer = BytesIO()
            image.save(buffer, format="JPEG", quality=90)
            (folder / "input" / entry["name"]).write_bytes(buffer.getvalue())
            entry["input_sha256"] = sha256(buffer.getvalue()).hexdigest()
            item = {"name": entry["name"]}
            for kind, mask in zip(MASK_KINDS, (food, plate), strict=True):
                path = folder / "mask" / kind / f"{entry['name']}.png"
                path.parent.mkdir(parents=True, exist_ok=True)
                food_mask.save_png(mask, path)
                item[f"{kind}_sha256"] = sha256(path.read_bytes()).hexdigest()
            images.append(item)
        receipt["level"] = LEVEL_V2
        receipt["mask"] = {"variant": "food_post", "method": "plate-contrast-v1", "seconds": 0.4}
        receipt["mask"]["images"] = images
        receipt["food_metrics"] = {"food_points_kept": 700, "non_food_share_removed": 0.2222}
        v2.write(folder, receipt)

        page = self.client.get(f"/ai/results/run-{second.hex}").text
        self.assertIn(f"/ai/generate/{LEVEL_V2}/{second.hex}/photo/mask/0", page)
        self.assertIn("plate-contrast-v1 mask saved with this run", page)
        self.assertIn(f"/ai/compare?a=run-{first.hex}&amp;b=run-{second.hex}", page)
        self.assertIn("Compare v1 vs v2 on these photos", page)
        self.assertIn("22.2%", page)
        # The v1 page links the same pair in the same order.
        self.assertIn("Compare v1 vs v2", self.client.get(f"/ai/results/run-{first.hex}").text)
        view = self.client.get(f"/ai/generate/{LEVEL_V2}/{second.hex}/photo/mask/1")
        self.assertEqual(view.status_code, 200)
        shown = np.asarray(Image.open(BytesIO(view.content)))
        self.assertGreater(shown[food].mean(), shown[~plate].mean() + 20)  # food kept bright
        compare = self.client.get(f"/ai/compare?a=run-{first.hex}&b=run-{second.hex}").text
        self.assertIn("Food points kept", compare)
        self.assertIn(f"{second.hex}/photo/mask/2", compare)
        self.assertIn(f"{first.hex}/photo/input/2", compare)
        # v1 keeps no masks; a changed mask is refused, never shown.
        self.assertEqual(
            self.client.get(f"/ai/generate/{LEVEL}/{first.hex}/photo/mask/0").status_code, 404
        )
        (folder / "mask" / "food" / "01.jpg.png").write_bytes(b"changed")
        self.assertEqual(
            self.client.get(f"/ai/generate/{LEVEL_V2}/{second.hex}/photo/mask/1").status_code, 409
        )


class Coverage(unittest.TestCase):
    def test_photos_from_one_spot_count_as_one_viewpoint(self):
        cameras = ring(6)
        for copy in (1, 2):  # photos 2 and 3 repeat photo 1's position
            cameras[copy] = {**cameras[0], "name": f"{copy:02d}.jpg"}
        found = coverage(
            {
                "photos": [{"name": f"{i:02d}.jpg"} for i in range(6)],
                "metrics": {"cameras": cameras},
            }
        )
        self.assertEqual(found["distinct"], 4)
        self.assertEqual(found["repeated"], [1, 2])
        self.assertIn("Photos 2, 3 were taken from the same spot", advice(found)[0])
        full = coverage(
            {
                "photos": [{"name": f"{i:02d}.jpg"} for i in range(6)],
                "metrics": {"cameras": ring(6)},
            }
        )
        self.assertEqual((full["distinct"], full["repeated"]), (6, []))

    def test_open_side_and_unlinked_photo_are_named(self):
        receipt = {
            "photos": [{"name": f"{index:02d}.jpg"} for index in range(12)],
            "metrics": {"cameras": ring(12, skip=(4, 5, 6, 11))},
        }
        found = coverage(receipt)
        self.assertEqual(found["unlinked"], [4, 5, 6, 11])
        self.assertEqual(found["gap_degrees"], 120)
        self.assertEqual({found["gap_after"], found["gap_before"]}, {3, 7})
        tips = advice(found)
        self.assertIn("Photos 5, 6, 7, 12 could not be linked", tips[0])
        self.assertIn("between photo", tips[1])

    def test_full_ring_needs_no_side_and_old_receipts_have_no_guidance(self):
        full = coverage(
            {
                "photos": [{"name": f"{i:02d}.jpg"} for i in range(18)],
                "metrics": {"cameras": ring(18)},
            }
        )
        self.assertEqual(full["unlinked"], [])
        self.assertIn("Every photo is linked", advice(full)[0])
        self.assertIsNone(coverage({"photos": [{"name": "00.jpg"}], "metrics": {"registered": 1}}))
        self.assertEqual(advice(None), [])


if __name__ == "__main__":
    unittest.main()
