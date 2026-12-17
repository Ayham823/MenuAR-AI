import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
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

    def test_cpu_profile_threads_reach_every_stage_and_the_summary(self):
        fake = mock.MagicMock()
        fake.__version__ = "fake"
        fake.FeatureExtractionOptions.return_value.sift.max_num_features = 0
        fake.incremental_mapping.return_value = {}
        for threads, expected in ((None, 2), ("1", 1)):
            with (
                self.subTest(threads=threads),
                TemporaryDirectory() as root,
                mock.patch.dict("sys.modules", {"pycolmap": fake}),
            ):
                images, out = Path(root, "images"), Path(root, "out")
                images.mkdir()
                (images / "a.jpg").write_bytes(b"x")
                argv = ["sfm", str(images), str(out), "--cpu-profile"]
                argv += ["--threads", threads] if threads else []
                with redirect_stdout(StringIO()):
                    self.assertEqual(engines.main(argv), 2)
                summary = json.loads((out / "summary.json").read_text("utf-8"))
                self.assertEqual(summary["options"]["threads"], expected)
                self.assertEqual(fake.FeatureExtractionOptions.return_value.num_threads, expected)
                fake.FeatureMatchingOptions.assert_called_with(num_threads=expected, use_gpu=False)
                fake.IncrementalPipelineOptions.assert_called_with(
                    num_threads=expected, ba_use_gpu=False, random_seed=42, min_model_size=3
                )

    def test_sfm_rejects_out_of_range_threads(self):
        with TemporaryDirectory() as root, redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                engines.main(["sfm", root, str(Path(root) / "out"), "--threads", "0"])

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
