"""Shared page components keep one look, one meaning and accessible markup on every page."""

import re
import unittest

from frontend import components
from frontend.catalog import CATALOG, Platform, platform_root
from frontend.views import render_page


class ComponentTests(unittest.TestCase):
    def test_recorded_states_have_one_label_and_unknown_ones_stay_visible(self):
        self.assertIn("Succeeded", components.status("succeeded"))
        self.assertIn("badge--good", components.status("succeeded"))
        self.assertIn("badge--bad", components.status("failed"))
        unknown = components.status("<new> state")
        self.assertIn("&lt;new&gt; state", unknown)
        self.assertNotIn("<new>", unknown)

    def test_table_cells_name_their_column_for_the_phone_layout(self):
        html = components.table("Two & more", ("Name", "Size"), [("A", "1"), ("B", "2")])
        self.assertIn('aria-label="Two &amp; more"', html)
        self.assertEqual(html.count('role="row"'), 3)
        self.assertEqual(html.count('data-label="Size"'), 2)
        self.assertEqual(html.count("<th scope='row'>"), 2)
        with self.assertRaises(ValueError):
            components.table("Short row", ("Name", "Size"), [("A",)])
        with self.assertRaises(KeyError):
            components.table("Unknown layout", ("Name",), [], phone="wide")

    def test_collection_keeps_every_entry_and_marks_the_later_ones_in_each_view(self):
        names = [f"item-{number}" for number in range(5)]
        view = "".join(f"<li{components.entry(name, group='a')}>{name}</li>" for name in names)
        html = components.collection(
            "things", view + view, noun="saved things", total=len(names), page_size=3
        )
        for name in names:
            self.assertEqual(html.count(f'data-item="{name}"'), 2)
        later = re.findall(r'data-later data-item="([^"]+)"', html)
        self.assertEqual(later, names[3:] * 2)
        self.assertIn("5 saved things", html)
        self.assertEqual(
            components.collection("none", "<p>Empty</p>", noun="x", total=0), "<p>Empty</p>"
        )

    def test_filters_and_values_are_escaped(self):
        options = (('"><b>', "<i>One</i>"), ("two", "Two"))
        for chips in (True, False):
            found = components.Filter("kind", "Kind", options, chips=chips)
            html = components.collection(
                "things",
                f"<li{components.entry('a', kind='"><b>')}></li>",
                noun="things",
                total=1,
                filters=(found,),
            )
            self.assertNotIn("<b>", html)
            self.assertNotIn("<i>", html)

    def test_pager_stops_at_both_ends(self):
        self.assertEqual(components.pager(1, 1, str, "runs"), "")
        first = components.pager(1, 3, lambda page: f"?page={page}", "runs")
        self.assertEqual(re.findall(r'href="([^"]+)"', first), ["?page=2"])
        self.assertIn("Page 1 of 3", first)
        last = components.pager(3, 3, lambda page: f"?page={page}", "runs")
        self.assertEqual(re.findall(r'href="([^"]+)"', last), ["?page=2"])

    def test_cards_shorten_long_decimals_but_the_record_keeps_them(self):
        metric = {"value": 6.420867806486853e-05, "unit": "m"}
        self.assertEqual(components.brief(metric), "6.421e-05 m")
        self.assertIn("6.420867806486853e-05 m", components.metric_bars({"mae": metric}))
        self.assertEqual(components.brief({"value": 15993, "unit": "points"}), "15993 points")
        self.assertEqual(components.brief({"value": True}), "yes")

    def test_only_saved_ratios_get_a_bar(self):
        html = components.metric_bars(
            {
                "linked": {"value": 3, "unit": "of 12 pairs"},
                "restored": {"value": True, "unit": "of 1 run"},
                "points": {"value": 40, "unit": "points"},
            }
        )
        self.assertEqual(html.count("<meter "), 1)
        self.assertIn("25%", html)


class PageMarkupTests(unittest.TestCase):
    """Every page without local data: the state a new computer or the Docker image shows."""

    def pages(self):
        for platform in Platform:
            root = platform_root(platform)
            for _, group in CATALOG[platform]:
                for page in group:
                    if not page.address:
                        yield page.path, render_page(platform, page, root, "c" * 32)

    def test_pages_follow_the_content_policy(self):
        for path, page in self.pages():
            with self.subTest(path):
                scripts = re.findall(r"<script\b[^>]*>", page)
                for tag in scripts:
                    self.assertTrue(
                        'src="/workspace-static/' in tag or 'type="application/json"' in tag, tag
                    )
                for tag in re.findall(r"<[a-z][^>]*>", page):
                    self.assertNotRegex(tag, r"\s(style|on[a-z]+)=")
                    if tag.startswith("<form"):  # A script reads these; none names a target.
                        self.assertNotIn(" action=", tag)
                self.assertNotIn("<style", page)

    def test_identifiers_and_headings_are_unique_and_ordered(self):
        for path, page in self.pages():
            with self.subTest(path):
                found = re.findall(r'\sid="([^"]+)"', page)
                self.assertEqual(sorted(found), sorted(set(found)))
                main = page.split('<main id="main-content"', 1)[1].split("</main>", 1)[0]
                levels = [int(level) for level in re.findall(r"<h([1-6])[\s>]", main)]
                self.assertEqual(levels[0], 1)
                self.assertEqual(levels.count(1), 1)
                for above, below in zip(levels, levels[1:], strict=False):
                    self.assertLessEqual(below - above, 1, levels)


if __name__ == "__main__":
    unittest.main()
