"""The pages take every engine version from configs/engines and repeat none of it."""

import unittest
from dataclasses import replace
from html import escape
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import playground
from frontend import control, evolution, lab, library

ROOT = Path(__file__).resolve().parents[1]
LAB = SimpleNamespace(current=None, history=lambda: iter(()))


def pages():
    return {
        "playground": lab._setup(LAB),
        "evolution": evolution._versions([], None, LAB),
        "engines": control.engines(),
        "models": control.model_registry(),
        "pipelines": control.pipelines(),
    }


class EnginePageTests(unittest.TestCase):
    def test_every_registered_version_is_on_every_page(self):
        for name, page in pages().items():
            for version in playground.ENGINES.values():
                with self.subTest(page=name, version=version.id):
                    self.assertIn(escape(version.title), page)

    def test_a_new_registry_entry_reaches_the_pages_without_code(self):
        fresh = replace(
            playground.ENGINES["burger-profile-v1"],
            id="fresh-v1",
            title="Fresh <engine>",
            limits="Only a test.",
            steps=(),
        )
        added = {**playground.ENGINES, fresh.id: fresh}
        with patch.object(playground, "ENGINES", added):
            for name, page in pages().items():
                with self.subTest(name):
                    self.assertIn("Fresh &lt;engine&gt;", page)
                    self.assertNotIn("Fresh <engine>", page)
            self.assertIn("No steps are recorded", control.pipelines())
            self.assertEqual(lab._reason("fresh-v1", {"model": "x"}), "Only a test.")
            manifest = {"level": "fresh-v1", "mesh": {"triangles": 1}}
            with patch.object(library, "kind", return_value="surface"):
                self.assertIn("no camera poses", library.geometry(manifest)[1])

    def test_versions_are_ticked_as_the_registry_says(self):
        page = lab._setup(LAB)
        for version in playground.ENGINES.values():
            before = page.split(f'value="{version.id}"')[0].rsplit("<input", 1)[1]
            with self.subTest(version.id):
                self.assertEqual("checked" in before, version.selected)

    def test_page_code_repeats_no_version_text(self):
        # demo.py is the authored test workspace, not a page.
        code = {
            path.name: path.read_text("utf-8")
            for path in (ROOT / "frontend").glob("*.py")
            if path.name != "demo.py"
        }
        for version in playground.ENGINES.values():
            details = [detail for _, detail in version.steps]
            for text in (version.title, version.summary, version.limits, version.commit, *details):
                for name, source in code.items():
                    with self.subTest(version=version.id, file=name):
                        self.assertNotIn(text, source)


if __name__ == "__main__":
    unittest.main()
