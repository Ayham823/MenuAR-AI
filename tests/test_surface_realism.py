"""colmap-surface-v2 realism layer: closed holes, outline-only walls, occlusion and roughness.

Small authored meshes with known answers; no food data. Needs the ``engines`` group (OpenCV,
SciPy) and is skipped without it.
"""

import importlib.util
import unittest
import zipfile
from io import BytesIO

import numpy as np

HAS_ENGINES = all(importlib.util.find_spec(name) for name in ("cv2", "scipy", "xatlas"))


def _grid(n=10, size=1.0, hole=None, height=0.2):
    """Flat n x n quad grid at Y=height; ``hole`` = (i0, i1, j0, j1) cells left out."""
    xs = np.linspace(0, size, n + 1)
    verts = np.array([[x, height, z] for z in xs for x in xs])
    faces = []
    for j in range(n):
        for i in range(n):
            if hole and hole[0] <= i < hole[1] and hole[2] <= j < hole[3]:
                continue
            a, b, c, d = (
                j * (n + 1) + i,
                j * (n + 1) + i + 1,
                (j + 1) * (n + 1) + i,
                (j + 1) * (n + 1) + i + 1,
            )
            faces += [(a, c, b), (b, c, d)]
    return verts, np.array(faces)


def _split_seam(verts, faces, n=10):
    """Duplicate the vertices of the middle column so the left and right halves are separate
    UV charts (what xatlas does at a seam): same positions, different vertex ids."""
    column = n // 2
    seam = [j * (n + 1) + column for j in range(n + 1)]
    copy = {v: len(verts) + k for k, v in enumerate(seam)}
    verts = np.concatenate([verts, verts[seam]])
    faces = faces.copy()
    right = verts[faces].mean(axis=1)[:, 0] > column / n
    for f in np.flatnonzero(right):
        faces[f] = [copy.get(int(v), int(v)) for v in faces[f]]
    uvs = np.column_stack([verts[:, 0], verts[:, 2]])
    return verts, faces, uvs


@unittest.skipUnless(HAS_ENGINES, "engines dependency group not installed")
class HoleAndWallTest(unittest.TestCase):
    def test_interior_hole_is_closed_and_the_outline_stays_open(self):
        from ai.surface_realism import fill_holes, surface_report

        verts, faces = _grid(hole=(4, 6, 4, 6))
        self.assertEqual(surface_report(verts, faces)["boundary_loops"], 2)
        v2, f2, report = fill_holes(verts, faces)
        self.assertEqual(report["holes_filled"], 1)
        self.assertEqual(len(f2) - len(faces), 8)  # fan over the 8 edges of the 2x2 hole
        after = surface_report(v2, f2)
        self.assertEqual(after["boundary_loops"], 1)
        self.assertEqual(after["non_manifold_edges"], 0)
        np.testing.assert_allclose(v2[-1], [0.5, 0.2, 0.5])

    def test_walls_follow_the_outline_not_uv_seams(self):
        from ai.surface_realism import WALL_BAND, surface_report, walls_with_band

        verts, faces = _grid()
        verts, faces, uvs = _split_seam(verts, faces)
        uvs[:, 1] = WALL_BAND + uvs[:, 1] * (1 - WALL_BAND)
        pos, f2, uv2, src, wall = walls_with_band(verts, faces, uvs, 0.01, 1024)
        self.assertEqual(int(wall.sum()), 2 * 40)  # two triangles per outline edge, none at seam
        report = surface_report(pos, f2)
        self.assertEqual(report["non_manifold_edges"], 0)
        self.assertEqual(report["boundary_loops"], 1)  # only the floor edge stays open
        new = np.unique(f2[wall])
        self.assertTrue((uv2[new, 1] < WALL_BAND).all())
        self.assertAlmostEqual(float(pos[new, 1].min()), 0.0)
        np.testing.assert_allclose(src[new].min(axis=0)[1], WALL_BAND, atol=1e-9)

    def test_occlusion_is_open_on_top_and_darker_on_walls(self):
        from ai.surface_realism import WALL_BAND, ambient_occlusion, walls_with_band

        verts, faces = _grid(n=8, height=0.15)
        uvs = np.column_stack([verts[:, 0], WALL_BAND + verts[:, 2] * (1 - WALL_BAND) * 0.98])
        pos, f2, uv2, _, wall = walls_with_band(verts, faces, uvs, 0.01, 256)
        ao, where = ambient_occlusion(pos, f2, uv2, size=256, count=64, res=256)
        value = ao[where["rows"], where["cols"]]
        on_wall = wall[where["tri"]]
        self.assertGreater(value[~on_wall].mean(), 0.95)
        self.assertLess(value[on_wall].mean(), 0.75)
        self.assertGreater(value[on_wall].mean(), 0.2)

    def test_roughness_is_lower_where_brightness_changes_between_photos(self):
        from ai.surface_realism import ROUGHNESS_RANGE, roughness_from_spread

        spread = np.full((64, 64), 0.05, np.float32)
        spread[20:40, 20:40] = 0.4  # a highlight that moves between photos
        known = np.ones_like(spread, bool)
        rough, info = roughness_from_spread(spread, known)
        self.assertAlmostEqual(float(rough[5, 5]), ROUGHNESS_RANGE[1], 3)
        self.assertLess(float(rough[30, 30]), 0.6)
        self.assertIn("heuristic", info["method"])


class PresetTest(unittest.TestCase):
    def test_v1_preset_keeps_the_recorded_pipeline(self):
        from ai.surface import VERSION, VERSION_V2, Options

        self.assertFalse(Options.preset("v1").realism)
        self.assertEqual(Options.preset("v1").version, VERSION)
        self.assertEqual(Options().version, VERSION)
        self.assertEqual(Options.preset("v2").version, VERSION_V2)
        with self.assertRaises(ValueError):
            Options.preset("v3")


class MaterialPackageTest(unittest.TestCase):
    def setUp(self):
        self.positions = np.array([[0, 0, 0], [0.1, 0, 0], [0, 0, 0.1], [0.1, 0.02, 0.1]], float)
        self.faces = np.array([[0, 1, 2], [1, 3, 2]])
        self.uvs = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float)
        self.texture = b"\xff\xd8\xff\xe0colour\xff\xd9"
        self.orm = b"\xff\xd8\xff\xe0orm-map\xff\xd9"

    def test_glb_and_usdz_carry_the_same_material_maps(self):
        from ai.textured_ar import glb, read_glb, read_usdz, usdz

        a = read_glb(glb(self.positions, self.faces, self.uvs, self.texture, orm_jpeg=self.orm))
        b = read_usdz(usdz(self.positions, self.faces, self.uvs, self.texture, self.orm))
        self.assertEqual((a["texture"], a["orm"]), (self.texture, self.orm))
        self.assertEqual((b["texture"], b["orm"]), (self.texture, self.orm))
        material = a["document"]["materials"][0]
        self.assertEqual(material["occlusionTexture"], {"index": 1})
        pbr = material["pbrMetallicRoughness"]
        self.assertEqual(pbr["metallicRoughnessTexture"], {"index": 1})
        self.assertEqual((pbr["metallicFactor"], pbr["roughnessFactor"]), (0, 1))

    def test_usdz_maps_are_stored_aligned_and_wired_to_roughness_and_occlusion(self):
        from ai.textured_ar import usdz

        data = usdz(self.positions, self.faces, self.uvs, self.texture, self.orm)
        with zipfile.ZipFile(BytesIO(data)) as archive:
            self.assertEqual(archive.namelist(), ["model.usda", "texture.jpg", "orm.jpg"])
            for info in archive.infolist():
                name, extra = np.frombuffer(data, "<u2", 2, info.header_offset + 26)
                self.assertEqual((info.header_offset + 30 + name + extra) % 64, 0)
            layer = archive.read("model.usda").decode()
        self.assertIn("inputs:roughness.connect = </Root/Materials/FoodPhoto/ORM.outputs:g>", layer)
        self.assertIn("inputs:occlusion.connect = </Root/Materials/FoodPhoto/ORM.outputs:r>", layer)
        self.assertIn('token inputs:sourceColorSpace = "raw"', layer)

    def test_without_maps_the_package_is_unchanged(self):
        from ai.textured_ar import glb, read_glb

        a = read_glb(glb(self.positions, self.faces, self.uvs, self.texture))
        self.assertIsNone(a["orm"])
        self.assertNotIn("occlusionTexture", a["document"]["materials"][0])
        self.assertEqual(len(a["document"]["images"]), 1)


if __name__ == "__main__":
    unittest.main()
