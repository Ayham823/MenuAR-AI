"""Safe record saving, catalog API, busy database and artifact checks inside one transaction."""

import json
import os
import sqlite3
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest.mock import patch

from fastapi.testclient import TestClient

from ai.contracts.core import ArtifactRef
from backend import repository
from backend.app import create_app
from backend.atomic import read_json, write_json
from backend.errors import Fault
from backend.settings import Settings
from scripts import levels, registry


class AtomicRecordTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(TemporaryDirectory())) / "trial.json"

    def test_saving_survives_constant_readers(self):
        write_json(self.path, {"step": 0})
        stop, seen = Event(), []

        def reader():
            while not stop.is_set():
                seen.append(read_json(self.path)["step"])

        threads = [Thread(target=reader) for _ in range(2)]
        for thread in threads:
            thread.start()
        try:
            for step in range(1, 41):
                write_json(self.path, {"step": step})
        finally:
            stop.set()
            for thread in threads:
                thread.join()
        self.assertEqual(read_json(self.path), {"step": 40})
        self.assertTrue(set(seen) <= set(range(41)))

    def test_failed_save_keeps_the_earlier_record(self):
        write_json(self.path, {"step": 1})
        with self.assertRaises(ValueError):
            write_json(self.path, {"step": float("nan")})
        with patch.object(os, "replace", side_effect=PermissionError) as replace:
            with self.assertRaises(PermissionError):
                write_json(self.path, {"step": 2}, patience=0.05)
        self.assertGreater(replace.call_count, 1)
        self.assertEqual(read_json(self.path), {"step": 1})


class CatalogApiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.app = create_app(Settings(self.root))
        self.client = self.enterContext(TestClient(self.app, raise_server_exceptions=False))

    def get(self, path, status=200):
        response = self.client.get(f"/api/v1/catalog{path}")
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def test_engines(self):
        rows = self.get("/engines")
        self.assertEqual(rows["total"], len(rows["items"]))
        self.assertEqual(self.get("/engines/colmap-sparse-v1"), rows["items"][0])
        self.assertEqual(self.get("/engines/missing", 404)["error"]["code"], "not_found")

    def test_pages_return_every_level_once(self):
        found, after = [], ""
        while after is not None:
            page = self.get(f"/levels?limit=5{'&after=' + after if after else ''}")
            found += [row["id"] for row in page["items"]]
            after = page["next"]
        self.assertEqual(found, list(levels.load()))
        self.assertEqual(self.get(f"/levels/{found[0]}"), levels.load()[found[0]])
        self.get("/levels/missing", 404)

    def test_filters_and_invalid_queries(self):
        rows = self.get("/levels?stage=S14&engine=E02&outcome=negative")["items"]
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual((row["stage"], row["outcome"]), ("S14", "negative"))
            self.assertIn("E02", row["engines"])
        for query in ("stage=S99", "engine=E09", "outcome=good", "limit=0", "after=missing"):
            with self.subTest(query):
                self.assertEqual(
                    self.get(f"/levels?{query}", 422)["error"]["code"], "invalid_request"
                )

    def test_busy_database_is_a_temporary_error(self):
        def fail(code):
            error = sqlite3.OperationalError("authored")
            error.sqlite_errorcode = code
            return patch.object(self.app.state.service, "require_ready", side_effect=error)

        for code, status, name in (
            (sqlite3.SQLITE_BUSY, 503, "database_busy"),
            (sqlite3.SQLITE_BUSY_SNAPSHOT, 503, "database_busy"),
            (sqlite3.SQLITE_ERROR, 500, "internal_error"),
        ):
            with self.subTest(code), fail(code):
                response = self.client.get("/health/ready")
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], name)


class ReferenceTests(unittest.TestCase):
    def test_a_file_is_read_once_per_transaction_and_failures_are_not_kept(self):
        reference = ArtifactRef("a" * 32, "b" * 64)
        row = {"sha256": "b" * 64, "size_bytes": 1}

        class Store:
            reads, broken = 0, True

            def read(self, *_):
                self.reads += 1
                if self.broken:
                    raise Fault(409, "artifact_unavailable")

        store, verified = Store(), set()
        with patch.object(repository, "find", return_value=row):
            for _ in range(2):
                with self.assertRaises(Fault):
                    repository.verify_refs(None, "", reference, store, verified)
            store.broken = False
            for _ in range(3):
                repository.verify_refs(None, "", reference, store, verified)
            self.assertEqual(store.reads, 3)
            repository.verify_refs(None, "", reference, store)
            self.assertEqual(store.reads, 4)


class LevelFileTests(unittest.TestCase):
    def setUp(self):
        self.repository = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.repository / "evaluation"
        self.root.mkdir()
        self.ledger = self.root / "levels.json"
        self.ledger.write_bytes(levels.LEDGER.read_bytes())
        self.record = {
            "id": "1" * 32,
            "photos": [{"name": "00.jpg", "sha256": "a" * 64, "input_sha256": "b" * 64}],
            "environment": {"numpy": "2.5.5"},
            "trials": {
                "colmap-sparse-v1": {
                    "commit": levels._git("rev-parse", "HEAD").strip(),
                    "status": "failed",
                    "reason": "no_registered_model",
                    "seconds": 3.5,
                    "sources": {"scripts/engines.py": "c" * 64},
                    "options": {"threads": 2, "recipe": "C:\\Users\\someone\\recipe.json"},
                }
            },
        }

    def draft(self, ident="L97-authored", **changes):
        described = {
            "title": "Authored",
            "stage": "S14",
            "classification": "authored",
            "outcome": "negative",
            "limitations": "Authored record.",
            "sources": [],
            "compared_with": ["L14-public-real-food-n5k-colmap-sparse"],
        }
        return levels.from_trial(self.record, "colmap-sparse-v1", ident, **described | changes)

    def test_failed_trial_becomes_a_level_file_without_local_folders(self):
        entry = self.draft()
        self.assertEqual(entry["metrics"]["reason"]["value"], "no_registered_model")
        self.assertEqual(entry["experiment"]["options"], {"threads": 2})
        self.assertEqual(entry["engines"], ["E02", "E03"])
        before = self.ledger.read_bytes()
        earlier = list(levels.load(self.ledger))
        levels.register(entry, self.ledger)
        self.assertEqual(self.ledger.read_bytes(), before)
        saved = json.loads((self.root / "levels" / "L97.json").read_text("utf-8"))
        self.assertEqual(saved, entry)
        self.assertEqual(list(levels.load(self.ledger)), [*earlier, "L97-authored"])
        with self.assertRaisesRegex(ValueError, "positive"):
            self.draft(outcome="positive")

    def test_number_on_this_or_another_branch_is_refused(self):
        levels.register(self.draft("L98-first"), self.ledger)
        with self.assertRaisesRegex(ValueError, "L98-first"):
            levels.register(self.draft("L98-second"), self.ledger)
        with self.assertRaisesRegex(ValueError, "L99-elsewhere"):
            levels.register(self.draft("L99-here"), self.ledger, used={99: {"L99-elsewhere"}})
        with self.assertRaisesRegex(ValueError, "L20-short-name"):
            levels.register(self.draft("unnumbered"), self.ledger)

    def test_two_branches_with_the_same_number_cannot_merge(self):
        def git(*args, check=True):
            identity = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")
            return subprocess.run(
                ["git", *identity, *args], cwd=self.repository, check=check, capture_output=True
            )

        git("init", "-q", "-b", "main")
        git("add", ".")
        git("commit", "-q", "-m", "ledger")
        for branch, ident in (("one", "L98-first"), ("two", "L98-second"), ("three", "L99-free")):
            git("checkout", "-q", "-b", branch, "main")
            levels.register(self.draft(ident), self.ledger)
            git("add", ".")
            git("commit", "-q", "-m", ident)
        git("checkout", "-q", "main")
        git("merge", "-q", "--no-edit", "one")
        self.assertNotEqual(git("merge", "--no-edit", "two", check=False).returncode, 0)
        git("merge", "--abort")
        git("merge", "-q", "--no-edit", "three")
        self.assertEqual(list(levels.load(self.ledger))[-2:], ["L98-first", "L99-free"])
        self.assertEqual(levels.load_at("HEAD", self.repository), levels.load(self.ledger))
        commit = git("rev-parse", "HEAD").stdout.decode().strip()
        with patch.object(registry, "ROOT", self.repository):
            level = registry.branch_level({"id": "L99-free", "recorded_at": commit})
            self.assertIsNone(registry.branch_level({"id": "L99-free", "recorded_at": "0" * 40}))
        self.assertEqual(level, self.draft("L99-free"))

    def test_only_the_two_historical_pairs_share_a_number(self):
        recorded = [row["id"] for row in registry.branch_records()["levels"]]
        saved = [*levels.load(), *recorded]
        self.assertEqual(levels.clashes(saved), {})
        for value, pair in levels.SHARED.items():
            self.assertEqual({ident for ident in saved if levels.number(ident) == value}, pair)
        self.assertEqual(
            levels.clashes([*saved, "L15-third", "L17-other"]),
            {
                15: sorted([*levels.SHARED[15], "L15-third"]),
                17: ["L17-adaptive-capture-replay-nutrition5k", "L17-other"],
            },
        )

    def test_recorded_branch_numbers_stay_reserved_without_the_branches(self):
        with patch.object(levels, "_git", return_value=""):
            used = levels.used_numbers()
        self.assertEqual({15, 16, 17} - set(used), set())

    def test_experiment_record_is_checked(self):
        for change in ({"artifacts": {"glb": "short"}}, {"inputs": [{"name": "x"}]}, {"other": 1}):
            entry = self.draft()
            entry["experiment"] |= change
            with self.subTest(change), self.assertRaises(ValueError):
                levels.register(entry, self.ledger)
        entry = self.draft(compared_with=["L00-missing"])
        with self.assertRaisesRegex(ValueError, "L00-missing"):
            levels.register(entry, self.ledger)

    def test_edited_or_renamed_files_are_noticed(self):
        levels.register(self.draft(), self.ledger)
        levels.load(self.ledger)
        path = self.root / "levels" / "L97.json"
        entry = json.loads(path.read_text("utf-8")) | {"title": "A longer changed title"}
        path.write_text(json.dumps(entry), "utf-8")
        self.assertEqual(levels.load(self.ledger)["L97-authored"]["title"], entry["title"])
        path.rename(path.with_name("L96.json"))
        with self.assertRaisesRegex(ValueError, "file name"):
            levels.load(self.ledger)

    def test_levels_of_a_commit(self):
        self.assertEqual(len(levels.load_at("HEAD")), len(levels.load()))
        with self.assertRaises(ValueError):
            levels.load_at("--output=x")


if __name__ == "__main__":
    unittest.main()
