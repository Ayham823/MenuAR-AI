import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from frontend.roadmap import ROADMAP, load
from scripts.levels import load as load_levels

BACKLOG = ROADMAP.parent.parent / "docs" / "00-project" / "stage-01" / "01.06-MASTER-BACKLOG.md"
ROW = re.compile(r"\| (S\d\d) \| ([^|]+) \| P\d \| [^|]+ \| ([^|]+) \|")


class RoadmapTests(unittest.TestCase):
    def test_stages_follow_the_master_backlog(self):
        expected = {
            match[1]: (
                match[2].strip(),
                [p.strip() for p in match[3].split(",") if p.strip() not in ("—", "")],
            )
            for match in ROW.finditer(BACKLOG.read_text("utf-8"))
        }
        stages = load()["stages"]
        self.assertEqual(len(expected), 35)
        for stage in stages:
            self.assertEqual((stage["name"], stage["predecessors"]), expected[stage["id"]])

    def test_linked_levels_exist_and_one_formal_stage_is_open(self):
        data, levels = load(), load_levels()
        for item in [*data["stages"], *data["engines"]]:
            self.assertTrue(set(item["levels"]) <= set(levels), item["id"])
        self.assertEqual([s["id"] for s in data["stages"] if s["status"] == "open"], ["S14"])
        self.assertTrue(all(gate["status"] == "not_reached" for gate in data["gates"]))

    def test_engine_evidence_links_reach_level_rows(self):
        from frontend.catalog import Platform, pages
        from frontend.views import render_page

        research = pages(Platform.RESEARCH)
        home = render_page(Platform.RESEARCH, research[""], "/ai", "c" * 32)
        engines = render_page(Platform.RESEARCH, research["research"], "/ai", "c" * 32)
        evolution = render_page(Platform.RESEARCH, research["evolution"], "/ai", "c" * 32)
        targets = set(re.findall(r'href="/ai/evolution#(level-[^"]+)"', home + engines))
        self.assertIn("level-L05-p03-incremental-study", targets)
        for target in targets:
            self.assertIn(f'id="{target}"', evolution)

    def test_container_image_includes_the_roadmap(self):
        root = ROADMAP.parent.parent
        self.assertIn(
            "!configs/roadmap.json", (root / ".dockerignore").read_text("utf-8").splitlines()
        )
        self.assertIn("COPY configs/roadmap.json", (root / "Dockerfile").read_text("utf-8"))

    def test_invalid_roadmaps_are_rejected(self):
        data = load()
        cases = [
            dict(data, stages=data["stages"][:-1]),
            dict(data, gates=[dict(data["gates"][0], status="done"), *data["gates"][1:]]),
            dict(data, engines=[dict(data["engines"][0], status="ready"), *data["engines"][1:]]),
            dict(data, stages=[dict(data["stages"][0], predecessors=["S99"]), *data["stages"][1:]]),
        ]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "roadmap.json"
            for case in cases:
                path.write_text(json.dumps(case), encoding="utf-8")
                with self.subTest(), self.assertRaises(ValueError):
                    load(path)


if __name__ == "__main__":
    unittest.main()
