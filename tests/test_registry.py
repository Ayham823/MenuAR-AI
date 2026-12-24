"""The joined registry: nothing renamed, nothing copied, and every old commit still reachable."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from backend import playground
from scripts import levels, registry


class RegistryTests(unittest.TestCase):
    def repository(self) -> Path:
        folder = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        root = Path(folder.name) / "repository"
        root.mkdir()
        self.git(root, "init", "-q", "-b", "main")
        self.save(root, "uv.lock", "lock", "first")
        self.git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        return root

    @staticmethod
    def git(root: Path, *args: str) -> str:
        identity = ("-c", "user.name=Unit", "-c", "user.email=unit@example.invalid")
        return subprocess.run(
            ["git", *identity, *args], cwd=root, check=True, capture_output=True, text=True
        ).stdout.strip()

    def save(self, root: Path, name: str, text: str, message: str) -> str:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
        self.git(root, "add", "-A")
        self.git(root, "commit", "-q", "-m", message)
        return self.git(root, "rev-parse", "HEAD")

    def test_branch_records_keep_full_distinct_ids_and_exact_commits(self):
        book = registry.branch_records()
        idents = [row["id"] for row in [*book["levels"], *book["reports"]]]
        self.assertEqual(len(idents), len(set(idents)))
        self.assertFalse(set(idents) & set(levels.load()), "a merged level is still listed here")
        # Two different levels share each of these numbers. Both stay, under their full IDs.
        known = [*idents, *levels.load()]
        for number in ("L15-", "L16-"):
            self.assertEqual(sum(ident.startswith(number) for ident in known), 2)
        for row in [*book["levels"], *book["reports"]]:
            self.assertRegex(row["recorded_at"], "^[0-9a-f]{40}$")

    def test_list_works_without_the_branch_commits(self):
        record = {"recorded_at": "0" * 40, "branch": "claude/unmerged"}
        book = {
            "levels": [{"id": "L98-unmerged", **record}],
            "reports": [{"id": "unmerged", "title": "Report", "path": "REPORT.md", **record}],
        }
        with (
            TemporaryDirectory() as folder,
            mock.patch.object(registry, "git", return_value=None),
            mock.patch.object(registry, "branch_records", return_value=book),
        ):
            rows = registry.collect(Path(folder))
        kinds = {row["kind"] for row in rows}
        self.assertEqual(
            kinds, {"level", "branch level", "report", "engine", "delivery", "data version"}
        )
        engines = {row["id"]: row["commit"] for row in rows if row["kind"] == "engine"}
        self.assertEqual(engines, playground.VERSIONS)
        self.assertTrue(
            all(row["outcome"] == "not fetched" for row in rows if row["kind"] == "branch level")
        )

    def test_trials_include_failures_and_unreadable_records(self):
        with TemporaryDirectory() as folder:
            root = Path(folder) / "playground"
            for name, text in {
                "good": json.dumps(
                    {
                        "id": "good",
                        "photos": [{"input_sha256": "a" * 64}],
                        "trials": {"engine": {"status": "failed", "commit": "c", "reason": "x"}},
                    }
                ),
                "torn": "{",
            }.items():
                (root / name).mkdir(parents=True)
                (root / name / "trial.json").write_text(text)
            rows = registry.trials(Path(folder))
        self.assertEqual([row["outcome"] for row in rows], ["failed", "unreadable"])
        self.assertEqual(rows[0]["id"], "trial-good-engine")

    def test_verify_reports_lost_commits_files_and_records(self):
        root = self.repository()
        main = self.git(root, "rev-parse", "HEAD")
        self.git(root, "checkout", "-q", "-b", "work")
        entry = dict(next(iter(levels.load().values())), id="L99-unit", commit=main, sources=[])
        side = self.save(root, "evaluation/levels.json", json.dumps({"levels": [entry]}), "level")
        self.git(root, "update-ref", "refs/remotes/origin/work", side)
        records = root / "records.json"

        def run(*entries, reports=()):
            records.write_text(
                json.dumps(
                    {
                        "format": "menuar.branch-records.v1",
                        "levels": list(entries),
                        "reports": list(reports),
                    }
                )
            )
            with (
                mock.patch.object(registry, "ROOT", root),
                mock.patch.object(registry.branch_records, "__defaults__", (records,)),
                mock.patch.object(registry.levels, "load", return_value={}),
                mock.patch.object(
                    registry, "engine_revisions", return_value={"e": (main, ["uv.lock"])}
                ),
            ):
                return {row["id"]: row for row in registry.verify()}

        good = run({"id": "L99-unit", "recorded_at": side, "branch": "work"})
        self.assertTrue(all(row["ok"] for row in good.values()), good)
        self.assertEqual(good["L99-unit"]["kept_by"], "branch only")
        self.assertEqual(good["L99-unit code"]["kept_by"], "main")

        bad = run(
            {"id": "L98-absent", "recorded_at": side, "branch": "work"},
            {"id": "L97-lost", "recorded_at": "0" * 40, "branch": "work"},
            reports=[{"id": "r", "recorded_at": main, "path": "gone.md"}],
        )
        self.assertIn("ledger entry", bad["L98-absent"]["problem"])
        self.assertIn("not available", bad["L97-lost"]["problem"])
        self.assertIn("gone.md", bad["r"]["problem"])

    def test_history_file_restores_an_unmerged_branch(self):
        root = self.repository()
        self.git(root, "checkout", "-q", "-b", "work")
        side = self.save(root, "note.txt", "only here", "side work")
        with self.assertRaisesRegex(ValueError, "never pushed"):
            registry.bundle(root.parent / "data", root)
        self.git(root, "checkout", "-q", "main")
        self.git(root, "tag", "kept", "work")
        self.git(root, "branch", "-q", "-D", "work")
        with self.assertRaisesRegex(ValueError, "never pushed"):
            registry.bundle(root.parent / "data", root)
        self.git(root, "branch", "-q", "work", "kept")
        self.git(root, "update-ref", "refs/remotes/origin/work", side)
        result = registry.bundle(root.parent / "data", root)
        self.assertGreaterEqual(result["refs"], 3)
        copy = root.parent / "copy"
        self.git(root.parent, "clone", "-q", "-b", "work", result["file"], str(copy))
        self.assertEqual(self.git(copy, "rev-parse", "HEAD"), side)
        self.assertEqual((copy / "note.txt").read_text("utf-8"), "only here")
        shallow = root.parent / "shallow"
        self.git(root.parent, "clone", "-q", "--depth", "1", root.as_uri(), str(shallow))
        with self.assertRaisesRegex(ValueError, "complete history"):
            registry.bundle(root.parent / "data", shallow)

    def test_only_full_commits_reach_git(self):
        with mock.patch.object(registry, "git") as git:
            for value in ("main:refs/heads/planted", "--upload-pack=x", "a" * 39, ""):
                self.assertFalse(registry.available(value, fetch=True))
            git.assert_not_called()


if __name__ == "__main__":
    unittest.main()
