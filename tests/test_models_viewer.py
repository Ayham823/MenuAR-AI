"""Saved 3D packages open in the browser viewer exactly as packaged, and pages label them honestly."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import test_stage07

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
        # The same saved model once on its card and once in the full record of its level.
        self.assertEqual(page.count("model-canvas--thumb"), 2)
        self.assertEqual(page.count('class="level-card"'), len(levels))

    def test_gallery_retains_variants_and_unregistered_surfaces(self):
        from dataclasses import replace

        base = self.saved[0]
        surface = replace(
            base,
            ident="bread",
            title="Bread & crust",
            level=None,
            manifest={"representation": "textured_mesh"},
        )
        variant = replace(base, ident="other-run")
        page = self.render("evolution", [base, surface, variant])
        for item in (base, variant):
            self.assertIn(f'/ai/3d-ar?model={item.ident}"', page)
        self.assertEqual(page.count("View results and evidence"), len(load()))
        # A model that names no level is listed in the 3D library with every other model.
        page = self.render("3d-ar", [base, surface, variant])
        for item in (base, surface, variant):
            self.assertIn(f'/ai/3d-ar?model={item.ident}#viewer"', page)
        self.assertIn("Bread &amp; crust", page)

    def test_two_models_open_side_by_side_with_their_recorded_facts(self):
        from dataclasses import replace

        base = self.saved[0]
        other = replace(base, ident="other-run", title="Other <run>")
        page = self.render("3d-ar", [base, other], {"model": base.ident, "compare": other.ident})
        self.assertIn('id="model-view"', page)
        self.assertIn('id="model-view-second"', page)
        self.assertEqual(page.count("data-interactive"), 2)
        self.assertIn("size and position are not comparable", page)
        self.assertIn("Other &lt;run&gt;", page)
        self.assertNotIn("Other <run>", page)
        # A model is never compared with itself, and an unknown one opens the single viewer.
        for value in (base.ident, "missing"):
            page = self.render("3d-ar", [base, other], {"model": base.ident, "compare": value})
            self.assertNotIn('id="model-view-second"', page)

    def test_bread_comparison_checks_order_inputs_and_photos(self):
        import json
        from dataclasses import replace
        from hashlib import sha256
        from unittest.mock import patch

        from frontend.evolution import bread_gallery
        from scripts import sync_data

        root = Path(self.folder.name)
        folder = root / "bread-comparison"
        folder.mkdir()
        raw = b"\xff\xd8fixture"
        (folder / "00.jpg").write_bytes(raw)
        photos = [{"sha256": sha256(raw).hexdigest(), "input_sha256": "0" * 64} for _ in range(14)]
        inputs = [{"name": f"{i:02d}.jpg", "sha256": "0" * 64} for i in range(14)]
        digest = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        base = self.saved[0]
        entries = [base]
        for version in (1, 2):
            manifest = dict(
                base.manifest,
                representation="textured_mesh",
                input={"sha256": digest},
                mesh={"triangles": 10, "texture_px": 128},
            )
            entries.append(replace(base, ident=f"sample-surface-v{version}", manifest=manifest))
        pairs = {e.ident: {k: v["sha256"] for k, v in e.manifest["files"].items()} for e in entries}

        def write():
            (folder / "comparison.json").write_text(json.dumps(dict(photos=photos, models=pairs)))

        with patch.object(sync_data, "DATA", root):
            write()
            comparison = models.bread_comparison(entries)
            self.assertEqual(models.bread_photo(entries, 0), raw)
            share = phone_ar.Share(entries, "http://192.168.1.20:8766", 5)
            self.assertEqual(bread_gallery(comparison[0], share).count('class="qr-code"'), 3)
            (folder / "00.jpg").write_bytes(raw + b"bad")
            self.assertIsNone(models.bread_photo(entries, 0))
            photos[0]["input_sha256"] = "1" * 64
            write()
            self.assertIsNone(models.bread_comparison(entries))

    def test_qr_page_marks_levels_with_a_3d_package(self):
        page = self.render("qr", self.saved)
        self.assertIn("Phone sharing is off", page)
        self.assertEqual(page.count("3D + AR"), 1)
        self.assertIn("--phone-ar-models", page)

    def test_phone_level_page_shows_the_linked_model_inline(self):
        share = phone_ar.Share(
            phone_ar.catalog(Path(self.folder.name)), "http://192.168.1.20:8766", 5
        )
        level = next(
            e
            for e in share.entries.values()
            if e.level == "L05-p03-incremental-study" and e.kind == "level"
        )
        page = share.result(level).decode()
        self.assertIn('id="view"', page)
        self.assertIn("m/unit-points.glb", page)
        self.assertIn("Five authored unit points", page)
        link, svg = share.model_qr("unit-points")
        self.assertTrue(link.endswith("/r/unit-points"))
        self.assertIn("<svg", svg)
        self.assertIsNone(share.model_qr(level.ident))
        self.assertNotIn(link, self.render("3d-ar", self.saved))
        shared = render_page(
            Platform.RESEARCH, pages(Platform.RESEARCH)["3d-ar"], "/ai", "c" * 32, share, self.saved
        )
        self.assertIn(link, shared)


class ModelRouteTests(unittest.TestCase):
    def test_a_preview_asks_for_fewer_points_within_the_viewer_limit(self):
        fixture = test_stage07.WorkspaceTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture.app.state.ar_models = make(Path(self.enterContext(TemporaryDirectory())))
        address = "/ai/models/unit-points/points"
        full = fixture.client.get(address).json()
        few = fixture.client.get(f"{address}?limit=2").json()
        self.assertEqual((full["shown"], few["shown"], few["total"]), (5, 2, 5))
        for value in ("0", "-1", "x", models.POINT_LIMIT + 1):
            self.assertEqual(fixture.client.get(f"{address}?limit={value}").status_code, 422, value)


if __name__ == "__main__":
    unittest.main()
