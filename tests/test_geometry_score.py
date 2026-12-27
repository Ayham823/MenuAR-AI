import json
import unittest
from contextlib import redirect_stdout
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from ai import geometry_score as gs

ENGINES = find_spec("cv2") and find_spec("scipy")


class VolumeTest(unittest.TestCase):
    def test_volume_matches_the_formula_and_needs_no_floor(self):
        verts, faces = gs.dome(0.05, 0.04)
        truth = 2 / 3 * np.pi * 0.05**2 * 0.04 * 1e6
        closed = gs.volume(verts, faces, (0, 1, 0))
        self.assertTrue(closed["closed"])
        self.assertAlmostEqual(closed["ml"] / truth, 1, delta=0.002)
        self.assertAlmostEqual(gs.volume(verts, faces[:, ::-1], (0, 1, 0))["ml"], closed["ml"])
        without_floor = faces[(verts[faces][:, :, 1] > 0).any(axis=1)]
        opened = gs.volume(verts, without_floor, (0, 1, 0))
        self.assertFalse(opened["closed"])
        self.assertAlmostEqual(opened["ml"], closed["ml"], places=2)

    def test_split_corners_count_as_one_and_flipped_triangles_give_no_volume(self):
        verts, faces = gs.dome(rings=8, around=16)
        split = verts[faces].reshape(-1, 3), np.arange(3 * len(faces)).reshape(-1, 3)
        self.assertTrue(gs.volume(*split, (0, 1, 0))["closed"])
        faces = faces.copy()
        faces[5] = faces[5][::-1]
        broken = gs.volume(verts, faces, (0, 1, 0))
        self.assertIsNone(broken["ml"])
        self.assertIn("reason", broken)

    def test_boxes_that_touch_along_an_edge_keep_their_volume(self):
        corner = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
        sides = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
        box = np.array([t for a, b, c, d in sides for t in ((a, b, c), (a, c, d))])
        verts = np.r_[corner, corner + [1, 1, 0]] * 0.1
        both = gs.volume(verts, np.r_[box, box + 8], (0, 1, 0))
        self.assertTrue(both["closed"])
        self.assertAlmostEqual(both["ml"], 2000)
        self.assertNotIn("warning", both)

    def test_a_separate_piece_with_inverted_faces_gives_a_warning(self):
        verts, faces = gs.dome(rings=8, around=16)
        alone = gs.volume(verts, faces, (0, 1, 0))
        self.assertNotIn("warning", alone)
        self.assertNotIn("warning", gs.volume(verts, faces[:, ::-1], (0, 1, 0)))
        two = np.r_[verts, verts * 0.5 + [0.2, 0, 0]]
        right = gs.volume(two, np.r_[faces, faces + len(verts)], (0, 1, 0))
        self.assertNotIn("warning", right)
        self.assertAlmostEqual(right["ml"], alone["ml"] * 1.125, places=2)
        wrong = gs.volume(two, np.r_[faces, faces[:, ::-1] + len(verts)], (0, 1, 0))
        self.assertTrue(wrong["closed"])
        self.assertIn("warning", wrong)
        self.assertEqual(wrong["subtracted"]["pieces"], 1)
        self.assertAlmostEqual(wrong["subtracted"]["ml"], alone["ml"] / 8, places=2)
        self.assertAlmostEqual(wrong["ml"], alone["ml"] * 0.875, places=2)

    def test_times_are_added_and_a_reused_run_is_marked(self):
        full = gs.processing_time({"timings": {"sparse_s": 60, "depth_s": 40.5}})
        self.assertEqual(full, {"total_s": 100.5, "steps": {"sparse_s": 60.0, "depth_s": 40.5}})
        reused = gs.processing_time({"timings": {"sparse_s": 0.05, "depth_s": 1.6}})
        self.assertIn("warning", reused)
        self.assertIsNone(gs.processing_time({})["total_s"])


@unittest.skipUnless(ENGINES, "the engines group is not installed")
class GeometryScoreTest(unittest.TestCase):
    def test_distance_equals_a_search_of_every_triangle(self):
        rng = np.random.default_rng(4)
        verts, faces = gs.dome(rings=6, around=40)
        points = rng.uniform((-0.07, -0.02, -0.07), (0.07, 0.06, 0.07), (300, 3))
        points = np.r_[points, gs.sample(verts, faces, 300, 9)[0]]
        tri = verts[faces]
        every = np.array(
            [gs.to_triangle(np.tile(p, (len(tri), 1)), *tri.transpose(1, 0, 2)) for p in points]
        ).min(axis=1)
        found = gs.to_surface(points, verts, faces, count=20_000)
        self.assertTrue((found >= every - 1e-12).all())
        self.assertLess((found - every).max(), 5e-5)

    def test_known_errors_in_a_known_model_are_found(self):
        report = gs.known_errors(*gs.dome(rings=16, around=48), count=5_000)
        for name, case in report["cases"].items():
            self.assertTrue(case["ok"], (name, case))

    def test_a_turned_box_keeps_its_size(self):
        corners = np.array([[x, y, z] for x in (0, 0.12) for y in (0, 0.03) for z in (0, 0.08)])
        turn = np.deg2rad(33)
        c, s = np.cos(turn), np.sin(turn)
        size = gs.dimensions(corners @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), (0, 1, 0))
        for key, want in (("length_mm", 120), ("width_mm", 80), ("height_mm", 30)):
            self.assertAlmostEqual(size[key], want, delta=0.02)

    def test_depth_score_shows_a_lifted_model_and_missing_food(self):
        from ai import depth_reference as dr
        from tests.test_depth_reference import scene, slab

        ref, still = scene(0.03)
        right = gs.score_depth(ref, *slab(0.03), still)
        self.assertLess(right["accuracy"]["median_mm"], 0.01)
        self.assertGreater(right["completeness"]["within"]["1mm"], 0.99)
        up = dr.sheet_plane(ref)[0]
        lifted = gs.score_depth(ref, *slab(0.03), (1.0, np.eye(3), up * 0.004))
        self.assertAlmostEqual(lifted["accuracy"]["median_mm"], 4, delta=0.05)
        self.assertEqual(lifted["completeness"]["within"]["2mm"], 0)
        self.assertAlmostEqual(lifted["dimensions"]["error_percent"]["height_mm"], 13.33, delta=0.2)
        verts, faces = slab(0.03)
        verts[:, 0] = np.minimum(verts[:, 0], 0)
        half = gs.score_depth(ref, verts, faces, still)
        self.assertLess(half["accuracy"]["median_mm"], 0.01)
        self.assertAlmostEqual(half["completeness"]["within"]["1mm"], 0.5, delta=0.02)


@unittest.skipUnless(ENGINES, "the engines group is not installed")
class CommandTest(unittest.TestCase):
    def test_mesh_command_uses_units_and_the_given_move_and_keeps_old_files(self):
        from scripts.geometry_score import main

        verts, faces = gs.dome(rings=8, around=24)
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            lines = [f"v {x * 1000} {y * 1000} {z * 1000}" for x, y, z in verts]
            lines += [f"f {a + 1}//1 {b + 1}//1 {c + 1}//1" for a, b, c in faces]
            (folder / "model.obj").write_text("\n".join(lines))
            np.savez(folder / "known.npz", verts=verts + [0.2, 0, 0], faces=faces)
            move = np.eye(4)
            move[0, 3] = 0.2
            (folder / "move.json").write_text(json.dumps(move.tolist()))
            (folder / "summary.json").write_text('{"timings": {"sparse_s": 5, "depth_s": 7}}')
            command = ["mesh", *(str(folder / n) for n in ("model.obj", "known.npz", "out.json"))]
            command += ["--model-unit", "0.001", "--move", str(folder / "move.json")]
            command += ["--summary", str(folder / "summary.json")]
            with redirect_stdout(StringIO()):
                self.assertEqual(main(command), 0)
            result = json.loads((folder / "out.json").read_text())
            self.assertLess(result["accuracy"]["max_mm"], 0.01)
            self.assertEqual(result["volume"]["error_percent"]["ml"], 0)
            self.assertEqual(result["processing_time"]["total_s"], 12)
            with self.assertRaises(SystemExit):
                main(command)

    def test_a_model_without_real_size_is_marked(self):
        from scripts.geometry_score import display_only

        with TemporaryDirectory() as folder:
            model = Path(folder) / "model.glb"
            self.assertFalse(display_only(model))
            for status, want in (("display_only", True), ("metric", False)):
                model.with_suffix(".json").write_text(json.dumps({"scale": {"status": status}}))
                self.assertEqual(display_only(model), want)


if __name__ == "__main__":
    unittest.main()
