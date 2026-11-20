"""Exercise the documentation policy, including Git and command exit behavior."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts.check_code_docs import check_files, load_exemptions, main, repository_files


class DocumentationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, name, contents="pass\n"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")

    def test_requires_full_filename_companion(self):
        self.write("ai/model.py")
        self.write("ai/model.md", "Wrong filename")
        self.assertIn("missing ai/model.py.md", check_files(self.root, ["ai/model.py"], {})[0])

    def test_rejects_empty_documentation(self):
        self.write("a.py")
        self.write("a.py.md", " \n\t")
        self.assertIn("empty", check_files(self.root, ["a.py"], {})[0])

    def test_accepts_unicode_and_spaces(self):
        name = "ai/food sample.py"
        self.write(name)
        self.write(name + ".md", "شرح الغرض والمدخلات والقيود")
        self.assertEqual(check_files(self.root, [name], {}), [])

    def test_all_policy_extensions_are_checked(self):
        names = ["a" + ext for ext in (".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".sql", ".sh")]
        for name in names:
            self.write(name)
        self.assertEqual(len(check_files(self.root, names, {})), 8)

    def test_non_source_and_deleted_files_are_ignored(self):
        self.write("README.md", "Readme")
        self.assertEqual(check_files(self.root, ["README.md", "deleted.py"], {}), [])

    def test_exception_applies_to_exact_source_only(self):
        self.write("vendor/a.py")
        self.write("vendor/b.py")
        config = {"files": {"vendor/a.py": {"kind": "vendor", "reason": "Upstream library"}}}
        self.write(".code-docs-exemptions.json", json.dumps(config))
        errors = check_files(self.root, ["vendor/a.py", "vendor/b.py"], load_exemptions(self.root))
        self.assertEqual(len(errors), 1)
        self.assertIn("vendor/b.py", errors[0])

    def test_rejects_broad_or_unjustified_exceptions(self):
        cases = [("*.py", "vendor", "upstream"), ("../a.py", "vendor", "upstream"),
                 ("a.py", "manual", "convenience"), ("a.py", "generated", " ")]
        for name, kind, reason in cases:
            with self.subTest(name=name, kind=kind, reason=reason):
                self.write(".code-docs-exemptions.json", json.dumps(
                    {"files": {name: {"kind": kind, "reason": reason}}}))
                with self.assertRaises(ValueError):
                    load_exemptions(self.root)

    def test_invalid_utf8_is_reported(self):
        self.write("a.py")
        (self.root / "a.py.md").write_bytes(b"\xff")
        self.assertIn("unreadable", check_files(self.root, ["a.py"], {})[0])

    def test_documentation_symlink_does_not_satisfy_policy(self):
        self.write("a.py")
        self.write("other.md", "Shared explanation")
        try:
            (self.root / "a.py.md").symlink_to("other.md")
        except OSError:
            self.skipTest("Symlinks not available")
        self.assertIn("regular file", check_files(self.root, ["a.py"], {})[0])

    def test_git_lists_untracked_sources_but_ignores_environment(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write(".gitignore", ".venv/\n")
        self.write(".venv/third_party.py")
        self.write("new file.py")
        self.assertIn("new file.py", repository_files(self.root))
        self.assertNotIn(".venv/third_party.py", repository_files(self.root))

    def test_cli_fails_then_passes_when_companion_is_added(self):
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.write("new.py")
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["--root", str(self.root)]), 1)
            self.write("new.py.md", "Purpose, execution and limitations")
            self.assertEqual(main(["--root", str(self.root)]), 0)

    def test_cli_does_not_report_success_outside_repository(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--root", str(self.root)]), 2)


if __name__ == "__main__":
    unittest.main()
