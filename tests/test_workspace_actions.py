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
                "unit": {
                    "path": "unit",
                    "scope": "private-team",
                    "types": [".txt"],
                    "rights": "authored",
                }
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

    def version(self) -> dict:
        return {
            "collection": "unit",
            "version": "2099-01-01-" + "0" * 12,
            "parents": [],
            "manifest_sha256": "0" * 64,
            "dvc_md5": "0" * 32 + ".dir",
        }

    def test_sync_separates_an_absent_version_from_a_damaged_one(self):
        self.book["versions"].append(self.version())
        self.records.write_text(json.dumps(self.book), "utf-8")
        row = self.rows(workspace.sync, offline=True)["Data unit"]
        self.assertEqual(row["state"], "note")
        self.assertIn("not in the store", row["detail"])

        def damaged(*_):
            raise data_versions.Damaged("restored files do not match the record")

        with (
            mock.patch.object(self.store, "in_store", return_value=True),
            mock.patch.object(self.store, "restore", damaged),
        ):
            row = self.rows(workspace.sync, offline=True)["Data unit"]
        self.assertEqual(row["state"], "problem")
        self.assertIn("do not match", row["detail"])

    def test_sync_still_names_local_work_after_a_restore(self):
        self.book["versions"].append(self.version())
        self.records.write_text(json.dumps(self.book), "utf-8")
        (self.store.data / "unit").mkdir()
        (self.store.data / "unit" / "a.txt").write_text("mine")
        done = {"status": "restored", "into": "x"}
        with (
            mock.patch.object(self.store, "in_store", return_value=True),
            mock.patch.object(self.store, "restore", return_value=done),
        ):
            rows = workspace.sync(self.store, offline=True)
        self.assertTrue([r for r in rows if r["state"] == "note" and "own work" in r["detail"]])

    def test_broken_git_lost_deliveries_and_read_errors_are_problems(self):
        item = {"version": "unit.1", "drive_folder": "My Drive/MenuAR-AI/unit"}
        self.local.update(head=None, uncommitted=None)
        known = {"deliveries": {"unit.1": {}}}
        with (
            mock.patch.object(workspace.sync_data, "deliveries", lambda: [item]),
            mock.patch.object(workspace.sync_data, "read_registry", return_value=known),
            mock.patch.object(workspace.sync_data, "sync", side_effect=OSError("unreadable")),
        ):
            before = self.rows(workspace.status, offline=True)
            after = self.rows(workspace.sync, offline=True)
            online = self.rows(workspace.status)
        self.assertEqual(before["Code"]["state"], "problem")
        self.assertEqual(online["Code"]["state"], "problem")
        self.assertEqual(before["Delivery unit.1"]["state"], "problem")
        self.assertIn("unreadable", after["Delivery unit.1"]["detail"])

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

    def test_a_wrong_delivery_is_damage_and_a_partial_one_is_not(self):
        item = {"version": "unit.1", "drive_folder": "My Drive/MenuAR-AI/unit"}
        for files, state in (
            ({"a": "mismatch", "b": "ok"}, "problem"),
            ({"a": "mismatch", "b": "missing"}, "note"),
        ):
            result = {"ok": False, "error": "changed", "files": files}
            with (
                self.subTest(files),
                mock.patch.object(workspace.sync_data, "deliveries", lambda: [item]),
                mock.patch.object(workspace.sync_data, "sync", return_value=result),
            ):
                rows = self.rows(workspace.sync, offline=True)
                self.assertEqual(rows["Delivery unit.1"]["state"], state)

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
