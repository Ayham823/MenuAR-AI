"""scripts.learned_matching with fake ONNX sessions; needs the engines group (NumPy)."""

import importlib.util
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from scripts import learned_matching

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
if HAS_NUMPY:
    import numpy as np


class _Session:
    def __init__(self, outputs):
        self.outputs = outputs
        self.feeds = None

    def run(self, _names, feeds):
        self.feeds = feeds
        return self.outputs


@unittest.skipUnless(HAS_NUMPY, "engines dependency group not installed")
class LearnedMatchingTest(unittest.TestCase):
    def test_pad_replicates_the_right_and_bottom_edges_to_a_multiple_of_32(self):
        chw = np.arange(2 * 33 * 40, dtype=np.float32).reshape(2, 33, 40)
        padded = learned_matching.pad32(chw)
        self.assertEqual(padded.shape, (2, 64, 64))
        np.testing.assert_array_equal(padded[:, :33, :40], chw)
        np.testing.assert_array_equal(padded[:, 40, :40], chw[:, 32, :])
        np.testing.assert_array_equal(padded[:, :33, 63], chw[:, :, 39])

    def test_keypoints_follow_colmap_pixel_convention_and_drop_padding_and_low_scores(self):
        image = np.zeros((40, 50, 3), np.uint8)  # pads to 64 x 64
        keypoints = np.array([[[-1, -1], [1, 1], [0, 0], [-1, -1]]], np.float32)
        descriptors = np.eye(4, 128, dtype=np.float32)[None]
        scores = np.array([[0.9, 0.9, 0.9, 0.1]], np.float32)
        session = _Session([keypoints, descriptors, scores])
        pixels, desc = learned_matching.extract(session, image, 2048)
        # (-1, -1) is the centre of the top-left pixel: (0.5, 0.5) in COLMAP.
        np.testing.assert_allclose(pixels, [[0.5, 0.5], [32.0, 32.0]])
        np.testing.assert_array_equal(desc, descriptors[0, [0, 2]])
        self.assertEqual(session.feeds["image"].shape, (1, 3, 64, 64))
        self.assertEqual(int(session.feeds["max_keypoints"]), 2048)

    def test_matches_keep_only_scored_pairs_and_shift_to_pixel_centres(self):
        session = _Session([np.array([2, -1, 0]), np.array([0.5, 0.9, 0.05], np.float32)])
        kp = np.array([[0.5, 0.5], [1.5, 1.5], [2.5, 2.5]], np.float32)
        desc = np.zeros((3, 128), np.float32)
        pairs = learned_matching.match(session, kp, desc, (10, 8), kp, desc, (10, 8))
        np.testing.assert_array_equal(pairs, [[0, 2]])
        np.testing.assert_allclose(session.feeds["kpts0"][0, 0], [0.0, 0.0])
        np.testing.assert_allclose(session.feeds["image_size0"], [[10, 8]])

    def test_consecutive_rotations_follow_photo_names(self):
        def image(name, degrees):
            c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
            matrix = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
            pose = mock.Mock()
            pose.rotation.matrix.return_value = matrix
            return mock.Mock(name=name, cam_from_world=mock.Mock(return_value=pose))

        images = [image("02.jpg", 60), image("00.jpg", 0), image("01.jpg", 30)]
        for item, name in zip(images, ["02.jpg", "00.jpg", "01.jpg"]):
            item.name = name
        rec = mock.Mock(images={i: item for i, item in enumerate(images)})
        self.assertEqual(learned_matching.consecutive_rotations(rec), [30.0, 30.0])

    def test_refuses_weights_that_differ_from_the_pinned_digest(self):
        with TemporaryDirectory() as root:
            for name in learned_matching.WEIGHTS:
                Path(root, name).write_bytes(b"not the model")
            with self.assertRaisesRegex(SystemExit, "pinned SHA-256"):
                learned_matching.check_weights(Path(root))

    def test_refuses_to_write_into_an_existing_run(self):
        with TemporaryDirectory() as root:
            out = Path(root, "out")
            out.mkdir()
            (out / "keep.json").write_text("{}")
            with self.assertRaisesRegex(SystemExit, "refusing"):
                learned_matching.main(["--images", root, "--weights", root, "--out", str(out)])
            self.assertEqual((out / "keep.json").read_text(), "{}")


if __name__ == "__main__":
    unittest.main()
