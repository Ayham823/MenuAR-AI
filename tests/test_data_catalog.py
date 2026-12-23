import hashlib
import json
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
        self.assertEqual(self.query(first, "pragma user_version"), [(2,)])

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

    def test_review_separates_listings_from_files_and_keeps_named_members(self):
        h = catalog.digest(self.image)
        (self.payload / "report.json").write_text(
            json.dumps({"folder_listing_sha256": h, "sha256": {"a.png": h, "b.png": "0" * 64}})
        )
        self.pin()
        report = catalog.build(self.data)
        self.assertEqual(
            self.query(
                report,
                "select evidence from digest_review join assets using(data_id) where source='wsl-receipt' order by evidence",
            ),
            [("listing",), ("local-bytes",), ("not-in-index",)],
        )

    def test_declared_license_requires_matching_hash_without_conflict(self):
        h = catalog.digest(self.image)
        for name, terms, expected in [
            ("manifest.json", "A", "declared: A"),
            ("assigned.json", "B", "unknown"),
        ]:
            (self.payload / name).write_text(
                json.dumps({"records": [{"image_sha256": h, "license": terms}]})
            )
            self.pin()
            self.assertEqual(
                self.query(
                    catalog.build(self.data), "select license from assets where path='input.jpg'"
                ),
                [(expected,)],
            )

    def test_roles_never_grant_rights_and_duplicate_groups_are_stable(self):
        for name in ("preprocessed.png", "mask-review.jpg", "unknown.jpg"):
            (self.payload / name).write_bytes(b"test")
        self.pin()
        first = catalog.build(self.data)
        second = catalog.build(self.data)
        sql = "select data_id,representative_id from duplicate_members order by data_id"
        self.assertEqual(self.query(first, sql), self.query(second, sql))
        self.assertEqual(
            self.query(
                first,
                "select count(distinct representative_id) from duplicate_members where location='recovered/v1'",
            ),
            [(1,)],
        )
        self.assertEqual(
            self.query(
                first,
                "select category from assets where source='wsl-receipt' and license='unknown' order by category",
            ),
            [("image-unresolved",), ("mask-review",), ("original",), ("processed",)],
        )

    def test_derived_metadata_never_proves_input_custody(self):
        h = "e" * 64
        inputs = [{"name": "left.jpg", "sha256": h}]
        listing = hashlib.sha256(("left.jpg " + h).encode()).hexdigest()
        summary = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        (self.payload / "study.json").write_text(
            json.dumps(
                {
                    "capture": {"views": [{"view": "left.jpg", "sha256": h}]},
                    "package": {
                        "schema": "menuar.ar-model.v1",
                        "input": {"name": "summary.json", "sha256": summary},
                    },
                    "folder_listing_sha256": listing,
                    "inputs": inputs,
                }
            )
        )
        (self.payload / "model.json").write_text(
            json.dumps(
                {
                    "schema": "menuar.ar-model.v1",
                    "input": {"name": "summary.json", "sha256": summary},
                }
            )
        )
        self.pin()
        report = catalog.build(self.data)
        self.assertEqual(
            self.query(
                report,
                "select evidence from digest_review join assets using(data_id) where source='wsl-receipt' order by evidence",
            ),
            [
                ("not-in-index",),
                ("verified-metadata",),
                ("verified-metadata",),
                ("verified-metadata",),
            ],
        )
