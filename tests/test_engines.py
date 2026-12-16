import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from scripts import engines


class EnginesCliTest(unittest.TestCase):
    def test_sfm_refuses_empty_image_folder(self):
        with TemporaryDirectory() as root:
            with self.assertRaisesRegex(SystemExit, "no images"):
                engines.main(["sfm", root, str(Path(root) / "out")])

    def test_sfm_never_writes_into_existing_output(self):
        with TemporaryDirectory() as root:
            images, out = Path(root, "images"), Path(root, "out")
            images.mkdir()
            (images / "a.jpg").write_bytes(b"x")
            out.mkdir()
            (out / "keep.txt").write_text("earlier run")
            with self.assertRaisesRegex(SystemExit, "refusing"):
                engines.main(["sfm", str(images), str(out)])
            self.assertEqual((out / "keep.txt").read_text(), "earlier run")

    def test_check_reports_every_engine_and_fails_once(self):
        def broken():
            raise ImportError("missing")

        with (
            TemporaryDirectory() as root,
            mock.patch.object(engines, "DATA", Path(root)),
            mock.patch.object(engines, "check_torch", lambda: {"version": "t"}),
            mock.patch.object(engines, "check_pycolmap", broken),
        ):
            stream = StringIO()
            with redirect_stdout(stream):
                code = engines.main(["check", "--skip-blender"])
        report = json.loads(stream.getvalue())
        self.assertEqual(code, 1)
        self.assertFalse(report["ok"])
        self.assertEqual(report["engines"]["torch"], {"version": "t"})
        self.assertIn("ImportError", report["engines"]["pycolmap"]["error"])
        self.assertTrue(report["data"]["writable"])
        self.assertNotIn("blender", report["engines"])


if __name__ == "__main__":
    unittest.main()
