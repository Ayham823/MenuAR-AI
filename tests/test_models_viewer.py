"""Saved 3D packages open in the browser viewer exactly as packaged, and pages label them honestly."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from frontend import models
from frontend.catalog import Platform, pages
from frontend.views import render_page
from scripts import phone_ar
from scripts.levels import load

POINTS = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 2.0, 0.0), (0.0, 0.0, 3.0), (1.0, 1.0, 1.0)]
COLORS = [(10, 20, 30), (40, 50, 60), (70, 80, 90), (100, 110, 120), (130, 140, 150)]


def make(folder: Path) -> list:
    phone_ar.package(
        None,
        folder,
        ident="unit-points",
        title="Five authored unit points",
        data_class="synthetic",
        representation="sparse_points",
        source="tests.test_models_viewer",
        note="Authored points for a unit test, not food.",
        level="L05-p03-incremental-study",
        keep=1.0,
        points=(POINTS, COLORS, "unit.json", b"unit"),
    )
    return models.load(folder)


class ModelsViewerTest(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.saved = make(Path(self.folder.name))

    def tearDown(self):
        self.folder.cleanup()

    def render(self, slug, saved=(), query=None):
        return render_page(
            Platform.RESEARCH,
            pages(Platform.RESEARCH)[slug],
            "/ai",
            "c" * 32,
            None,
            saved,
            query,
        )

    def test_points_are_the_packaged_points_in_order(self):
        cloud = models.points(self.saved[0])
        self.assertEqual((cloud["total"], cloud["shown"]), (5, 5))
        self.assertEqual(cloud["colors"], [value for color in COLORS for value in color])
        xyz = [cloud["points"][i : i + 3] for i in range(0, 15, 3)]
        # Packages are normalized for display; relative positions are kept exactly.
        width = xyz[1][0] - xyz[0][0]
        self.assertGreater(width, 0)
        for (x, y, z), original in zip(xyz, POINTS, strict=True):
            self.assertAlmostEqual((x - xyz[0][0]) / width, original[0], places=3)
            self.assertAlmostEqual((y - xyz[0][1]) / width, original[1], places=3)
            self.assertAlmostEqual((z - xyz[0][2]) / width, original[2], places=3)
        self.assertEqual(cloud["class"], "synthetic")
        self.assertEqual(cloud["scale"], "display_only")

    def test_points_are_thinned_evenly_and_say_so(self):
        cloud = models.points(self.saved[0], limit=2)
        self.assertEqual((cloud["total"], cloud["shown"]), (5, 2))

    def test_a_tampered_package_is_not_listed(self):
        glb = Path(self.folder.name) / "unit-points.glb"
        glb.write_bytes(glb.read_bytes()[:-4] + b"\0\0\0\1")
        with self.assertRaises(ValueError):
            models.load(Path(self.folder.name))

    def test_missing_folder_lists_nothing(self):
        self.assertEqual(models.load(None), [])
        self.assertEqual(models.load(Path(self.folder.name) / "absent"), [])

    def test_3d_page_shows_an_empty_state_without_models(self):
        page = self.render("3d-ar")
        self.assertIn("No saved 3D models attached", page)
        self.assertNotIn('id="model-view"', page)

    def test_3d_page_opens_the_selected_model_with_its_label_and_downloads(self):
        page = self.render("3d-ar", self.saved, {"model": "unit-points"})
        self.assertIn('data-model="unit-points"', page)
        self.assertIn("Synthetic fixture", page)
        self.assertIn("/ai/models/unit-points/download/glb", page)
        self.assertIn("not the real size", page)

    def test_gallery_has_one_card_per_level_and_a_3d_thumbnail_only_where_saved(self):
        levels = load()
        page = self.render("evolution", self.saved)
        self.assertEqual(page.count('data-group="'), len(levels))
        self.assertEqual(page.count('data-3d="yes"'), 1)
        self.assertEqual(page.count("model-canvas--thumb"), 1)
        self.assertEqual(page.count('class="level-card"'), len(levels))


if __name__ == "__main__":
    unittest.main()
