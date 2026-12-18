"""colmap-surface-v1: textured AR packages, depth from multiple views, fusion and real scale.

The reconstruction tests render a small synthetic scene with exactly known cameras (a textured
floor with a raised textured block), so they check geometry against ground truth. They need the
``engines`` dependency group (OpenCV, scikit-image, xatlas) and are skipped without it.
"""

import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HAS_ENGINES = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "xatlas", "scipy"))


def _camera(azimuth: float, elevation: float, distance: float, target=(0.0, 0.0, 0.0)):
    a, e = np.radians(azimuth), np.radians(elevation)
    target = np.asarray(target)
    centre = target + distance * np.array(
        [np.cos(e) * np.sin(a), -np.cos(e) * np.cos(a), np.sin(e)]
    )
    forward = (target - centre) / np.linalg.norm(target - centre)
    right = np.cross(forward, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    R = np.stack([right, down, forward])
    return R, -R @ centre


BLOCK = (-0.6, 0.6, -0.4, 0.4, 0.3)  # x0, x1, y0, y1, height


def _pattern(x, y):
    """Deterministic, well-textured albedo in [40, 215]."""
    v = (
        np.sin(x * 23.0) * np.cos(y * 19.0)
        + np.sin((x + 2 * y) * 41.0) * 0.5
        + np.cos((3 * x - y) * 67.0) * 0.35
    )
    return np.clip(128 + 55 * v, 40, 215)


def _render(R, t, K, width, height):
    """Ray-cast the floor (z=0) and the block top (z=h); returns RGB and true depth."""
    u, v = np.meshgrid(np.arange(width), np.arange(height))
    rays_cam = np.stack([u, v, np.ones_like(u)], -1).reshape(-1, 3) @ np.linalg.inv(K).T
    rays = rays_cam @ R  # world directions
    centre = -R.T @ t
    x0, x1, y0, y1, h = BLOCK
    depth = np.full(len(rays), np.inf)
    colour = np.zeros(len(rays))
    for z, block in ((h, True), (0.0, False)):
        s = (z - centre[2]) / rays[:, 2]
        p = centre + rays * s[:, None]
        inside = (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1)
        hit = (s > 0) & (inside if block else ~inside) & ~np.isfinite(depth)
        depth[hit] = (s * rays_cam[:, 2])[hit]
        colour[hit] = _pattern(p[hit, 0] + (5 if block else 0), p[hit, 1])
    depth[~np.isfinite(depth)] = 0
    rgb = np.repeat(colour.reshape(height, width, 1), 3, axis=2).astype(np.uint8)
    rgb[..., 0] = np.clip(rgb[..., 0] * 1.1, 0, 255)
    return rgb, depth.reshape(height, width).astype(np.float32)


def _scene(count=6, width=240, height=180):
    from ai.surface import View

    K = np.array([[220.0, 0, width / 2 - 0.5], [0, 220.0, height / 2 - 0.5], [0, 0, 1]])
    views, truth = [], []
    for i in range(count):
        R, t = _camera(-30 + 12 * i, 55, 4.0)
        image, depth = _render(R, t, K, width, height)
        views.append(View(f"v{i}", image, K, R, t, set(range(100))))
        truth.append(depth)
    return views, truth


class TexturedPackageTest(unittest.TestCase):
    def setUp(self):
        self.positions = np.array([[0, 0, 0], [0.1, 0, 0], [0, 0, 0.1], [0.1, 0.02, 0.1]], float)
        self.faces = np.array([[0, 1, 2], [1, 3, 2]])
        self.uvs = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float)
        self.texture = b"\xff\xd8\xff\xe0fake-jpeg\xff\xd9"

    def test_glb_and_usdz_carry_the_same_surface_and_texture(self):
        from ai.textured_ar import glb, read_glb, read_usdz, usdz

        a = read_glb(glb(self.positions, self.faces, self.uvs, self.texture))
        b = read_usdz(usdz(self.positions, self.faces, self.uvs, self.texture))
        np.testing.assert_array_equal(a["faces"], b["faces"])
        np.testing.assert_allclose(a["positions"], b["positions"], atol=1e-6)
        np.testing.assert_allclose(a["uvs"], b["uvs"], atol=1e-6)
        np.testing.assert_allclose(a["uvs"], self.uvs, atol=1e-6)
        self.assertEqual(a["texture"], self.texture)
        self.assertEqual(b["texture"], self.texture)
        material = a["document"]["materials"][0]["pbrMetallicRoughness"]
        self.assertEqual(material["metallicFactor"], 0)
        self.assertIn("baseColorTexture", material)

    def test_usdz_members_are_stored_and_64_byte_aligned(self):
        import zipfile
        from io import BytesIO

        from ai.textured_ar import usdz

        data = usdz(self.positions, self.faces, self.uvs, self.texture)
        with zipfile.ZipFile(BytesIO(data)) as archive:
            names = [info.filename for info in archive.infolist()]
            self.assertEqual(names, ["model.usda", "texture.jpg"])
            for info in archive.infolist():
                self.assertEqual(info.compress_type, zipfile.ZIP_STORED)
                name, extra = np.frombuffer(data, "<u2", 2, info.header_offset + 26)
                self.assertEqual((info.header_offset + 30 + name + extra) % 64, 0)

    def test_unknown_scale_is_display_only_and_marker_scale_is_metric(self):
        from ai.textured_ar import place

        _, display = place(self.positions * 37, None)
        self.assertEqual(display["status"], "display_only")
        self.assertAlmostEqual(max(display["extent_m"][0], display["extent_m"][2]), 0.24, 3)
        placed, metric = place(self.positions * 37, 1 / 370)
        self.assertEqual(metric["status"], "metric")
        self.assertAlmostEqual(metric["extent_m"][0], 0.01, 4)
        self.assertAlmostEqual(float(placed[:, 1].min()), 0.0)

    def test_invalid_triangles_are_refused(self):
        from ai.textured_ar import glb

        with self.assertRaises(ValueError):
            glb(self.positions, np.array([[0, 1, 9]]), self.uvs, self.texture)

    @unittest.skipUnless(importlib.util.find_spec("pxr"), "usd-core not installed")
    def test_usdz_opens_in_the_usd_sdk_and_passes_its_validators(self):
        from pxr import Usd, UsdGeom, UsdValidation

        from ai.textured_ar import usdz

        with TemporaryDirectory() as root:
            path = Path(root, "m.usdz")
            path.write_bytes(usdz(self.positions, self.faces, self.uvs, self.texture))
            stage = Usd.Stage.Open(str(path))
            mesh = UsdGeom.Mesh(stage.GetPrimAtPath("/Root/Result"))
            self.assertEqual(len(mesh.GetPointsAttr().Get()), 4)
            self.assertEqual(UsdGeom.GetStageUpAxis(stage), "Y")
            validators = UsdValidation.ValidationRegistry().GetOrLoadAllValidators()
            errors = UsdValidation.ValidationContext(validators).Validate(stage)
            self.assertEqual([e.GetMessage() for e in errors], [])


@unittest.skipUnless(HAS_ENGINES, "engines dependency group not installed")
class SurfaceReconstructionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ai import surface

        cls.views, cls.truth = _scene()
        cls.options = surface.Options(planes=96, ncc_window=7, min_ncc=0.5)
        neighbours = [
            [j for j in range(len(cls.views)) if j != i and abs(j - i) <= 2]
            for i in range(len(cls.views))
        ]
        depths = []
        for r in range(len(cls.views)):
            d, _ = surface.depth_map(cls.views, r, neighbours[r][:4], 2.5, 6.5, cls.options)
            depths.append(d)
        cls.depths = surface.consistent(cls.views, depths, neighbours, cls.options)

    def test_plane_sweep_depth_matches_the_true_depth(self):
        errors, valid = [], []
        for depth, truth in zip(self.depths, self.truth, strict=True):
            ok = (depth > 0) & (truth > 0)
            valid.append(ok.mean())
            errors.append(np.abs(depth[ok] - truth[ok]) / truth[ok])
        errors = np.concatenate(errors)
        self.assertGreater(float(np.mean(valid)), 0.5)
        self.assertLess(float(np.median(errors)), 0.005)
        self.assertLess(float(np.percentile(errors, 95)), 0.03)

    def test_fused_surface_finds_the_block_height_and_is_textured(self):
        from ai import surface

        sdf, weight, origin, size = surface.tsdf(
            self.views,
            self.depths,
            np.array([-1.2, -1.0, -0.2]),
            np.array([1.2, 1.0, 0.6]),
            surface.Options(voxels=96),
        )
        verts, faces = surface.surface_mesh(sdf, weight, origin, size)
        verts, faces = surface.keep_main(verts, faces)
        x0, x1, y0, y1, h = BLOCK
        top = (
            (verts[:, 0] > x0 + 0.1)
            & (verts[:, 0] < x1 - 0.1)
            & (verts[:, 1] > y0 + 0.1)
            & (verts[:, 1] < y1 - 0.1)
        )
        self.assertGreater(int(top.sum()), 50)
        self.assertAlmostEqual(float(np.median(verts[top, 2])), h, delta=0.02)
        floor = (np.abs(verts[:, 0]) > 0.8) & (np.abs(verts[:, 0]) < 1.0)
        self.assertAlmostEqual(float(np.median(verts[floor, 2])), 0.0, delta=0.02)
        vmap, tfaces, uvs = surface.unwrap(verts, faces)
        texture, info = surface.bake(self.views, verts[vmap], tfaces, uvs, 256)
        self.assertGreater(info["coverage"], 0.8)
        # the baked texture reproduces the true albedo on the block top
        tv = verts[vmap]
        sel = np.flatnonzero(
            (tv[:, 0] > -0.4) & (tv[:, 0] < 0.4) & (np.abs(tv[:, 1]) < 0.2) & (tv[:, 2] > h - 0.03)
        )
        px = np.clip((uvs[sel, 0] * 256).astype(int), 0, 255)
        py = np.clip(((1 - uvs[sel, 1]) * 256).astype(int), 0, 255)
        expected = _pattern(tv[sel, 0] + 5, tv[sel, 1])
        got = texture[py, px, 1].astype(float)
        self.assertLess(float(np.median(np.abs(got - expected))), 25)

    def test_look_at_and_up_point_at_the_scene(self):
        from ai import surface

        target = surface.look_at(self.views)
        np.testing.assert_allclose(target, [0, 0, 0], atol=0.05)
        points = np.concatenate(
            [
                surface.backproject(v, d)[d.reshape(-1) > 0]
                for v, d in zip(self.views, self.depths, strict=True)
            ]
        )
        up = surface.up_direction(self.views, points, target, 0)
        self.assertGreater(float(up["up"][2]), 0.98)

    def test_printed_marker_gives_metric_scale(self):
        import cv2

        from ai.surface import View, scale_from_marker

        dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        marker = cv2.aruco.generateImageMarker(dictionary, 0, 200)[:, ::-1]
        sheet = np.full((400, 400), 255, np.uint8)
        sheet[100:300, 100:300] = marker  # marker spans 2 model units
        K = np.array([[800.0, 0, 400], [0, 800, 300], [0, 0, 1]])
        to_plane = np.array([[0.01, 0, -2], [0, 0.01, -2], [0, 0, 1]])
        views = []
        for azimuth in (0, 25, 50, 75):
            R, t = _camera(azimuth, 50, 6.5)
            H = K @ np.column_stack([R[:, 0], R[:, 1], t]) @ to_plane
            image = cv2.warpPerspective(sheet, H, (800, 600), borderValue=128)
            views.append(View(str(azimuth), cv2.cvtColor(image, cv2.COLOR_GRAY2RGB), K, R, t))
        scale = scale_from_marker(views, 50)
        self.assertIsNotNone(scale)
        self.assertAlmostEqual(scale["metres_per_unit"], 0.025, delta=0.025 * 0.01)
        self.assertLess(scale["relative_spread"], 0.01)

    def test_no_marker_means_no_scale(self):
        from ai.surface import scale_from_marker

        self.assertIsNone(scale_from_marker(self.views, 50))


@unittest.skipUnless(HAS_ENGINES, "engines dependency group not installed")
class SurfaceCliTest(unittest.TestCase):
    def test_marker_sheet_has_the_requested_printed_size(self):
        import cv2

        from scripts import surface as cli

        with TemporaryDirectory() as root:
            path = Path(root, "marker.png")
            cli.main(["marker", str(path), "--mm", "40"])
            image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            corners, ids, _ = cv2.aruco.ArucoDetector(
                cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
            ).detectMarkers(image)
            self.assertEqual(ids.ravel().tolist(), [0])
            side_px = np.linalg.norm(corners[0][0][0] - corners[0][0][1])
            self.assertAlmostEqual(side_px / 300 * 25.4, 40, delta=0.3)

    def test_build_refuses_an_existing_output(self):
        from scripts import surface as cli

        with TemporaryDirectory() as root:
            photos, out = Path(root, "p"), Path(root, "o")
            photos.mkdir()
            (photos / "a.jpg").write_bytes(b"x")
            out.mkdir()
            (out / "keep").write_text("x")
            with self.assertRaisesRegex(SystemExit, "refusing"):
                cli.main(["build", str(photos), str(out)])


@unittest.skipUnless(HAS_ENGINES, "engines dependency group not installed")
class SurfacePackageTest(unittest.TestCase):
    def test_package_loads_in_the_viewer_as_a_textured_surface(self):
        from frontend import models
        from scripts import surface as cli

        positions = np.array([[0, 0, 0], [3, 0, 0], [0, 0, 3], [3, 1, 3]], float)
        mesh = {
            "positions": positions,
            "faces": np.array([[0, 1, 2], [1, 3, 2]]),
            "uvs": np.array([[0, 0], [1, 0], [0, 1], [1, 1]], float),
            "texture": np.full((64, 64, 3), 120, np.uint8),
        }
        summary = {
            "inputs": [{"name": "a.jpg", "sha256": "0" * 64}],
            "registered": 1,
            "texture": {"coverage": 1.0},
            "scale": None,
        }
        with TemporaryDirectory() as root:
            manifest = cli.package(
                mesh,
                summary,
                Path(root),
                ident="unit-surface",
                title="Unit surface",
                data_class="synthetic",
                source="tests",
                note="Authored quad, not food.",
                level=None,
            )
            self.assertTrue(manifest["mesh"]["parity"]["ok"])
            self.assertEqual(manifest["scale"]["status"], "display_only")
            entry = models.find(models.load(Path(root)), "unit-surface")
            answer = models.points(entry)
            self.assertEqual(answer["kind"], "mesh")
            self.assertEqual(answer["glb"], "/ai/models/unit-surface/download/glb")
            self.assertEqual(answer["triangles"], 2)
            with self.assertRaisesRegex(SystemExit, "immutable"):
                cli.package(
                    mesh,
                    summary,
                    Path(root),
                    ident="unit-surface",
                    title="x",
                    data_class="synthetic",
                    source="t",
                    note="n",
                    level=None,
                )
