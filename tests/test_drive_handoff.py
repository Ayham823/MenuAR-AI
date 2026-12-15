import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from backend.backup import BackupError, create_backup
from backend.database import migrate
from backend.settings import Settings
from backend.storage import ArtifactStore
from scripts.drive_handoff import CATALOG, _publish, verify


class DriveHandoffTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        settings = Settings(self.root / "source")
        ArtifactStore(settings.root, settings.max_artifact_bytes).prepare()
        migrate(settings.database)
        self.backup = self.root / "snapshot"
        manifest, digest = create_backup(settings, self.backup)
        self.database_digest = manifest.database.sha256
        self.package = self.root / "out"
        self.receipt = _publish(
            self.backup,
            {"manifest_sha256": digest, "code_revision": "a" * 40},
            self.package,
            "b" * 40,
        )
        self.catalog = self.package / CATALOG
        self.archive = self.package / self.receipt["archive"]
        self.expected = self.receipt["catalog_sha256"]

    def test_reopen_verified_snapshot_and_refuse_existing_store(self):
        target = self.root / "second-device"
        receipt = verify(self.catalog, self.archive, self.expected, target)
        self.assertEqual(receipt["status"], "restored")
        database = target / "menuar.sqlite3"
        self.assertEqual(sha256(database.read_bytes()).hexdigest(), self.database_digest)
        with self.assertRaisesRegex(BackupError, "backup_destination_exists"):
            verify(self.catalog, self.archive, self.expected, target)
        self.assertEqual(sha256(database.read_bytes()).hexdigest(), self.database_digest)

    def test_expected_digest_is_required_and_checks_both_layers(self):
        target = self.root / "destination"
        with self.assertRaisesRegex(BackupError, "drive_catalog_digest_mismatch"):
            verify(self.catalog, self.archive, "c" * 64, target)
        with self.archive.open("r+b") as archive:
            archive.seek(5)
            archive.write(b"\x07")
        with self.assertRaisesRegex(BackupError, "drive_archive_digest_mismatch"):
            verify(self.catalog, self.archive, self.expected, target)
        self.assertFalse(target.exists())

    def test_unknown_or_escaping_members_are_rejected_before_restore(self):
        changed = self.root / "rewritten.zip"
        with ZipFile(changed, "x") as bundle:
            bundle.write(self.backup / "manifest.json", "manifest.json")
            bundle.writestr("../escaped", "must not be written")
        archive_digest = sha256(changed.read_bytes()).hexdigest()
        pinned = self.root / f"menuar-authored-{archive_digest}.zip"
        changed.rename(pinned)
        catalog = json.loads(self.catalog.read_bytes())
        catalog.update(
            archive=pinned.name, archive_sha256=archive_digest, archive_bytes=pinned.stat().st_size
        )
        raw = json.dumps(catalog, separators=(",", ":")).encode("utf-8") + b"\n"
        self.catalog.write_bytes(raw)
        with self.assertRaisesRegex(BackupError, "drive_archive_inventory_mismatch"):
            verify(self.catalog, pinned, sha256(raw).hexdigest(), self.root / "destination")
        self.assertFalse((self.root / "escaped").exists())
        self.assertFalse((self.root / "destination").exists())

    def test_interrupted_check_leaves_no_catalog_and_safe_retry_preserves_partial_evidence(self):
        receipt = {
            "manifest_sha256": self.receipt["snapshot_manifest_sha256"],
            "code_revision": "a" * 40,
        }
        interrupted = self.root / "interrupted"
        with patch(
            "scripts.drive_handoff.verify", side_effect=BackupError("simulated_interruption")
        ):
            with self.assertRaisesRegex(BackupError, "simulated_interruption"):
                _publish(self.backup, receipt, interrupted, "b" * 40)
        before = list(interrupted.iterdir())
        self.assertEqual(len(before), 1)
        digest = sha256(before[0].read_bytes()).hexdigest()
        with self.assertRaises(FileExistsError):
            _publish(self.backup, receipt, interrupted, "b" * 40)
        self.assertEqual(sha256(before[0].read_bytes()).hexdigest(), digest)
        retry = _publish(self.backup, receipt, self.root / "retry", "b" * 40)
        self.assertEqual(retry["status"], "verified")
