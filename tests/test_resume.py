import json
import tarfile
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.backup import create_backup
from backend.database import migrate
from backend.settings import Settings
from backend.storage import ArtifactStore
from scripts.drive_handoff import CATALOG, _publish
from scripts.resume import (
    ROOT,
    available,
    blockers,
    claims,
    drive_state,
    failed,
    next_task,
    parse_queue,
)

QUEUE = """# Pending work

## Execution queue

| ID | Work | State | Depends on | Entry |
| --- | --- | --- | --- | --- |
| Q1 | Merge handoff | Done | — | merged |
| Q2 | Resume tooling | In progress | Q1 | branch |
| Q3 | Matching diagnosis | Ready | Q2 | photos |
| Q4 | Restore receipt | Ready | Q1 | second PC |
| Q5 | Experiment center | Ready | Q1 | registry |

## Later work

| Q9 | Not in the queue | Ready | — | ignored |
"""


class QueueTests(unittest.TestCase):
    def test_parse_only_the_execution_queue(self):
        rows = parse_queue(QUEUE)
        self.assertEqual([row["id"] for row in rows], ["Q1", "Q2", "Q3", "Q4", "Q5"])
        self.assertEqual(rows[2]["depends"], ["Q2"])
        self.assertEqual(rows[0]["depends"], [])

    def test_next_task_skips_unmet_dependencies_and_claims(self):
        rows = parse_queue(QUEUE)
        claimed = claims(
            [{"number": 7, "title": "[Q4] Restore on the second PC", "branch": "x/restore"}],
            ["origin/codex/q5-experiment-center", "origin/feat/q30-unrelated-name"],
        )
        self.assertEqual(claimed["Q4"], ["PR #7"])
        self.assertEqual(claimed["Q5"], ["branch origin/codex/q5-experiment-center"])
        claimed["Q2"] = ["PR #8"]
        self.assertIsNone(next_task(rows, claimed))

    def test_unclaimed_in_progress_work_is_resumable(self):
        rows = parse_queue(QUEUE)
        task = next_task(rows, {})
        self.assertEqual((task["id"], task["resume"]), ("Q2", True))
        self.assertEqual([row["id"] for row in available(rows, {})], ["Q2", "Q4", "Q5"])
        self.assertFalse(available(rows, {})[1]["resume"])

    def test_merged_branches_are_not_active_claims(self):
        branches = ["origin/claude/q2-resume", "origin/claude/q5-levels"]
        claimed = claims([], branches, merged=["origin/claude/q2-resume"])
        self.assertNotIn("Q2", claimed)
        self.assertEqual(claimed["Q5"], ["branch origin/claude/q5-levels"])
        self.assertEqual(next_task(parse_queue(QUEUE), claimed)["id"], "Q2")

    def test_repository_queue_is_parseable(self):
        rows = parse_queue((ROOT / "NEXT_WORK.md").read_text("utf-8"))
        ids = [row["id"] for row in rows]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("Q1", ids)
        for row in rows:
            self.assertTrue(set(row["depends"]) <= set(ids), row["id"])

    def test_committed_drive_pins_are_well_formed(self):
        pins = json.loads((ROOT / "configs" / "drive-deliveries.json").read_text("utf-8"))
        versions = [delivery["version"] for delivery in pins["deliveries"]]
        self.assertEqual(len(versions), len(set(versions)))
        for delivery in pins["deliveries"]:
            if delivery.get("kind") == "bundle":
                archive = delivery["archive"]
                self.assertTrue(set(archive["parts"]) <= set(delivery["files"]))
                self.assertRegex(archive["sha256"], r"^[0-9a-f]{64}$")
                self.assertEqual(
                    archive["bytes"], sum(delivery["files"][p]["bytes"] for p in archive["parts"])
                )
                self.assertGreater(archive["expected_members"], 0)
                continue
            self.assertIn(delivery["catalog"], delivery["files"])
            self.assertIn(delivery["archive"], delivery["files"])
            for pin in delivery["files"].values():
                self.assertRegex(pin["sha256"], r"^[0-9a-f]{64}$")
                self.assertGreater(pin["bytes"], 0)


CLEAN = {
    "fetched": True,
    "branch": "codex/q5-experiments",
    "head": "a" * 40,
    "origin_main": "b" * 40,
    "ahead_of_main": 1,
    "behind_main": 0,
    "uncommitted": [],
    "main_queue": QUEUE,
}
GITHUB = {"main_checks": "success (6)", "pulls": [], "project_home_updated": "2026-12-15"}


class FailClosedTests(unittest.TestCase):
    def test_clean_synchronized_checkout_has_no_blockers(self):
        self.assertEqual(blockers(CLEAN, GITHUB), [])

    def test_every_unknown_or_unsafe_state_blocks_task_selection(self):
        cases = {
            "not fetched": ({"fetched": False}, GITHUB),
            "offline": ({"fetched": None}, GITHUB),
            "status failed": ({"uncommitted": None}, GITHUB),
            "dirty": ({"uncommitted": [" M NEXT_WORK.md"]}, GITHUB),
            "stale": ({"behind_main": 3}, GITHUB),
            "main unknown": ({"origin_main": None, "behind_main": None}, GITHUB),
            "local main ahead": ({"branch": "main", "ahead_of_main": 2}, GITHUB),
            "queue unreadable": ({"main_queue": None}, GITHUB),
            "api down": ({}, None),
            "main CI pending": ({}, dict(GITHUB, main_checks="pending")),
            "main CI unknown": ({}, dict(GITHUB, main_checks="unknown")),
            "main CI failed": ({}, dict(GITHUB, main_checks="failure: smoke")),
            "authority unreadable": ({}, dict(GITHUB, project_home_updated=None)),
        }
        for name, (change, github) in cases.items():
            with self.subTest(name):
                self.assertTrue(blockers(dict(CLEAN, **change), github))

    def test_requested_drive_failures_exit_nonzero(self):
        self.assertFalse(failed({}))
        self.assertTrue(failed({"drive": []}))
        self.assertTrue(failed({"drive": [{"ok": True}, {"ok": False}]}))
        self.assertFalse(failed({"drive": [{"ok": True}]}))
        self.assertTrue(failed({"checks": [{"passed": False}]}))


class DriveStateTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        settings = Settings(self.root / "source")
        ArtifactStore(settings.root, settings.max_artifact_bytes).prepare()
        migrate(settings.database)
        manifest, digest = create_backup(settings, self.root / "snapshot")
        self.package = self.root / "delivery"
        receipt = _publish(
            self.root / "snapshot",
            {"manifest_sha256": digest, "code_revision": "a" * 40},
            self.package,
            "b" * 40,
        )
        files = {}
        for name in (CATALOG, receipt["archive"]):
            data = (self.package / name).read_bytes()
            files[name] = {"bytes": len(data), "sha256": sha256(data).hexdigest()}
        self.pins = self.root / "pins.json"
        self.pins.write_text(
            json.dumps(
                {
                    "deliveries": [
                        {
                            "version": "test",
                            "catalog": CATALOG,
                            "archive": receipt["archive"],
                            "expected_artifacts": len(manifest.blobs),
                            "expected_database_sha256": manifest.database.sha256,
                            "files": files,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        self.archive = receipt["archive"]

    def test_verify_and_restore_pinned_delivery_into_new_directory(self):
        (result,) = drive_state(self.package, None, self.pins)
        self.assertEqual(result["receipt"]["status"], "verified")
        self.assertTrue(result["receipt"]["matches_pins"])
        self.assertTrue(result["ok"])
        target = self.root / "restored"
        (result,) = drive_state(self.package, target, self.pins)
        self.assertEqual(result["receipt"]["status"], "restored")
        self.assertTrue((target / "menuar.sqlite3").is_file())
        (again,) = drive_state(self.package, target, self.pins)
        self.assertFalse(again["ok"])
        self.assertIn("error", again)

    def test_restore_requires_one_explicit_delivery(self):
        pins = json.loads(self.pins.read_text("utf-8"))
        pins["deliveries"].append(dict(pins["deliveries"][0], version="later"))
        self.pins.write_text(json.dumps(pins), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "one delivery"):
            drive_state(self.package, self.root / "new", self.pins)
        with self.assertRaisesRegex(ValueError, "unknown delivery"):
            drive_state(self.package, None, self.pins, "missing")
        (result,) = drive_state(self.package, self.root / "new", self.pins, "later")
        self.assertTrue(result["ok"])

    def test_wrong_expected_database_is_not_ok(self):
        pins = json.loads(self.pins.read_text("utf-8"))
        pins["deliveries"][0]["expected_database_sha256"] = "0" * 64
        self.pins.write_text(json.dumps(pins), encoding="utf-8")
        (result,) = drive_state(self.package, None, self.pins)
        self.assertFalse(result["receipt"]["matches_pins"])
        self.assertFalse(result["ok"])

    def test_mismatch_or_missing_file_skips_archive_verification(self):
        with (self.package / self.archive).open("ab") as file:
            file.write(b"x")
        (result,) = drive_state(self.package, None, self.pins)
        self.assertEqual(result["files"][self.archive], "mismatch")
        self.assertNotIn("receipt", result)
        self.assertFalse(result["ok"])
        (self.package / CATALOG).unlink()
        (result,) = drive_state(self.package, None, self.pins)
        self.assertEqual(result["files"][CATALOG], "missing")


class BundleStateTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        source = self.root / "source"
        (source / "notes").mkdir(parents=True)
        (source / "notes" / "a.txt").write_text("alpha", encoding="utf-8")
        (source / "b.bin").write_bytes(bytes(range(256)) * 40)
        archive = self.root / "evidence.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(source, arcname=".")
        data = archive.read_bytes()
        self.package = self.root / "delivery"
        self.package.mkdir()
        half = len(data) // 2
        parts = {"evidence.tar.gz.part00": data[:half], "evidence.tar.gz.part01": data[half:]}
        files = {}
        for name, chunk in {**parts, "README.md": b"bundle"}.items():
            (self.package / name).write_bytes(chunk)
            files[name] = {"bytes": len(chunk), "sha256": sha256(chunk).hexdigest()}
        with tarfile.open(archive) as tar:
            members = len(tar.getmembers())
        self.pins = self.root / "pins.json"
        self.pins.write_text(
            json.dumps(
                {
                    "deliveries": [
                        {
                            "version": "bundle",
                            "kind": "bundle",
                            "archive": {
                                "name": "evidence.tar.gz",
                                "parts": list(parts),
                                "bytes": len(data),
                                "sha256": sha256(data).hexdigest(),
                                "expected_members": members,
                            },
                            "files": files,
                        },
                        {
                            "version": "other",
                            "catalog": "C.json",
                            "archive": "x.zip",
                            "files": {"C.json": {"bytes": 1, "sha256": "0" * 64}},
                        },
                    ]
                }
            ),
            encoding="utf-8",
        )

    def test_verify_and_restore_split_bundle(self):
        (result,) = drive_state(self.package, None, self.pins)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["receipt"]["status"], "verified")
        target = self.root / "restored"
        (result,) = drive_state(self.package, target, self.pins, "bundle")
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["receipt"]["status"], "restored")
        self.assertEqual((target / "notes" / "a.txt").read_text("utf-8"), "alpha")
        (again,) = drive_state(self.package, target, self.pins, "bundle")
        self.assertFalse(again["ok"])
        self.assertIn("error", again)

    def test_folder_without_any_pinned_file_reports_every_delivery(self):
        results = drive_state(self.root / "source", None, self.pins)
        self.assertEqual([r["version"] for r in results], ["bundle", "other"])
        self.assertFalse(any(r["ok"] for r in results))

    def test_tampered_part_or_member_count_is_not_ok(self):
        pins = json.loads(self.pins.read_text("utf-8"))
        pins["deliveries"][0]["archive"]["expected_members"] += 1
        self.pins.write_text(json.dumps(pins), encoding="utf-8")
        (result,) = drive_state(self.package, None, self.pins)
        self.assertFalse(result["receipt"]["matches_pins"])
        self.assertFalse(result["ok"])
        with (self.package / "evidence.tar.gz.part01").open("ab") as file:
            file.write(b"x")
        (result,) = drive_state(self.package, None, self.pins)
        self.assertEqual(result["files"]["evidence.tar.gz.part01"], "mismatch")
        self.assertNotIn("receipt", result)


if __name__ == "__main__":
    unittest.main()
