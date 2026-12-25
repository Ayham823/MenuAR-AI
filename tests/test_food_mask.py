"""Training-free food masks and their scores."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

if not all(find_spec(name) for name in ("numpy", "PIL")):
    raise unittest.SkipTest("install the engines profile")

import numpy as np
from PIL import Image, ImageDraw

from ai import food_mask
from scripts import food_mask_score


def plated(width=640, height=360, colour=(110, 60, 30)):
    """Dark table, white plate, one food item: the layout of the Nutrition5k benchmarks."""
    image = Image.new("RGB", (width, height), (45, 40, 38))
    draw = ImageDraw.Draw(image)
    plate = (80, 30, 560, 330)
    food = (200, 110, 430, 250)
    draw.rounded_rectangle(plate, radius=40, fill=(235, 233, 225))
    draw.ellipse(food, fill=colour)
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
        masks = food_mask.segment(image, "hsv-edge-hull-v1")
        self.assertEqual(masks.food.shape, food.shape)
        self.assertGreater(iou(masks.food, food), 0.9)
        self.assertGreater(iou(masks.plate, plate), 0.9)
        self.assertFalse((masks.food & ~plate).any())
        self.assertTrue((masks.plate >= masks.food).all())

    def test_plate_contrast_handles_food_of_any_colour(self):
        for colour in ((110, 60, 30), (60, 120, 40), (90, 30, 60)):
            image, food, plate = plated(colour=colour)
            masks = food_mask.segment(image, "plate-contrast-v1")
            self.assertGreater(iou(masks.food, food), 0.9, colour)
            self.assertGreater(iou(masks.plate, plate), 0.9, colour)
        green, food, _ = plated(colour=(60, 120, 40))
        self.assertLess(iou(food_mask.segment(green, "hsv-edge-hull-v1").food, food), 0.1)

    def test_unknown_method_is_refused(self):
        with self.assertRaises(ValueError):
            food_mask.segment(plated()[0], "unknown")

    def test_components_match_breadth_first_labelling(self):
        rng = np.random.default_rng(7)
        mask = rng.random((60, 90)) < 0.55
        labels, sizes = food_mask._components(mask)
        self.assertTrue(((labels > 0) == mask).all())
        for label in range(1, len(sizes)):
            ys, xs = np.nonzero(labels == label)
            seen, stack = {(ys[0], xs[0])}, [(ys[0], xs[0])]
            while stack:
                y, x = stack.pop()
                for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    inside = 0 <= yy < 60 and 0 <= xx < 90
                    if inside and mask[yy, xx] and (yy, xx) not in seen:
                        seen.add((yy, xx))
                        stack.append((yy, xx))
            self.assertEqual(len(seen), sizes[label])

    def test_is_deterministic_and_saves_colmap_masks(self):
        image, _, _ = plated()
        first, second = (food_mask.segment(image, "hsv-edge-hull-v1") for _ in range(2))
        self.assertTrue((first.food == second.food).all())
        with TemporaryDirectory() as folder:
            path = Path(folder) / "00.jpg.png"
            food_mask.save_png(first.food, path)
            saved = np.asarray(Image.open(path))
        self.assertEqual(set(np.unique(saved)), {0, 255})


@unittest.skipUnless(find_spec("cv2"), "needs the engines group")
class FoodCut(unittest.TestCase):
    def test_finds_food_without_a_white_plate(self):
        for table, plate in (((150, 40, 170), None), ((225, 222, 215), (120, 100, 85))):
            image = Image.new("RGB", (640, 360), table)
            draw = ImageDraw.Draw(image)
            if plate:
                draw.ellipse((120, 40, 520, 330), fill=plate)
            draw.ellipse((230, 110, 420, 250), fill=(190, 120, 50))
            truth = Image.new("L", image.size)
            ImageDraw.Draw(truth).ellipse((230, 110, 420, 250), fill=255)
            food = food_mask.segment(image, "box-cut-v3").food
            self.assertGreater(iou(food, np.asarray(truth) > 127), 0.9, table)

    def test_same_photo_gives_the_same_mask(self):
        image, _, _ = plated()
        first, second = (food_mask.segment(image, "box-cut-v3").food for _ in range(2))
        self.assertTrue((first == second).all())

    def test_plain_photo_gives_an_empty_mask(self):
        mask = food_mask.segment(Image.new("RGB", (320, 240), (90, 90, 90)), "box-cut-v3")
        self.assertFalse(mask.food.any())

    def test_photos_of_one_dish_overrule_a_wrong_first_choice(self):
        from ai.food_cut import agree

        left, right = np.zeros((10, 20), np.uint8), np.zeros((10, 20), np.uint8)
        left[:, :10], right[:, 10:] = 1, 1
        points = np.array([[0.2, 0.5], [0.3, 0.5], [0.7, 0.5], [0.8, 0.5]])
        tracks = {n: (np.arange(4), points) for n in "abcd"}
        options = {n: [(5.0, left), (4.5, right)] for n in "abc"}
        options["d"] = [(5.0, right), (4.5, left)]
        chosen, votes = agree(options, tracks)
        self.assertEqual(chosen, {"a": 0, "b": 0, "c": 0, "d": 1})
        self.assertEqual(votes, {0: 1.0, 1: 1.0, 2: 0.0, 3: 0.0})


class Scores(unittest.TestCase):
    def test_each_kind_of_reference_is_scored_on_its_own(self):
        mask = np.zeros((40, 60), bool)
        mask[10:30, 10:30] = True
        square = [[10, 10], [29, 10], [29, 29], [10, 29]]
        item = {"box": [10, 10, 50, 30], "polygons": [square]}
        scores = food_mask_score.compare(mask, item, Path("."))
        self.assertEqual((scores["box"], scores["outline"]), (0.5, 1.0))
        empty = food_mask_score.compare(np.zeros_like(mask), item, Path("."))
        self.assertEqual((empty["box"], empty["outline"]), (0.0, 0.0))

    def test_runs_a_split_and_never_overwrites(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            plated()[0].save(folder / "a.png")
            item = {"id": "a", "photo": "a.png", "split": "check", "group": "g"}
            item["box"] = [200, 110, 431, 251]
            (folder / "m.json").write_text(json.dumps([item, item | {"split": "tune"}]), "utf-8")
            command = ["run", str(folder / "m.json"), str(folder / "out.json"), "--split", "check"]
            command += ["--method", "hsv-edge-hull-v1"]
            self.assertEqual(food_mask_score.main(command), 0)
            result = json.loads((folder / "out.json").read_text("utf-8"))
            with self.assertRaises(SystemExit):
                food_mask_score.main(command)
        self.assertEqual(len(result["photos"]), 1)
        summary = food_mask_score.summarise([result])
        self.assertEqual([r["good"] for r in summary], [1, 1])


@unittest.skipUnless(find_spec("cv2"), "needs the engines group")
class Tuning(unittest.TestCase):
    def test_refuses_a_tune_photo_without_a_commercial_licence(self):
        from scripts.food_mask_tune import tune_photos

        with TemporaryDirectory() as folder:
            path = Path(folder) / "m.json"
            for licence in ("CC BY-NC 4.0", None):
                item = {"id": "a", "split": "tune", "licence": licence}
                other = {"id": "b", "split": "tune", "licence": "CC BY 4.0"}
                path.write_text(json.dumps([other, item]), "utf-8")
                with self.assertRaisesRegex(SystemExit, "'a'"):
                    tune_photos(path)
            path.write_text(json.dumps([other, item | {"split": "score-only"}]), "utf-8")
            self.assertEqual([i["id"] for i in tune_photos(path)], ["b"])

    def test_every_dish_counts_the_same(self):
        from scripts.food_mask_tune import by_dish

        self.assertEqual(by_dish([("a", 1.0), ("a", 1.0), ("a", 1.0), ("b", 0.0)]), 0.5)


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
