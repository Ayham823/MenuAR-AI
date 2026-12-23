"""Status, doctor and sync for one computer, and the measurement of Playground engines."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from backend import measured_run, playground
from scripts import data_versions, workspace


class WorkspaceActionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.records = self.root / "records.json"
        self.book = {
            "format": data_versions.FORMAT,
            "collections": {
                "unit": {"path": "unit", "scope": "private-team", "rights": "authored"}
            },
            "versions": [],
        }
        self.records.write_text(json.dumps(self.book), "utf-8")
        self.store = data_versions.Store(self.root / "data", self.records)
        self.store.data.mkdir()
        self.local = {
            "fetched": True,
            "branch": "main",
            "head": "a" * 40,
            "behind_main": 0,
            "ahead_of_main": 0,
            "uncommitted": [],
        }
        for target, name, value in (
            (workspace.resume, "local_state", lambda fetch: self.local),
            (workspace.sync_data, "deliveries", lambda: []),
            (workspace.sync_data, "default_sources", lambda: []),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def rows(self, action, **options) -> dict:
        return {row["name"]: row for row in action(self.store, **options)}

    def test_status_says_what_to_do_next(self):
        (self.store.data / "unit").mkdir()
        (self.store.data / "unit" / "a.txt").write_text("a")
        (self.store.data / "stray").mkdir()
        rows = self.rows(workspace.status, offline=True)
        self.assertIn("publish unit", rows["Data unit"]["action"])
        self.assertEqual(rows["Folder stray"]["state"], "note")
        self.assertEqual(rows["Code"]["state"], "ok")

    def test_sync_moves_only_a_clean_main_forward(self):
        self.local["behind_main"] = 2
        for change, moved in (
            ({}, True),
            ({"uncommitted": [" M file"]}, False),
            ({"branch": "work"}, False),
            ({"ahead_of_main": 1}, False),
        ):
            state = {**self.local, **change}
            with (
                self.subTest(change),
                mock.patch.object(workspace.resume, "local_state", lambda fetch, s=state: s),
                mock.patch.object(workspace.registry, "git", return_value="") as git,
            ):
                rows = self.rows(workspace.sync, offline=True)
                self.assertEqual(git.called, moved)
                self.assertEqual("left alone" in rows["Code"]["action"], not moved)

    def test_sync_reports_an_unavailable_store_and_continues(self):
        self.book["versions"].append(
            {
                "collection": "unit",
                "version": "v1",
                "parents": [],
                "manifest_sha256": "0" * 64,
                "dvc_md5": "0" * 32 + ".dir",
            }
        )
        self.records.write_text(json.dumps(self.book), "utf-8")

        def unavailable(*_):
            raise ValueError("store is offline")

        self.store.run = unavailable
        row = self.rows(workspace.sync, offline=True)["Data unit"]
        self.assertEqual(row["state"], "note")
        self.assertIn("store is offline", row["detail"])

    def test_sync_looks_in_the_drive_folder_of_each_delivery(self):
        shared = self.root / "MenuAR-AI"
        (shared / "sync-unit").mkdir(parents=True)
        item = {"version": "unit.1", "drive_folder": "My Drive/MenuAR-AI/sync-unit"}
        with (
            mock.patch.object(self.store, "remote", lambda: shared / "dvc-store"),
            mock.patch.object(workspace.sync_data, "deliveries", lambda: [item]),
            mock.patch.object(workspace.sync_data, "sync", return_value={"ok": True}) as sync,
        ):
            rows = self.rows(workspace.sync, offline=True)
        self.assertEqual(sync.call_args.args[1], [shared / "sync-unit"])
        self.assertEqual(rows["Delivery unit.1"]["state"], "ok")

    def test_status_sees_a_restored_version(self):
        self.book["versions"].append(
            {
                "collection": "unit",
                "version": "v1",
                "parents": [],
                "manifest_sha256": "0" * 64,
                "dvc_md5": "0" * 32 + ".dir",
            }
        )
        self.records.write_text(json.dumps(self.book), "utf-8")
        self.assertEqual(self.store.status()["collections"][0]["state"], "not on this computer")
        (self.store.data / "versions" / "unit" / "v1").mkdir(parents=True)
        self.assertEqual(self.store.status()["collections"][0]["state"], "newest version restored")

    def test_doctor_names_missing_tools_and_lost_commits(self):
        lost = [{"id": "x", "ok": False}]
        with (
            mock.patch.object(workspace.shutil, "which", return_value=None),
            mock.patch.object(workspace.registry, "verify", return_value=lost),
        ):
            rows = self.rows(workspace.doctor, state=self.root / "none")
        self.assertEqual(rows["git"]["state"], "problem")
        self.assertEqual(rows["docker"]["state"], "note")
        self.assertIn("--fetch", rows["Old versions"]["action"])


class PlaygroundMeasurementTests(unittest.TestCase):
    def test_a_historical_engine_is_measured_from_its_own_folder(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "scripts").mkdir()
            (root / "scripts" / "__init__.py").touch()
            (root / "scripts" / "old_engine.py").write_text(
                "import sys\nprint('old', sys.argv[1])\nsys.exit(2)\n"
            )
            playground.meter(root)
            result = subprocess.run(
                [
                    sys.executable,
                    *("-m", "backend.measured_run", "resources.json", "scripts.old_engine", "x"),
                ],
                cwd=root,
                capture_output=True,
                text=True,
                env={**playground.os.environ, "PYTHONPATH": ""},
            )
            self.assertEqual((result.returncode, result.stdout.strip()), (2, "old x"))
            usage = measured_run.read(root / "resources.json")
            self.assertGreater(usage["peak_rss_bytes"], 0)
            self.assertGreaterEqual(usage["cpu_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
