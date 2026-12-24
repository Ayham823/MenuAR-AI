"""Versioned generation remains opt-in and uses the local Research binding."""

import re
import unittest
from base64 import b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from test_capture_plan import receipt as capture

from backend.app import create_app
from backend.level_generation import LEVEL, Generation
from scripts.launch_workspace import close_settings, open_settings


def jpeg(index: int) -> str:
    image = Image.new("RGB", (16, 16))
    image.putpixel((index % 16, index // 16), (255, 255, 255))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=95)
    return b64encode(buffer.getvalue()).decode("ascii")


def wait_for(store: Generation, run: Mock, calls: int) -> None:
    """The run starts on its own thread."""
    limit = monotonic() + 10
    while run.call_count < calls and monotonic() < limit:
        sleep(0.01)
    while store.lock.locked() and monotonic() < limit:
        sleep(0.01)


class GenerationRoutes(unittest.TestCase):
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
        self.page = f"/ai/generate/{LEVEL}"
        self.api = "/api/v1/workspace/research/generation"
        response = self.client.get(self.page)
        self.assertEqual(response.status_code, 200)
        context = re.search(r'name="workspace-context" content="([a-f0-9]+)"', response.text)[1]
        self.headers = {"X-Workspace-Context": context}

    def test_default_reader_can_open_instructions_but_cannot_generate(self):
        response = self.client.post(self.api, headers=self.headers, json={"level": LEVEL})
        self.assertEqual(response.status_code, 503)
        self.assertIn("Generation is off", self.client.get(self.page).text)

    def test_only_matching_context_can_submit_to_configured_version(self):
        run_id = uuid4()
        submit = Mock(return_value=run_id)
        self.app.state.generation = SimpleNamespace(submit=submit)
        photos = ["test data"] * 4
        request = {"level": LEVEL, "photos": photos}
        self.assertEqual(self.client.post(self.api, json=request).status_code, 409)
        self.assertEqual(
            self.client.post(
                self.api, headers=self.headers, json=request | {"level": "bad"}
            ).status_code,
            422,
        )
        submit.assert_not_called()
        response = self.client.post(self.api, headers=self.headers, json=request)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["url"], f"{self.page}/{run_id.hex}")
        submit.assert_called_once_with(photos, None)
        self.client.post(self.api, headers=self.headers, json=request | {"parent": run_id.hex})
        submit.assert_called_with(photos, run_id)
        wrong = self.client.post(self.api, headers=self.headers, json=request | {"parent": "../x"})
        self.assertEqual((wrong.status_code, submit.call_count), (422, 2))

    def test_added_photos_join_the_same_session_and_show_what_they_changed(self):
        store = Generation(self.state)
        self.app.state.generation = store

        def finish(run_id, receipt):
            count = len(receipt["photos"])
            found = capture([index * 10 for index in range(count)])["metrics"]
            found |= {"registered": count, "mean_reprojection_px": 0.5}
            store.write(
                store.directory(run_id), receipt | {"status": "succeeded", "metrics": found}
            )
            store.lock.release()

        with patch.object(store, "run", side_effect=finish) as run:
            first = store.submit([jpeg(index) for index in range(5)])
            wait_for(store, run, 1)
            page = self.client.get(f"{self.page}/{first.hex}").text
            self.assertIn("Next 8 photos to take", page)
            self.assertIn("Keep walking the same way past photo 5", page)
            with self.assertRaisesRegex(ValueError, "at least one"):
                store.submit([], first)
            with self.assertRaisesRegex(ValueError, "distinct"):
                store.submit([jpeg(0)], first)
            second = store.submit([jpeg(5), jpeg(6)], first)
            wait_for(store, run, 2)
        receipt = store.read(second)
        self.assertEqual(
            receipt["lineage"], {"kind": "added", "run": first.hex, "earlier_photos": 5}
        )
        self.assertEqual(
            [photo["sha256"] for photo in receipt["photos"][:5]],
            [photo["sha256"] for photo in store.read(first)["photos"]],
        )
        page = self.client.get(f"{self.page}/{second.hex}").text
        self.assertIn("2 of 2 added photos were linked", page)
        self.assertIn(f'<a href="{self.page}/{first.hex}">', page)
        (store.directory(first) / "original" / "00.jpg").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            store.submit([jpeg(7)], first)
        self.assertFalse(store.lock.locked())

    def test_history_and_local_photos_survive_restart(self):
        store = Generation(self.state)
        item = uuid4()
        path = store.directory(item)
        (path / "original").mkdir(parents=True)
        (path / "original" / "00.jpg").write_bytes(b"private photo fixture")
        store.write(
            path,
            {
                "id": item.hex,
                "photos": [
                    {"name": "00.jpg", "sha256": sha256(b"private photo fixture").hexdigest()}
                ],
                "status": "processing",
            },
        )
        self.app.state.generation = Generation(self.state)
        page = self.client.get(f"{self.page}/{item.hex}")
        self.assertIn("Interrupted", page.text)
        self.assertIn("Original 1", page.text)
        photo = f"{self.page}/{item.hex}/photo/original/0"
        self.assertEqual(self.client.get(photo).content, b"private photo fixture")
        self.assertEqual(
            self.client.get(photo, headers={"Origin": "https://invalid.example"}).status_code, 403
        )
