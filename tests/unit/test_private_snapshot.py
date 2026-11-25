"""Exercise the private store and model snapshot on an isolated POSIX filesystem."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import patch

from scripts import private_snapshot as snapshot


@unittest.skipUnless(os.name == "posix", "Private snapshots require POSIX permissions.")
class PrivateSnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = self.root / "store"
        self.store.mkdir()
        self.archive = self.root / "archive"
        self.out = self.root / "restored"
        self.weights = self.root / "weights"
        self.weights.mkdir()
        (self.weights / "model.ckpt").write_bytes(b"baseline parameters")
        (self.store / "run").mkdir()
        (self.store / "run" / "model.glb").write_bytes(b"artifact")
        (self.store / "empty").mkdir()
        self.db = sqlite3.connect(self.store / snapshot.DATABASE)
        self.addCleanup(self.db.close)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE jobs(id TEXT PRIMARY KEY, status TEXT)")
        self.db.executemany("INSERT INTO jobs VALUES (?,?)", [("run", "succeeded"), ("old", "failed")])
        self.db.commit()

    def save(self):
        return snapshot.backup(self.store, self.archive, [("baseline", self.weights)])

    def test_restore_private_checkpoint_files_wal_rows_and_empty_directories(self):
        self.assertEqual(self.save(), 2)
        self.assertEqual(snapshot.restore(self.archive, self.out), 2)
        with closing(snapshot.open_db(self.out / "store")) as recovered:
            self.assertEqual(recovered.execute("SELECT * FROM jobs ORDER BY id").fetchall(),
                             [("old", "failed"), ("run", "succeeded")])
        self.assertEqual((self.out / "resources/baseline/model.ckpt").read_bytes(), b"baseline parameters")
        self.assertEqual((self.out / "store/run/model.glb").read_bytes(), b"artifact")
        self.assertTrue((self.out / "store/empty").is_dir())
        self.assertFalse((self.out / "store/jobs.sqlite3-wal").exists())
        for root in (self.archive, self.out):
            for path in [root, *root.rglob("*")]:
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)

    def test_refuse_tampered_artifact_and_manifest_path(self):
        self.save()
        artifact = self.archive / "payload/store/run/model.glb"
        artifact.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "verification failed"):
            snapshot.restore(self.archive, self.out)
        self.assertFalse(self.out.exists())
        artifact.write_bytes(b"artifact")
        manifest = self.archive / "manifest.json"
        metadata = json.loads(manifest.read_text())
        metadata["entries"]["../../escape"] = None
        manifest.write_text(json.dumps(metadata))
        with self.assertRaisesRegex(ValueError, "verification failed"):
            snapshot.restore(self.archive, self.out)
        self.assertFalse(self.out.exists())

    def test_refuse_busy_or_changing_source(self):
        self.db.execute("UPDATE jobs SET status='running' WHERE id='run'")
        self.db.commit()
        with self.assertRaisesRegex(ValueError, "Wait for queued"):
            self.save()
        self.db.execute("UPDATE jobs SET status='succeeded' WHERE id='run'")
        self.db.commit()
        inventory = snapshot.inventory

        def change_after_copy(root, **options):
            entries = inventory(root, **options)
            if root == self.store and options.get("target"):
                self.db.execute("INSERT INTO jobs VALUES ('new','failed')")
                self.db.commit()
            return entries

        with patch.object(snapshot, "inventory", side_effect=change_after_copy):
            with self.assertRaisesRegex(ValueError, "changed"):
                self.save()
        self.assertFalse(self.archive.exists())
        self.assertEqual(list(self.root.glob(".menuar-stage-*")), [])

    def test_refuse_links_overlap_and_existing_destination(self):
        link = self.weights / "linked.ckpt"
        link.symlink_to(self.weights / "model.ckpt")
        with self.assertRaisesRegex(ValueError, "regular files"):
            self.save()
        link.unlink()
        with self.assertRaisesRegex(ValueError, "outside"):
            snapshot.backup(self.store, self.store / "nested")
        self.save()
        self.out.mkdir()
        with self.assertRaisesRegex(ValueError, "must be new"):
            snapshot.restore(self.archive, self.out)
        self.assertEqual(list(self.out.iterdir()), [])
