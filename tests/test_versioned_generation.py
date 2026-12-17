"""Versioned generation remains opt-in and uses the local Research binding."""

import re
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.level_generation import LEVEL, Generation
from scripts.launch_workspace import close_settings, open_settings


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
        self.assertEqual(response.json()["url"], f"/ai/results/run-{run_id.hex}")
        submit.assert_called_once_with(photos)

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
        self.assertIn("Original photo 1", page.text)
        self.assertTrue(str(page.url).endswith(f"/ai/results/run-{item.hex}"))
        photo = f"{self.page}/{item.hex}/photo/original/0"
        self.assertEqual(self.client.get(photo).content, b"private photo fixture")
        self.assertEqual(
            self.client.get(photo, headers={"Origin": "https://invalid.example"}).status_code, 403
        )
