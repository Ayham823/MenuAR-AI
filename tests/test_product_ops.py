"""Backup, restore and the storage report of the product."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path

from backend import product_store
from scripts import product_backup, product_check

MODEL, SESSION = "a" * 32, "b" * 32


class ProductDataTests(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root, self.backups = base / "product", base / "backups"
        (self.root / "assets").mkdir(parents=True)
        (self.root / "runs").mkdir()
        self.database = self.root / "product.sqlite"
        product_store.create(self.database)
        for ext in ("glb", "usdz"):
            (self.root / "assets" / f"{MODEL}.{ext}").write_bytes(ext.encode())
        model = dict(id=MODEL, glbSha256=sha256(b"glb").hexdigest())
        state = dict(models=[model], jobs=[], sessions=[dict(id=SESSION)])
        with closing(sqlite3.connect(self.database)) as db, db:
            row = ("a@example.test", b"s", b"s", json.dumps(state), "a")
            db.execute("INSERT INTO owners VALUES(?,?,?,?,?)", row)
            db.execute("INSERT INTO assets VALUES(?,?)", (MODEL, "a@example.test"))
            db.execute("INSERT INTO sessions VALUES('token','a@example.test',9e9)")
            frame = (SESSION, 0, sha256(b"jpeg").hexdigest(), b"jpeg")
            db.execute("INSERT INTO product_frames VALUES(?,?,?,?)", frame)

    def test_backup_while_the_database_is_open_and_restore_elsewhere(self):
        real_size = self.root / "assets" / f"{MODEL}-m.glb"
        real_size.write_bytes(b"metric")
        with closing(sqlite3.connect(self.database)) as live:
            live.execute("SELECT * FROM owners").fetchone()
            folder, manifest = product_backup.create(self.root, self.backups)
        self.assertEqual(manifest["missing"], [])
        product_backup.verify(folder)
        target = self.backups.parent / "again"
        product_backup.restore(folder, target)
        self.assertEqual((target / "assets" / real_size.name).read_bytes(), b"metric")
        facts, issues = product_check.storage(target)
        self.assertEqual((issues, facts["restaurants"], facts["models"]), ([], 1, 1))
        with closing(sqlite3.connect(target / "product.sqlite")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0], 0)
        with self.assertRaises(ValueError):
            product_backup.restore(folder, target)

    def test_changed_added_or_missing_backup_files_are_refused(self):
        folder, _ = product_backup.create(self.root, self.backups)
        file = folder / "assets" / f"{MODEL}.glb"
        for change in (
            lambda: file.write_bytes(b"other"),
            lambda: (folder / "extra").write_bytes(b"x"),
            file.unlink,
        ):
            change()
            with self.assertRaises(ValueError):
                product_backup.verify(folder)
            (folder / "extra").unlink(missing_ok=True)
            file.write_bytes(b"glb")
        product_backup.verify(folder)

    def test_storage_report_finds_damage_and_repairs_nothing(self):
        self.assertEqual(product_check.storage(self.root)[1], [])
        (self.root / "assets" / f"{MODEL}.glb").write_bytes(b"changed")
        (self.root / "assets" / f"{MODEL}.usdz").unlink()
        (self.root / "assets" / "stray.glb").write_bytes(b"x")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE product_frames SET jpeg=?", (b"other",))
        facts, issues = product_check.storage(self.root)
        self.assertEqual(len(issues), 3, issues)
        self.assertEqual(facts["filesWithoutRecord"], ["stray.glb"])
        self.assertTrue((self.root / "assets" / "stray.glb").exists())


if __name__ == "__main__":
    unittest.main()
