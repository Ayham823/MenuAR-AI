import hashlib
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from scripts import data_catalog as catalog
from scripts import levels


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.base = self.data / "recovered/v1"
        self.payload = self.base / "payload"
        self.payload.mkdir(parents=True)
        self.image = self.payload / "input.jpg"
        self.image.write_bytes(b"test")
        self.pin()

    def pin(self):
        rows = ["name,hash,size,status"]
        sums = []
        for p in self.payload.rglob("*"):
            if p.is_file():
                name = p.relative_to(self.payload).as_posix()
                h = catalog.digest(p)
                rows.append(f"{name},{h},{p.stat().st_size},verified copy")
                sums.append(f"{h}  payload/{name}")
        (self.base / "wsl-recovery-receipt.csv").write_text("\n".join(rows))
        (self.base / "SHA256SUMS.txt").write_text("\n".join(sums))

    def query(self, report, sql):
        with closing(sqlite3.connect(report["catalog"])) as db:
            return db.execute(sql).fetchall()

    def test_rebuild_keeps_prior_catalog_and_logical_identity(self):
        first = catalog.build(self.data)
        h = catalog.digest(Path(first["catalog"]))
        self.image.write_bytes(b"edit")
        second = catalog.build(self.data)
        sql = "SELECT data_id FROM assets WHERE source='wsl-receipt'"
        self.assertEqual(self.query(first, sql), self.query(second, sql))
        self.assertEqual(self.query(second, "SELECT availability FROM gaps"), [("changed",)])
        self.assertEqual(h, catalog.digest(Path(first["catalog"])))
        self.assertEqual(first["levels"], len(levels.load()))
        self.assertEqual(self.query(first, "pragma user_version"), [(1,)])

    def test_missing_and_unexpected(self):
        self.image.rename(self.payload / "other.jpg")
        r = catalog.build(self.data)
        self.assertEqual(r["blocked"], 2)
        self.assertEqual(self.image.exists(), False)

    def test_jobs_are_scoped_and_duplicates_preserved(self):
        snapshot = self.payload / "jobs.sqlite3"
        with closing(sqlite3.connect(snapshot)) as db, db:
            db.execute("create table jobs(id text)")
            db.execute("insert into jobs values ('abc')")
        job = self.payload / "abc"
        job.mkdir()
        (job / "mesh.glb").write_bytes(b"test")
        (job / "result.json").write_text(
            '{"input_sha256":"' + hashlib.sha256(b"test").hexdigest() + '","run_id":"x"}'
        )
        self.pin()
        report = catalog.build(self.data)
        self.assertEqual(self.query(report, "select integrity from databases"), [("ok",)])
        self.assertEqual(
            self.query(report, "select count(*) from relationships where kind='job'"), [(2,)]
        )
        self.assertEqual(
            self.query(
                report,
                "select copies from duplicates where sha256='" + catalog.digest(self.image) + "'",
            ),
            [(2,)],
        )
        self.assertEqual(
            self.query(report, "select experiment_id from assets where path='abc/result.json'"),
            [("x",)],
        )

    def test_invalid_snapshot_never_repaired(self):
        p = self.payload / "jobs.sqlite3"
        p.write_bytes(b"broken")
        self.pin()
        r = catalog.build(self.data)
        self.assertEqual(self.query(r, "select integrity from databases"), [("invalid-snapshot",)])
        self.assertEqual(p.read_bytes(), b"broken")

    def test_unreviewed_database_skipped(self):
        p = self.data / "restored/v1"
        p.mkdir(parents=True)
        (p / "test.db").write_bytes(b"opaque")
        r = catalog.build(self.data)
        self.assertEqual(
            self.query(r, "select sha256 from assets where availability='live-excluded'"), [(None,)]
        )

    def test_manifest_disagreement_blocks_publication(self):
        (self.base / "SHA256SUMS.txt").write_text("wrong")
        with self.assertRaises(ValueError):
            catalog.build(self.data)
        self.assertFalse(list((self.data / "catalog").glob("*.sqlite3")))

    def test_recursive_output_refused(self):
        with self.assertRaises(ValueError):
            catalog.build(self.data, output=self.payload / "index")

    def test_legacy_frame_report_and_unknown_links(self):
        p = self.payload / "decode.json"
        p.write_text('4.12.0 141 frames\n[{"sha256":"' + "a" * 64 + '"}]')
        self.pin()
        r = catalog.build(self.data)
        self.assertEqual(r["blocked"], 0)
        self.assertIn(("a" * 64,), self.query(r, "select target from unresolved"))

    def test_redirect_refused(self):
        try:
            (self.payload / "linked").symlink_to(self.image)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            catalog.build(self.data)
