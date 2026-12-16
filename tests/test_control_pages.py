"""Master Control Center sections read committed project files and show empty states otherwise."""

import tempfile
import unittest
from pathlib import Path

from frontend import control, queue
from frontend.catalog import CATALOG, Platform, pages
from frontend.views import render_page
from scripts.levels import load


class ControlPagesTest(unittest.TestCase):
    def render(self, slug):
        return render_page(Platform.CONTROL, pages(Platform.CONTROL)[slug], "/control", "c" * 32)

    def test_six_sections_keep_every_earlier_page(self):
        self.assertEqual(
            [label for label, _ in CATALOG[Platform.CONTROL]],
            ["Overview", "AI Engines", "Data Center", "Learning Center", "Experiments", "System"],
        )
        earlier = {
            "", "roadmap", "sessions", "models", "pipelines", "configurations", "capture-scale",
            "quality", "datasets", "rdls", "training", "experiments", "evolution", "compare",
            "assets", "infrastructure", "monitoring", "costs", "docs", "security", "backup",
        }  # fmt: skip
        self.assertTrue(earlier <= set(pages(Platform.CONTROL)))

    def test_queue_comes_from_next_work_and_missing_file_is_empty(self):
        rows = queue.load()
        self.assertEqual(rows[0]["id"], "Q1")
        self.assertTrue(all(row["id"].startswith("Q") for row in rows))
        self.assertEqual(queue.load(Path(tempfile.gettempdir()) / "missing-next-work.md"), [])

    def test_overview_tracks_35_stages_and_7_gates(self):
        page = self.render("").split('class="stage-track"', 1)[1].split("</ol>", 1)[0]
        self.assertEqual(page.count('class="track-cell track-cell--'), 35)
        self.assertEqual(page.count('class="track-gate track-gate--'), 7)

    def test_charts_only_draw_saved_ratio_metrics(self):
        page = self.render("experiments")
        expected = sum(
            1
            for level in load().values()
            for metric in level["metrics"].values()
            if control.RATIO.match((metric.get("unit") or "") + " ")
            and isinstance(metric["value"], (int, float))
            and not isinstance(metric["value"], bool)
        )
        self.assertEqual(page.count("<meter "), expected)

    def test_paused_research_stays_visible(self):
        for slug in ("rdls", "faar"):
            self.assertIn("Not in active development", self.render(slug))


if __name__ == "__main__":
    unittest.main()
