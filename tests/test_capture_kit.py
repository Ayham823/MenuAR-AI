"""Measurement sheet, session check and phone calibration on synthetic photos with known truth."""

import importlib.util
import json
import re
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HAS_ENGINES = all(importlib.util.find_spec(name) for name in ("cv2", "PIL"))
KIT = Path(__file__).resolve().parent.parent / "capture" / "kit"


def filled(**change):
    data = {
        "schema": "menuar.capture-measurements.v1",
        "photographer": "A",
        "measurer": "B",
        "print_mm": {
            "left_width": 195,
            "left_height": 282,
            "right_width": 195,
            "right_height": 282,
        },
        "plate_mm": {"diameter": 200, "surface_height": 12},
        "food_mm": {
            "length": [110, 111, 110],
            "width": [104, 105, 104],
            "height": [70, 71, 70],
            "height_before": 71,
        },
        "rights": {"owner": "A", "private_research": True, "publication": False},
    }
    return data | change


class LayoutTest(unittest.TestCase):
    def test_markers_fit_the_pages_and_leave_the_plate_free(self):
        from capture import sheet

        self.assertEqual(sorted(sheet.CENTRES), list(range(1, 50)))
        half = sheet.MARKER_MM / 2
        for marker, (x, y) in sheet.CENTRES.items():
            self.assertGreaterEqual(abs(x) - half, 7.5)  # printer margin at the page join
            self.assertLessEqual(abs(x) + half, sheet.WIDTH / 2 - 7.5)
            self.assertLessEqual(abs(y) + half, sheet.HEIGHT / 2 - 7.5)
            if marker != sheet.CENTRE_ID:
                nearest = np.linalg.norm(sheet.corners(marker), axis=1).min()
                self.assertGreater(nearest, sheet.PLATE_MM / 2)
        left = np.concatenate([sheet.corners(m) for m, c in sheet.CENTRES.items() if c[0] < 0])
        self.assertEqual(
            np.ptp(left, axis=0).round(6).tolist(), [sheet.PRINT_WIDTH_MM, sheet.PRINT_HEIGHT_MM]
        )

    def test_numbers_and_directions_agree(self):
        from capture import sheet

        for number in range(1, 13):
            self.assertEqual(sheet.nearest_station(sheet.station_azimuth(number) + 14), number)

    def test_form_fields_are_the_ones_the_check_reads(self):
        text = (KIT / "form.html").read_text("utf-8")
        names = set(re.findall(r'(?:name|data-[ntb])="([a-z_.0-9]+)"', text))

        def leaves(value, path=""):
            if isinstance(value, dict):
                for key, inner in value.items():
                    yield from leaves(inner, f"{path}{key}.")
            elif isinstance(value, list):
                for i in range(len(value)):
                    yield f"{path}{i}"
            else:
                yield path[:-1]

        wanted = set(leaves({k: v for k, v in filled().items() if k != "schema"}))
        self.assertLessEqual(wanted, names)
        self.assertIn("menuar.capture-measurements.v1", text)


class MeasurementTest(unittest.TestCase):
    def problems(self, **change):
        from capture import session

        return session.check_measurements(filled(**change))["problems"]

    def test_complete_form_and_each_failure(self):
        from capture import session

        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems(measurer=" a "), ["same_person"])
        self.assertEqual(self.problems(rights={"owner": "A"}), ["rights"])
        food = filled()["food_mm"]
        self.assertEqual(self.problems(food_mm=food | {"width": [104, None]}), ["width_readings"])
        self.assertEqual(self.problems(food_mm=food | {"width": [104, 109, 104]}), ["width_spread"])
        self.assertEqual(self.problems(food_mm=food | {"height_before": 80}), ["food_changed"])
        self.assertEqual(self.problems(plate_mm={"diameter": 200}), ["plate"])
        self.assertEqual(session.check_measurements(None)["problems"], ["missing"])

    def test_missing_or_wrong_ruler_readings_make_the_form_incomplete(self):
        from capture import session

        printed = filled()["print_mm"]
        for wrong, problem in (
            ({}, "print_not_measured"),
            (printed | {"right_width": None}, "print_not_measured"),
            (printed | {"left_width": 19.5}, "print_reading_wrong"),
        ):
            result = session.check_measurements(filled(print_mm=wrong))
            self.assertEqual((result["complete"], result["problems"]), (False, [problem]))
            self.assertIn(problem, session.MEASURE)

    def test_centimetres_are_reported(self):
        food = filled()["food_mm"] | {"length": [11, 11.1, 11]}
        self.assertEqual(self.problems(food_mm=food), ["centimetres"])
        plate = {"diameter": 20, "surface_height": 12}
        self.assertEqual(self.problems(plate_mm=plate), ["centimetres"])

    def test_a_gap_between_two_photographed_numbers_is_named(self):
        from capture import session, sheet

        angles = [sheet.station_azimuth(k) for k in range(1, 13)]
        angles[1] -= 12
        angles[2] += 12
        gap, ends = session._largest_gap(angles)
        self.assertEqual((round(gap), ends), (54, [2, 3]))
        part = {"missing_stations": [], "gap_between": ends}
        report = {"rounds": {"low": part}, "photo_problems": ["round_low"]}
        self.assertIn("بين الرقمين 2 و3", session._round_line("low", report))

    def test_print_size(self):
        from capture import session

        self.assertEqual(session.print_scale(None)[1], ["print_not_measured"])
        printed = {k: v * 0.97 for k, v in filled()["print_mm"].items()}
        scale, notes = session.print_scale(filled(print_mm=printed))
        self.assertAlmostEqual(scale.right[1], 0.97)
        self.assertEqual(notes, ["print_resized"])
        wrong = filled()["print_mm"] | {"left_width": 19.5}
        self.assertEqual(session.print_scale({"print_mm": wrong})[1], ["print_reading_wrong"])


@unittest.skipUnless(HAS_ENGINES, "needs the engines dependency group")
class SheetPhotoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from capture import sheet
        from tests import capture_scene as scene

        cls.scene, cls.sheet = scene, sheet
        cls.camera, cls.page, cls.truth, cls.images = scene.dish_photos()
        cls.seen = {name: sheet.detect(image) for name, image in cls.images.items()}

    def test_camera_poses_and_join_without_calibration(self):
        solved = self.sheet.solve(self.seen, self.camera.size)
        self.assertEqual(len(solved.poses), 24)
        self.assertLess(abs(solved.camera.K[0, 0] / self.camera.K[0, 0] - 1), 0.005)
        for name, pose in solved.poses.items():
            R, t = self.truth[name]
            self.assertLess(np.linalg.norm(pose.centre + R.T @ t), 1.5)  # mm at about 500 mm
        for got, want in zip(solved.join, self.scene.JOIN, strict=True):
            self.assertLess(abs(got - want), 0.25)

    def test_plate_hides_the_centre_and_bare_sheet_shows_it(self):
        self.assertFalse(any(self.sheet.CENTRE_ID in f for f in self.seen.values()))
        R, t = self.truth["1-01.jpg"]
        bare = self.scene.photo(self.page, self.camera, R, t, food=0)
        self.assertIn(self.sheet.CENTRE_ID, self.sheet.detect(bare))

    def test_marker_in_the_wrong_place_is_dropped(self):
        image = self.images["1-01.jpg"].copy()
        a, b = (self.seen["1-01.jpg"][m] for m in (3, 9))
        x, y = a.min(axis=0).astype(int) - 8
        u, v = b.min(axis=0).astype(int) - 8
        size = (np.ptp(a, axis=0).max() + 16).astype(int)
        image[v : v + size, u : u + size] = image[y : y + size, x : x + size]
        image[y : y + size, x : x + size] = 245
        found = self.sheet.detect(image)
        self.assertNotIn(3, found)
        self.assertGreater(len(found), 20)

    def test_printed_drawing_is_the_sheet_the_check_expects(self):
        from scripts import capture_kit

        px, drawing = 8, capture_kit.sheet_svg(0, self.sheet.WIDTH)
        page = np.full((int(self.sheet.HEIGHT * px), int(self.sheet.WIDTH * px)), 255, np.uint8)

        def fill(x, y, side, tone):
            a, b, c, d = (round(float(v) * px) for v in (x, x + side, y, y + side))
            page[c:d, a:b] = tone

        number = r"([\d.]+)"
        squares = re.findall(f'<rect x="{number}" y="{number}" width="{number}"', drawing)
        for square in squares:
            fill(*map(float, square), 0)
        for cell in re.findall(f"M{number} {number}h{number}v{number}h-", drawing):
            fill(*map(float, cell[:3]), 255)
        found = self.sheet.detect(page)
        self.assertEqual((len(squares), sorted(found)), (49, list(range(1, 50))))
        for marker, quad in found.items():
            sheet_mm = np.column_stack(
                [quad[:, 0] / px - self.sheet.WIDTH / 2, self.sheet.HEIGHT / 2 - quad[:, 1] / px]
            )
            self.assertLess(np.abs(sheet_mm - self.sheet.corners(marker)).max(), 0.2)

    def test_surface_engine_reads_real_size_from_the_same_sheet(self):
        from ai.surface import View, scale_from_marker

        camera, page = self.scene.camera(k1=0, k2=0), self.scene.texture()
        views = []
        for azimuth in (250, 280, 310):
            R, t = self.scene.look(azimuth, 40, 480)
            image = self.scene.photo(page, camera, R, t)
            views.append(View(str(azimuth), np.dstack([image] * 3), camera.K, R, t / 100))
        scale = scale_from_marker(views, self.sheet.MARKER_MM)
        self.assertLess(abs(scale["metres_per_unit"] / 0.1 - 1), 0.01)  # one unit is 100 mm

    def test_blur_is_measured_in_every_direction(self):
        import cv2

        name = "0-02.jpg"
        sharp = self.sheet.edge_quality(self.images[name], self.seen[name])["blur_px"]
        for kernel in (np.ones((1, 9)) / 9, np.ones((9, 1)) / 9):
            image = cv2.filter2D(self.images[name], -1, kernel)
            found = self.sheet.detect(image)
            self.assertGreater(self.sheet.edge_quality(image, found)["blur_px"], sharp + 1.0)


@unittest.skipUnless(HAS_ENGINES, "needs the engines dependency group")
class BentSheetTest(unittest.TestCase):
    """Exact marker positions of a sheet whose left and right edges are lifted from the table."""

    def misfits(self, lift_mm):
        from capture import session, sheet
        from tests import capture_scene as scene

        camera, noise, seen = scene.camera(), np.random.default_rng(0), {}
        for ring, number, R, t in scene.orbit(jitter=5):
            found = {}
            for marker in range(1, 49):
                xy = sheet.corners(marker)
                points = np.column_stack([xy, lift_mm * np.abs(xy[:, 0] / 210) ** 4])
                pixels = sheet.project(camera, sheet.Pose(R, t, 0, 0), points)
                if (pixels > 0).all() and (pixels < camera.size).all():
                    found[marker] = pixels + noise.normal(0, 0.25, (4, 2))
            seen[f"{ring}-{number}"] = found
        solved = session._solve(seen, camera.size, None, None)
        limit = session.LIMITS["max_rms_mm"]
        return [session._misfit_mm(p, solved.camera) > limit for p in solved.poses.values()]

    def test_flat_sheet_passes_and_lifted_edges_are_reported(self):
        self.assertFalse(any(self.misfits(0)))
        self.assertTrue(all(self.misfits(6)))


@unittest.skipUnless(HAS_ENGINES, "needs the engines dependency group")
class SessionTest(unittest.TestCase):
    """Whole folders through the command line, with small photos and a lowered size limit."""

    @classmethod
    def setUpClass(cls):
        from capture import session
        from tests import capture_scene as scene

        cls.scene, cls.session = scene, session
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.camera, page, _, images = scene.dish_photos()
        cls.good = cls.root / "good"
        cls.good.mkdir()
        for name, image in images.items():
            cls.save(cls.good / name, image)
        cls.box = cls.root / "box"
        cls.box.mkdir()
        for ring, number, R, t in scene.orbit(range(0, 12, 2), jitter=6):
            image = scene.photo(page, cls.camera, R, t, food=0, box=(50.0, 63.0), seed=number)
            cls.save(cls.box / f"{ring}-{number:02}.jpg", image)

    @staticmethod
    def save(path, gray, exif=True, focal=5.7):
        from PIL import Image

        meta = Image.Exif()
        if exif:
            meta[0x0110] = "Test phone"
            meta.get_ifd(0x8769)[0x920A] = focal
        Image.fromarray(gray).convert("RGB").save(path, quality=95, exif=meta)

    def run_kit(self, *argv):
        from unittest.mock import patch

        from scripts import capture_kit

        out = StringIO()
        limits = patch.dict(self.session.LIMITS, min_long_side_px=1500, max_blur_mm=1.2)
        with limits, redirect_stdout(out):
            code = capture_kit.main([str(a) for a in argv])
        return code, out.getvalue()

    def test_good_session_passes_and_bad_photos_are_named(self):
        import cv2

        (self.good / "measurements.json").write_text(json.dumps(filled()), "utf-8")
        out = self.root / "report-good"
        code, text = self.run_kit("check", self.good, out)  # finds the form beside the photos
        report = json.loads((out / "report.json").read_text("utf-8"))
        reasons = {n: r["reasons"] for n, r in report["photos"].items() if r["reasons"]}
        self.assertEqual((code, reasons), (0, {}), text)
        self.assertEqual(report["rounds"]["low"]["missing_stations"], [])
        self.assertTrue(report["geometry"]["scale_verified"])
        self.assertIn('dir="rtl"', (out / "report.html").read_text("utf-8"))

        bad = self.root / "bad"
        bad.mkdir()
        for path in self.good.glob("*.jpg"):
            if path.name not in ("1-05.jpg", "1-06.jpg"):
                (bad / path.name).write_bytes(path.read_bytes())
        (bad / "copy.jpg").write_bytes((bad / "0-01.jpg").read_bytes())
        (bad / "phone.heic").write_bytes(b"x")
        (bad / "broken.jpg").write_bytes(b"x")
        (bad / "empty.jpg").write_bytes(b"")
        gray = cv2.imread(str(bad / "0-02.jpg"), 0)
        self.save(bad / "0-02.jpg", cv2.GaussianBlur(gray, (0, 0), 3.0))
        gray = cv2.imread(str(bad / "0-03.jpg"), 0)
        self.save(bad / "0-03.jpg", gray, exif=False)
        gray = cv2.imread(str(bad / "0-04.jpg"), 0)
        self.save(bad / "0-04.jpg", (gray * 0.3).astype(np.uint8))
        gray = cv2.imread(str(bad / "0-07.jpg"), 0)
        self.save(bad / "0-07.jpg", np.clip(gray * 2.0, 0, 255).astype(np.uint8))
        self.save(bad / "lens.jpg", cv2.imread(str(bad / "0-05.jpg"), 0), focal=2.2)
        self.save(bad / "nothing.jpg", np.full((1200, 1600), 128, np.uint8))
        page = self.scene.texture(self.scene.JOIN)
        close = self.scene.photo(page, self.camera, *self.scene.look(265, 60, 260))
        self.save(bad / "close.jpg", close)
        bare = self.scene.photo(page, self.camera, *self.scene.look(265, 60, 500), food=0)
        self.save(bad / "bare.jpg", bare)
        out = self.root / "report-bad"
        code, text = self.run_kit("check", bad, out)
        report = json.loads((out / "report.json").read_text("utf-8"))
        why = {n: r["reasons"] for n, r in report["photos"].items()}
        self.assertEqual(code, 2)
        self.assertEqual(why["copy.jpg"], ["duplicate"])
        self.assertEqual(why["phone.heic"], ["heic"])
        self.assertEqual(why["broken.jpg"], ["unreadable"])
        self.assertEqual(why["empty.jpg"], ["unreadable"])
        self.assertEqual(why["0-02.jpg"], ["blurred"])
        self.assertEqual(why["0-03.jpg"], ["not_original"])
        self.assertEqual(why["0-04.jpg"], ["dark"])
        self.assertEqual(why["0-07.jpg"], ["burnt"])
        self.assertEqual(why["lens.jpg"], ["other_lens"])
        self.assertEqual(why["nothing.jpg"], ["sheet_not_seen"])
        self.assertEqual(why["close.jpg"], ["cut_off"])
        self.assertIn("no_plate", why["bare.jpg"])
        self.assertEqual(report["rounds"]["high"]["missing_stations"], [5, 6])
        self.assertIn("round_high", report["photo_problems"])
        self.assertFalse(report["geometry"]["scale_verified"])
        self.assertIn("5، 6", text)

    def test_calibration_measures_the_known_box_and_refuses_a_wrong_one(self):
        out = self.root / "phone.json"
        code, text = self.run_kit("calibrate", self.box, out, "--side", 50, "--height", 63)
        self.assertEqual(code, 0, text)
        result = json.loads(out.read_text("utf-8"))
        self.assertEqual(result["object"]["photos"], 6)
        self.assertFalse(result["print_measured"])
        code, _ = self.run_kit(
            "calibrate", self.box, self.root / "wrong.json", "--side", 50, "--height", 64.5
        )
        self.assertEqual(code, 2)
        with self.assertRaises(SystemExit):
            self.run_kit("calibrate", self.box, out, "--side", 50, "--height", 63)
        report = self.root / "report-calibrated"
        self.run_kit("check", self.good, report, "--calibration", out)
        data = json.loads((report / "report.json").read_text("utf-8"))
        self.assertEqual(data["geometry"]["camera_source"], "calibration file")
        failed = json.loads((self.root / "wrong.json").read_text("utf-8"))
        self.assertFalse(failed["passed"])
        key = tuple(result["lens"])
        for refused in (
            failed,
            {"schema": result["schema"], "passed": False, "reason": "needs 12 photos"},
            {k: v for k, v in result.items() if k != "camera"},
            {k: v for k, v in result.items() if k != "lens"},
            result | {"lens": [*key[:2], "Other phone", *key[3:]]},
            result | {"lens": [*key[:3], 2.2, *key[4:]]},
        ):
            with self.assertRaises(SystemExit):
                self.session._calibrated_camera(refused, key)
        file = self.root / "wrong.json"
        with self.assertRaises(SystemExit):
            self.run_kit("check", self.good, self.root / "refused", "--calibration", file)


if __name__ == "__main__":
    unittest.main()
