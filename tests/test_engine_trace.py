"""The trace wrapper keeps an engine's output and records where its cameras stand."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

READY = all(importlib.util.find_spec(name) for name in ("cv2", "skimage", "scipy", "xatlas"))
ROOT = Path(__file__).resolve().parent.parent
ENGINE = """
import json, sys
from pathlib import Path
import numpy as np
from ai import surface, textured_ar
from tests.test_geometry_check import ball
from tests.test_outline_hull import scene
out = Path(sys.argv[1]); out.mkdir()
if len(sys.argv) > 2:
    raise SystemExit(int(sys.argv[2]))
views = scene(6)[0]
vmap, faces, uvs = surface.unwrap(*ball(count=12))
verts = ball(count=12)[0][vmap]
texture, _ = surface.bake(views, verts, faces, uvs, 64)
turned = (verts - verts.min(axis=0)) @ np.array([[0, 0, 1.0], [0, 1, 0], [-1, 0, 0]])
placed, _ = textured_ar.place(turned, None)
np.savez(out / "model.npz", placed=placed, texture=texture, verts=verts)
(out / "summary.json").write_text(json.dumps({"status": "succeeded"}))
"""


@unittest.skipUnless(READY, "install the engines profile")
class EngineTraceTest(unittest.TestCase):
    def engine(self, folder, *args, trace=True):
        Path(folder, "small_engine.py").write_text(ENGINE, "utf-8")
        path = os.pathsep.join((str(ROOT), folder))
        command = [sys.executable, "-m", *(["ai.engine_trace"] if trace else []), "small_engine"]
        return subprocess.run(
            [*command, *args],
            cwd=folder,
            env=os.environ | {"PYTHONPATH": path},
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_output_is_unchanged_and_the_model_lands_on_its_cameras(self):
        from ai.geometry_check import load_trace

        with tempfile.TemporaryDirectory() as folder:
            for name, trace in (("plain", False), ("traced", True)):
                done = self.engine(folder, name, trace=trace)
                self.assertEqual(done.returncode, 0, done.stderr)
            plain, traced = (
                dict(np.load(Path(folder, n, "model.npz"))) for n in ("plain", "traced")
            )
            for key in plain:
                np.testing.assert_array_equal(plain[key], traced[key])
            self.assertFalse(Path(folder, "plain/trace.npz").exists())
            cameras, matrix = load_trace(Path(folder, "traced/trace.npz"))
            self.assertEqual(len(cameras), 6)
            back = traced["placed"] @ matrix[:3, :3].T + matrix[:3, 3]
            self.assertLess(np.abs(back - traced["verts"]).max(), 1e-5)
            self.assertEqual(Path(folder, "stage.txt").read_text(), "package")

    def test_a_failed_engine_keeps_its_exit_code_and_leaves_no_trace(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.engine(folder, "out", "2").returncode, 2)
            self.assertFalse(Path(folder, "out/trace.npz").exists())

    def test_an_engine_that_links_photos_itself_announces_it(self):
        """Real case: outline-hull-v2 linked for minutes while the page still said "prepare"."""
        script = """
import sys, types
from pathlib import Path
def note(*_): print(Path("stage.txt").read_text())
linker = types.ModuleType("pycolmap"); linker.extract_features = note
sys.modules["pycolmap"] = linker
from ai import engine_trace, food_cut
food_cut.model_tracks = note
raise SystemExit(engine_trace.main(["own_linking"]))
"""
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "own_linking.py").write_text(
                "import pycolmap\nfrom ai import food_cut\n"
                "pycolmap.extract_features()\nfood_cut.model_tracks(None)\n",
                "utf-8",
            )
            done = subprocess.run(
                [sys.executable, "-c", script],
                cwd=folder,
                env=os.environ | {"PYTHONPATH": os.pathsep.join((str(ROOT), folder))},
                capture_output=True,
                text=True,
                timeout=120,
            )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.split(), ["align", "shape"])

    def test_similarity_is_recovered(self):
        from ai.engine_trace import similarity

        rng = np.random.default_rng(0)
        points = rng.normal(size=(50, 3))
        turn = np.linalg.qr(rng.normal(size=(3, 3)))[0]
        turn *= np.sign(np.linalg.det(turn))
        matrix, error = similarity(points, 2.5 * points @ turn.T + [1, 2, 3])
        self.assertLess(error, 1e-9)
        np.testing.assert_allclose(matrix[:3, :3], 2.5 * turn)


if __name__ == "__main__":
    unittest.main()
