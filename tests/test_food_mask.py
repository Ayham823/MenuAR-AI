"""Training-free food masks and the v2 food-mask generation recipe."""

import base64
import json
import subprocess
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from ai import food_mask
from backend.level_generation import LEVEL, LEVEL_V2, RECIPES, Generation, prepare


def plated(width=640, height=360):
    """Dark table, white plate, brown food: the layout of the bread benchmark."""
    image = Image.new("RGB", (width, height), (45, 40, 38))
    draw = ImageDraw.Draw(image)
    plate = (80, 30, 560, 330)
    food = (200, 110, 430, 250)
    draw.rounded_rectangle(plate, radius=40, fill=(235, 233, 225))
    draw.ellipse(food, fill=(110, 60, 30))
    truth_food = np.zeros((height, width), bool)
    truth_plate = np.zeros((height, width), bool)
    canvas = Image.new("L", (width, height))
    ImageDraw.Draw(canvas).ellipse(food, fill=255)
    truth_food = np.asarray(canvas) > 127
    canvas = Image.new("L", (width, height))
    ImageDraw.Draw(canvas).rounded_rectangle(plate, radius=40, fill=255)
    truth_plate = np.asarray(canvas) > 127
    return image, truth_food, truth_plate


def iou(a, b):
    return (a & b).sum() / (a | b).sum()


class FoodMask(unittest.TestCase):
    def test_separates_food_plate_and_table(self):
        image, food, plate = plated()
        masks = food_mask.segment(image)
        self.assertEqual(masks.food.shape, food.shape)
        self.assertGreater(iou(masks.food, food), 0.9)
        self.assertGreater(iou(masks.plate, plate), 0.9)
        self.assertFalse((masks.food & ~plate).any())
        self.assertTrue((masks.plate >= masks.food).all())

    def test_is_deterministic_and_saves_colmap_masks(self):
        image, _, _ = plated()
        first, second = food_mask.segment(image), food_mask.segment(image)
        self.assertTrue((first.food == second.food).all())
        with TemporaryDirectory() as folder:
            path = Path(folder) / "00.jpg.png"
            food_mask.save_png(first.food, path)
            saved = np.asarray(Image.open(path))
        self.assertEqual(set(np.unique(saved)), {0, 255})


class FoodMaskRecipe(unittest.TestCase):
    def test_versions_keep_separate_immutable_roots(self):
        self.assertEqual(RECIPES[LEVEL]["mask"], None)
        with TemporaryDirectory() as folder:
            v1, v2 = Generation(Path(folder)), Generation(Path(folder), LEVEL_V2)
            self.assertNotEqual(v1.root, v2.root)
            self.assertIs(v1.lock, v2.lock)
            with self.assertRaises(ValueError):
                Generation(Path(folder), "unknown")

    def test_v2_writes_both_masks_before_the_engine(self):
        image, _, _ = plated()
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=95)
        photos = [base64.b64encode(buffer.getvalue() + bytes([n])).decode() for n in range(4)]
        calls = []

        def engine(command, **kwargs):
            calls.append(command)
            output = Path(command[5])
            output.mkdir()
            (output / "summary.json").write_text(
                json.dumps({"engine": {}, "options": {}, "models": []}), "utf-8"
            )
            return subprocess.CompletedProcess(command, 2)

        with TemporaryDirectory() as folder:
            store = Generation(Path(folder), LEVEL_V2)
            with patch("backend.level_generation.subprocess.run", side_effect=engine):
                run_id = store.submit(photos)
                with store.lock:
                    pass
            receipt = store.read(run_id)
            masks = sorted((store.directory(run_id) / "mask" / "food").glob("*.png"))
            plates = list((store.directory(run_id) / "mask" / "plate").glob("*.png"))
        self.assertEqual(receipt["level"], LEVEL_V2)
        self.assertEqual(receipt["status"], "failed")
        self.assertEqual(receipt["reason"], "no_registered_model")
        self.assertEqual(receipt["mask"]["method"], food_mask.METHOD)
        self.assertEqual(len(receipt["mask"]["images"]), 4)
        self.assertEqual([m.name for m in masks], [f"{n:02d}.jpg.png" for n in range(4)])
        self.assertEqual(len(plates), 4)
        self.assertEqual(receipt["mask"]["variant"], "food_post")
        self.assertNotIn("--mask-dir", calls[0])
        self.assertEqual(calls[0][calls[0].index("--threads") + 1], "1")

    def test_every_runnable_version_has_a_recipe(self):
        from frontend import versions

        self.assertEqual({v.ident for v in versions.VERSIONS}, set(RECIPES))
        self.assertEqual(versions.get(LEVEL_V2).baseline, LEVEL)

    def test_prepare_is_shared_by_both_versions(self):
        image, _, _ = plated()
        buffer = BytesIO()
        image.save(buffer, format="JPEG")
        photos = [base64.b64encode(buffer.getvalue() + bytes([n])).decode() for n in range(4)]
        with TemporaryDirectory() as folder:
            first, second = Path(folder) / "a", Path(folder) / "b"
            first.mkdir()
            second.mkdir()
            self.assertEqual(prepare(photos, first), prepare(photos, second))


class ComparisonMetrics(unittest.TestCase):
    def test_coverage_counts_food_cells_with_detections(self):
        from scripts.food_mask_compare import CELL, coverage, rasterize

        food = rasterize([[[0, 0], [4 * CELL, 0], [4 * CELL, 2 * CELL], [0, 2 * CELL]]], (320, 160))
        self.assertEqual(coverage([], food), 0)
        half = [(x * CELL + 5, y * CELL + 5) for x in range(2) for y in range(2)]
        self.assertAlmostEqual(coverage(half, food), 0.5)
        self.assertAlmostEqual(coverage(half + [(300, 150)], food), 0.5)


if __name__ == "__main__":
    unittest.main()
