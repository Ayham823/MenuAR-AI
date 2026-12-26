"""Master Control Center sections read committed project files and show empty states otherwise."""

import tempfile
import unittest
from html import escape
from pathlib import Path

from frontend import control, queue
from frontend.catalog import (
    CATALOG,
    CONTROL_ALIASES,
    CONTROL_MOVED,
    NAVIGATION,
    Platform,
    pages,
)
from frontend.views import render_page
from scripts.levels import load
from scripts.resume import parse_queue


class ControlPagesTest(unittest.TestCase):
    def render(self, slug):
        return render_page(Platform.CONTROL, pages(Platform.CONTROL)[slug], "/control", "c" * 32)

    def test_navigation_has_four_groups_and_eleven_sections(self):
        self.assertEqual(
            [(group, [section.title for section in found]) for group, found in NAVIGATION],
            [
                ("General", ["Overview"]),
                ("AI Workspace", ["AI Studio", "AI Playground", "3D & AR"]),
                ("Research", ["AI Evolution", "Experiments", "Data Center", "Research"]),
                ("Engineering", ["AI Engines", "Project Management", "Project Control"]),
            ],
        )

    def test_sections_keep_every_earlier_page(self):
        self.assertEqual(
            [label for label, _ in CATALOG[Platform.CONTROL]],
            [
                "3D & AR",
                "Experiments",
                "Data Center",
                "Research",
                "AI Engines",
                "Project Management",
                "Project Control",
            ],
        )
        earlier = {
            "", "roadmap", "sessions", "models", "pipelines", "configurations", "capture-scale",
            "quality", "datasets", "rdls", "training", "experiments", "evolution", "compare",
            "assets", "infrastructure", "monitoring", "costs", "docs", "security", "backup",
        }  # fmt: skip
        current = set(pages(Platform.CONTROL))
        self.assertEqual(earlier - current, {"evolution", "compare"})
        self.assertFalse(current & (set(CONTROL_MOVED) | set(CONTROL_ALIASES)))
        self.assertTrue(set(CONTROL_ALIASES.values()) <= current)
        for old in earlier - current:
            self.assertIn(CONTROL_MOVED[old].removeprefix("/ai/"), pages(Platform.RESEARCH))

    def test_queue_comes_from_next_work_and_missing_file_is_empty(self):
        rows = queue.load()
        expected = parse_queue(queue.NEXT_WORK.read_text("utf-8"))
        self.assertTrue(expected)
        self.assertEqual([row["id"] for row in rows], [row["id"] for row in expected])
        page = self.render("")
        self.assertIn(f"{len(rows)} tasks", page)
        self.assertIn(f'{control.REPOSITORY}/issues/189"', page)
        for row in rows:
            self.assertIn(f'in%3Atitle+{row["id"]}">', page)
        self.assertEqual(queue.load(Path(tempfile.gettempdir()) / "missing-next-work.md"), [])

    def test_queue_accepts_optional_final_pipe_only_inside_the_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "NEXT_WORK.md"
            path.write_text(
                "| Q1 | Earlier | Held | — | Earlier row |\n"
                "## Execution queue\n"
                "| Q8 | **Control** | In progress | Q2 | [Review](url)\n"
                "| Q10 | Release | Blocked | Q7, Q8 | Wait |\n"
                "## History\n"
                "| Q11 | Later | Done | — | Later row |\n",
                encoding="utf-8",
            )
            rows = queue.load(path)
            self.assertEqual([row["id"] for row in rows], ["Q8", "Q10"])
            self.assertEqual(rows[0]["work"], "Control")
            self.assertEqual(rows[0]["entry"], "Review")
            self.assertFalse(rows[0]["blocking"])
            self.assertTrue(rows[1]["blocking"])
            self.assertEqual(rows[1]["depends"], "Q7, Q8")
            path.write_bytes(b"\xff")
            self.assertEqual(queue.load(path), [])

    def test_overview_tracks_35_stages_and_7_gates(self):
        page = self.render("").split('class="stage-track"', 1)[1].split("</ol>", 1)[0]
        self.assertEqual(page.count('class="track-cell track-cell--'), 35)
        self.assertEqual(page.count('class="track-gate track-gate--'), 7)

    def test_stages_page_shows_tracks_tasks_and_gate_conditions(self):
        page = self.render("roadmap")
        for track in control.roadmap()["tracks"]:
            self.assertIn(escape(track["name"]), page)
        for gate in control.roadmap()["gates"]:
            self.assertIn(escape(gate["condition"]), page)
        self.assertIn('<a href="/control#Q25">Q25</a> in progress', page)
        self.assertNotIn("not listed", page)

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
