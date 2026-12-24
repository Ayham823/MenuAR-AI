"""Research & AI pages render saved ledger values and the opt-in phone share honestly."""

import unittest

from frontend.catalog import RESEARCH_ALIASES, Platform, pages
from frontend.views import render_page
from scripts import phone_ar
from scripts.levels import load


class ResearchPagesTest(unittest.TestCase):
    def render(self, slug, phone=None):
        return render_page(
            Platform.RESEARCH, pages(Platform.RESEARCH)[slug], "/ai", "c" * 32, phone
        )

    def test_every_page_and_earlier_address_is_kept(self):
        self.assertEqual(
            list(pages(Platform.RESEARCH)),
            [
                "",
                "studio",
                "generate",
                "playground",
                "3d-ar",
                "qr",
                "evolution",
                "compare",
                "research",
            ],
        )
        for old, new in RESEARCH_ALIASES.items():
            self.assertIn(new, pages(Platform.RESEARCH), old)

    def test_evolution_lists_every_saved_level_once(self):
        levels = load()
        page = self.render("evolution")
        self.assertEqual(page.count('class="level-card"'), len(levels))
        for ident in levels:
            self.assertEqual(page.count(f'id="level-{ident}"'), 1)

    def test_qr_page_is_off_until_the_share_runs(self):
        self.assertIn("Phone sharing is off", self.render("qr"))
        self.assertNotIn('class="qr-code"', self.render("qr"))
        share = phone_ar.Share(phone_ar.catalog(None), "http://192.168.1.20:8766", 5)
        shared = self.render("qr", share)
        self.assertEqual(shared.count("data-qr-card"), len(load()))
        self.assertIn(f"http://192.168.1.20:8766/s/{share.token}/", shared)

    def test_studio_holds_the_capture_workbench_and_compare_holds_the_picker(self):
        studio = self.render("studio")
        self.assertIn('id="food-pair"', studio)
        self.assertIn("capture-pair.js", studio)
        self.assertIn('id="level-compare-table"', self.render("compare"))


if __name__ == "__main__":
    unittest.main()
