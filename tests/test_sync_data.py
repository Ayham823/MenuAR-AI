"""One-step Drive sync: find a manual download, verify every pin, restore once, feed the viewer."""

import argparse
import json
import tarfile
import unittest
import zipfile
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from scripts import launch_workspace, sync_data
from tests.test_models_viewer import make


class SyncDataTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        source = self.root / "source"
        models = source / "phone-ar" / "unit" / "models"
        models.mkdir(parents=True)
        make(models)
        (source / "notes.txt").write_text("authored note", encoding="utf-8")
        archive = self.root / "evidence.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(source, arcname=".")
        with tarfile.open(archive) as tar:
            members = len(tar.getmembers())
        data = archive.read_bytes()
        half = len(data) // 2
        self.parts = {"evidence.tar.gz.part00": data[:half], "evidence.tar.gz.part01": data[half:]}
        self.contents = {**self.parts, "README.md": b"bundle readme"}
        self.delivery = {
            "version": "2099-01-01.1",
            "kind": "bundle",
            "drive_folder": "My Drive/MenuAR-AI/sync-unit",
            "archive": {
                "name": "evidence.tar.gz",
                "parts": list(self.parts),
                "bytes": len(data),
                "sha256": sha256(data).hexdigest(),
                "expected_members": members,
            },
            "files": {
                name: {"bytes": len(body), "sha256": sha256(body).hexdigest()}
                for name, body in self.contents.items()
            },
        }
        self.pins = self.root / "pins.json"
        self.pins.write_text(json.dumps({"deliveries": [self.delivery]}), encoding="utf-8")
        self.downloads = self.root / "Downloads"
        self.downloads.mkdir()
        self.data = self.root / "data"

    def drive_zip(self, contents: dict[str, bytes]) -> Path:
        """A zip shaped like Drive's folder download (files under the folder name)."""
        path = self.downloads / "sync-unit-20990101T000000Z-001.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, body in contents.items():
                archive.writestr(f"sync-unit/{name}", body)
        return path

    def sync(self):
        return sync_data.sync(self.delivery, [self.downloads], self.data, self.pins)

    def test_drive_zip_is_verified_kept_restored_and_registered(self):
        self.drive_zip(self.contents)
        result = self.sync()
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["status"], "restored")
        self.assertEqual(result["models"], ["phone-ar/unit/models"])
        inbox = self.data / "inbox" / "2099-01-01.1"
        self.assertEqual((inbox / "README.md").read_bytes(), b"bundle readme")
        restored = self.data / "restored" / "2099-01-01.1"
        self.assertEqual((restored / "notes.txt").read_text("utf-8"), "authored note")
        (folder,) = sync_data.active_model_dirs(self.data)
        self.assertEqual(folder, restored / "phone-ar" / "unit" / "models")
        self.assertEqual([e.ident for e in launch_workspace.load_models([folder])], ["unit-points"])

        # Running again re-checks the kept copy and never rewrites the restore.
        (restored / "notes.txt").write_text("owner edit", encoding="utf-8")
        again = self.sync()
        self.assertFalse(again["ok"], again)
        self.assertEqual(again["readback"]["changed"], ["notes.txt"])
        self.assertEqual(again["status"], "already restored")
        self.assertEqual((restored / "notes.txt").read_text("utf-8"), "owner edit")

    def test_audit_is_read_only_and_reports_missing_and_extra(self):
        self.drive_zip(self.contents)
        first = self.sync()
        base = Path(first["restored"])
        registry = self.data / sync_data.REGISTRY
        before = registry.read_bytes()
        (base / "notes.txt").rename(base / "extra.txt")
        audit = sync_data.readback(self.delivery, self.data, self.pins)
        self.assertFalse(audit["ok"])
        self.assertEqual(audit["missing"], ["notes.txt"])
        self.assertEqual(audit["unexpected"], ["extra.txt"])
        self.assertFalse(self.sync()["ok"])
        self.assertEqual(registry.read_bytes(), before)

    def test_second_readback_matches_and_preserves_receipt(self):
        self.drive_zip(self.contents)
        first = self.sync()
        again = self.sync()
        self.assertEqual(first["readback"], again["readback"])
        self.assertTrue(again["check"]["ok"])
        self.assertEqual(again["status"], "already restored")

    def test_loose_files_in_a_downloaded_folder_work_too(self):
        folder = self.downloads / "sync-unit"
        folder.mkdir()
        for name, body in self.contents.items():
            (folder / name).write_bytes(body)
        self.assertTrue(self.sync()["ok"])

    def test_unrelated_file_with_a_pinned_name_does_not_block_the_right_one(self):
        (self.downloads / "README.md").write_bytes(b"another project")
        folder = self.root / "Drive" / "sync-unit"
        folder.mkdir(parents=True)
        for name, body in self.contents.items():
            (folder / name).write_bytes(body)
        result = sync_data.sync(self.delivery, [self.downloads, folder], self.data, self.pins)
        self.assertTrue(result["ok"], result)
        self.assertEqual((self.downloads / "README.md").read_bytes(), b"another project")

    def test_an_unfinished_zip_is_passed_over(self):
        path = self.drive_zip(self.contents)
        whole = path.read_bytes()
        cut = whole[:60] + bytes(40) + whole[100:]
        path.with_name("sync-unit-20990101T000000Z-002.zip").write_bytes(cut)
        self.assertTrue(self.sync()["ok"])

    def test_missing_part_fails_without_registering(self):
        self.drive_zip({k: v for k, v in self.contents.items() if not k.endswith("part01")})
        result = self.sync()
        self.assertFalse(result["ok"])
        self.assertEqual(result["files"]["evidence.tar.gz.part01"], "missing")
        self.assertFalse((self.data / "restored").exists())
        self.assertEqual(sync_data.active_model_dirs(self.data), [])

    def test_changed_file_of_the_same_size_is_rejected(self):
        body = bytearray(self.parts["evidence.tar.gz.part01"])
        body[-1] ^= 0xFF
        self.drive_zip({**self.contents, "evidence.tar.gz.part01": bytes(body)})
        result = self.sync()
        self.assertFalse(result["ok"])
        self.assertEqual(result["files"]["evidence.tar.gz.part01"], "mismatch")

    def test_launcher_uses_synced_models_only_without_flags(self):
        self.drive_zip(self.contents)
        self.assertTrue(self.sync()["ok"])
        args = argparse.Namespace(models=None, phone_ar_models=None, state=self.root / "state")
        with mock.patch.object(sync_data, "DATA", self.data):
            folders, origin = launch_workspace.model_folders(args)
            self.assertEqual(len(folders), 1)
            self.assertIn("scripts.sync_data", origin)
            args.models = self.root / "explicit"
            self.assertEqual(launch_workspace.model_folders(args)[0], [args.models])


if __name__ == "__main__":
    unittest.main()
