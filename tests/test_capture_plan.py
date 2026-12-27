"""Adaptive capture plan: which photos to add after a run, and what added photos filled."""

import unittest
from base64 import b64encode
from importlib.util import find_spec
from io import BytesIO
from math import cos, radians, sin

from backend import capture_plan
from backend.capture_plan import FILLED, MAX_SHOTS, STEP, geometry, plan, progress, svg

needs_pillow = unittest.skipUnless(find_spec("PIL"), "install the engines profile")


def jpeg(index: int) -> str:
    """A small photo that differs for each index."""
    from PIL import Image

    image = Image.new("RGB", (16, 16))
    image.putpixel((index % 16, index // 16), (255, 255, 255))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=95)
    return b64encode(buffer.getvalue()).decode("ascii")


def camera(name: str, azimuth: float, elevation: float = 40.0, distance: float = 2.0, turn=0.0):
    """A camera on a sphere around the origin looking at it; ``turn`` rotates the whole frame."""
    a, e = radians(azimuth + turn), radians(elevation)
    center = [distance * cos(e) * cos(a), distance * cos(e) * sin(a), distance * sin(e)]
    return {"name": name, "center": center, "direction": [-v for v in center], "points": 500}


def receipt(
    azimuths, elevations=None, skip=(), status="succeeded", ident="a", ground=True, **kw
) -> dict:
    elevations = elevations or [40.0] * len(azimuths)
    cameras = [
        camera(f"{i:02d}.jpg", a, e, **kw)
        for i, (a, e) in enumerate(zip(azimuths, elevations, strict=True))
        if i not in skip
    ]
    return {
        "id": ident,
        "status": status,
        "photos": [{"name": f"{i:02d}.jpg"} for i in range(len(azimuths))],
        "metrics": {
            "cameras": cameras,
            "points": 1000,
            # The engine's table plane; z is up in these fixtures.
            **(
                {"ground": {"normal": [0, 0, 1], "point": [0, 0, 0], "inlier_share": 0.6}}
                if ground
                else {}
            ),
        },
    }


class Geometry(unittest.TestCase):
    def test_photo_one_is_zero_and_the_walk_is_positive_either_way_round(self):
        for direction in (1, -1):
            found = geometry(receipt([direction * a for a in (0, 30, 60, 90)], turn=0))
            self.assertEqual([p["azimuth"] for p in found["photos"]], [0.0, 30.0, 60.0, 90.0])
            self.assertTrue(all(abs(p["elevation"] - 40) < 0.5 for p in found["photos"]))

    def test_planned_position_is_where_the_shot_says(self):
        found = plan(receipt([0, 20, 40, 60, 80, 100]))
        shot = next(s for s in found["shots"] if s["kind"] == "extend")
        again = geometry(
            {
                "photos": [{"name": f"{i:02d}.jpg"} for i in range(7)],
                "metrics": {
                    "cameras": [camera(f"{i:02d}.jpg", a) for i, a in enumerate(range(0, 101, 20))]
                    + [
                        {
                            "name": "06.jpg",
                            "center": shot["position"],
                            "direction": [-v for v in shot["position"]],
                        }
                    ]
                },
            }
        )
        added = again["photos"][-1]
        self.assertAlmostEqual(added["azimuth"], shot["azimuth"], delta=1)
        self.assertAlmostEqual(added["elevation"], shot["elevation"], delta=1)


class Plan(unittest.TestCase):
    def test_full_ring_at_two_heights_is_complete(self):
        ring = int(360 / STEP)
        azimuths = [i * STEP for i in range(ring)] + [i * 40 + 5 for i in range(9)]
        elevations = [30.0] * ring + [60.0] * 9
        found = plan(receipt(azimuths, elevations))
        self.assertEqual(found["status"], "complete")
        self.assertEqual(found["shots"], [])
        self.assertLessEqual(found["largest_gap_degrees"], capture_plan.OPEN)

    def test_one_height_ring_asks_for_a_new_height(self):
        ring = int(360 / STEP)
        found = plan(receipt([i * STEP for i in range(ring)], [55.0] * ring))
        self.assertEqual(found["status"], "continue")
        kinds = {s["kind"] for s in found["shots"]}
        self.assertEqual(kinds, {"height"})
        self.assertTrue(all(s["elevation"] == capture_plan.LOW for s in found["shots"]))
        self.assertIn("Lower ring", found["shots"][0]["text"])
        low = plan(receipt([i * STEP for i in range(ring)], [15.0] * ring))
        self.assertTrue(all(s["elevation"] == capture_plan.HIGH for s in low["shots"]))

    def test_open_side_is_filled_between_the_named_photos(self):
        width = 6 * STEP  # one open side, every other gap is one step
        azimuths = [i * STEP for i in range(7)]
        azimuths += [6 * STEP + width + i * STEP for i in range(int((360 - 12 * STEP) / STEP))]
        elevations = [30.0] * 7 + [60.0] * (len(azimuths) - 7)
        found = plan(receipt(azimuths, elevations))
        fills = [s for s in found["shots"] if s["kind"] == "fill"]
        count = round(width / STEP) - 1
        self.assertEqual(len(fills), count)
        self.assertTrue(all(s["between"] == [6, 7] for s in fills))
        self.assertEqual(
            [round(s["azimuth"]) for s in fills],
            [round(6 * STEP + width * k / (count + 1)) for k in range(1, count + 1)],
        )
        self.assertIn("between photo 7 and photo 8", fills[0]["text"])
        self.assertEqual(found["shots"][0]["label"], "A")

    def test_one_sided_arc_walks_on_both_ways_and_caps_the_round(self):
        found = plan(receipt([0, 10, 20, 30, 40, 50, 60]))
        extends = [s for s in found["shots"] if s["kind"] == "extend"]
        self.assertEqual(extends[0]["beside"], 6)
        self.assertEqual(round(extends[0]["azimuth"]), 60 + STEP)
        self.assertEqual(extends[1]["beside"], 0)
        self.assertEqual(round(extends[1]["azimuth"]), 360 - STEP)
        self.assertEqual(len(found["shots"]), MAX_SHOTS)
        self.assertEqual(found["shots"][-1]["kind"], "height")  # one height shot is kept
        self.assertGreater(found["more"], 0)

    def test_photos_all_from_one_side_are_not_a_full_circle(self):
        for azimuths in ([0, 0, 0, 0], [0, 0.04, 0.02, 0.0], [0]):
            found = plan(receipt(azimuths, [30.0, 60.0, 45.0, 55.0][: len(azimuths)]))
            self.assertEqual(found["status"], "continue", azimuths)
            self.assertLess(found["span_degrees"] or 0, 1)
            self.assertTrue(found["shots"])

    def test_without_a_table_plane_up_comes_from_the_camera_ring(self):
        ring = int(360 / STEP)
        found = plan(receipt([i * STEP for i in range(ring)], [55.0] * ring, ground=False))
        self.assertEqual(found["geometry"]["up"], "cameras")
        self.assertTrue(all(abs(p["elevation"] - 55) < 0.5 for p in found["geometry"]["photos"]))
        self.assertEqual({s["kind"] for s in found["shots"]}, {"height"})
        # A short arc fixes no orbit plane, so no height advice without the table plane.
        short = plan(receipt([0, 5, 10, 15, 20, 25], ground=False))
        # A plane with cameras on both sides is not the table, so it is not used as "up".
        crossing = receipt([i * STEP for i in range(ring)], [55.0] * ring)
        crossing["metrics"]["ground"]["point"] = [0, 0, 1.0]
        self.assertEqual(geometry(crossing)["up"], "ground")
        crossing["metrics"]["cameras"][0]["center"][2] = 0.5
        self.assertEqual(geometry(crossing)["up"], "cameras")
        self.assertNotIn("height", {s["kind"] for s in short["shots"]})
        self.assertIn("height", {s["kind"] for s in plan(receipt([0, 5, 10, 15, 20, 25]))["shots"]})

    def test_a_full_session_asks_for_a_new_one(self):
        most = capture_plan.MAX_SESSION
        found = plan(receipt([i * 2 for i in range(most)]))
        self.assertEqual((found["status"], found["shots"]), ("full", []))
        nearly = plan(receipt([i * 2 for i in range(most - 4)]))
        self.assertEqual(len(nearly["shots"]), 4)

    def test_unlinked_and_weak_photos_come_first(self):
        data = receipt([i * 30 for i in range(12)], skip=(4,))
        data["metrics"]["cameras"][2]["points"] = 10
        found = plan(data)
        self.assertEqual(found["unlinked"], [4])
        self.assertEqual(found["weak"], [2])
        self.assertEqual([s["kind"] for s in found["shots"][:2]], ["retake", "retake"])
        self.assertIn("Photo 5 could not be linked", found["shots"][0]["text"])

    def test_failed_run_without_poses_asks_to_walk_around(self):
        found = plan(
            {"status": "failed", "photos": [{"name": "00.jpg"}], "reason": "no_registered_model"}
        )
        self.assertEqual(found["status"], "continue")
        self.assertEqual(found["shots"][0]["kind"], "extend")
        self.assertIsNone(plan({"status": "processing", "photos": [{"name": "00.jpg"}]}))

    def test_photos_from_one_spot_count_once_and_old_runs_have_no_plan(self):
        found = plan(receipt([0, 0.1, 20, 40]))
        self.assertEqual((found["distinct"], found["geometry"]["repeated"]), (3, [1]))
        old = receipt([0, 20, 40])
        del old["metrics"]["cameras"]
        self.assertIsNone(plan(old))

    def test_map_draws_every_photo_and_lettered_shot(self):
        found = plan(receipt([0, 10, 20, 30, 40, 50, 60]))
        drawn = svg(found)
        self.assertEqual(drawn.count('class="capture-map__photo"'), 7)
        self.assertEqual(drawn.count("capture-map__shot "), len(found["shots"]))
        self.assertIn(">A</text>", drawn)
        self.assertEqual(svg({"geometry": None}), "")


class SessionLimit(unittest.TestCase):
    @needs_pillow
    def test_a_grown_session_may_hold_more_photos_than_a_first_upload(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from backend.level_generation import MAX_IMAGES, prepare

        photos = [jpeg(i) for i in range(MAX_IMAGES + 6)]
        with TemporaryDirectory() as first, TemporaryDirectory() as grown:
            with self.assertRaisesRegex(ValueError, f"4–{MAX_IMAGES} JPEG"):
                prepare(photos, Path(first))
            self.assertEqual(len(prepare(photos, Path(grown), session=True)), MAX_IMAGES + 6)


class Ground(unittest.TestCase):
    def test_table_plane_is_found_among_food_points(self):
        import numpy as np

        rng = np.random.default_rng(3)
        table = np.c_[rng.uniform(-1, 1, (300, 2)), rng.normal(0, 0.002, 300)]
        food = np.c_[rng.uniform(-0.3, 0.3, (120, 2)), rng.uniform(0.05, 0.3, 120)]
        tilt = np.array([[1, 0, 0], [0, cos(0.4), -sin(0.4)], [0, sin(0.4), cos(0.4)]])
        found = capture_plan.ground_plane(np.r_[table, food] @ tilt.T)
        normal = np.array(found["normal"])
        self.assertGreater(abs(normal @ (tilt @ [0, 0, 1])), 0.999)
        self.assertAlmostEqual(found["inlier_share"], 300 / 420, delta=0.03)
        self.assertEqual(found, capture_plan.ground_plane(np.r_[table, food] @ tilt.T))
        self.assertIsNone(capture_plan.ground_plane(table[:10]))


class Progress(unittest.TestCase):
    def child(self, parent_azimuths, added, turn, mirror=False, skip_added=()):
        sign = -1 if mirror else 1
        azimuths = [sign * a for a in parent_azimuths + added]
        data = receipt(azimuths, ident="b", turn=turn)
        data["metrics"]["cameras"] = [
            c
            for c in data["metrics"]["cameras"]
            if int(c["name"][:2]) - len(parent_azimuths) not in skip_added
        ]
        data["metrics"]["points"] = 1500
        data["lineage"] = {"kind": "added", "run": "a", "earlier_photos": len(parent_azimuths)}
        return data

    def test_added_photos_fill_the_planned_shots_in_a_new_model_frame(self):
        start = [0, 10, 20, 30, 40, 50, 60]
        parent = receipt(start)
        targets = [round(s["azimuth"]) for s in plan(parent)["shots"] if s["kind"] == "extend"]
        for mirror in (False, True):
            found = progress(parent, self.child(start, targets[:3], turn=73, mirror=mirror))
            # Each run is oriented along its own walk, so a mirrored model maps without a mirror.
            self.assertTrue(found["alignment"]["reliable"])
            self.assertFalse(found["alignment"]["mirrored"])
            self.assertEqual(found["added"], 3)
            self.assertEqual(found["filled"], 3)
            self.assertEqual([s["filled_by"] for s in found["shots"][:3]], [7, 8, 9])
            self.assertGreater(found["after"]["span_degrees"], found["before"]["span_degrees"])

    def test_photo_off_target_or_unlinked_fills_nothing(self):
        start = [0, 10, 20, 30, 40, 50, 60]
        parent = receipt(start)
        target = plan(parent)["shots"][0]["azimuth"]
        far = progress(parent, self.child(start, [target + FILLED + 5], turn=10))
        self.assertIsNone(far["shots"][0]["filled_by"])
        lost = progress(parent, self.child(start, [target], turn=10, skip_added=(0,)))
        self.assertEqual((lost["added"], lost["added_linked"], lost["filled"]), (1, 0, 0))

    def test_weak_photo_neither_covers_a_side_nor_fills_a_shot(self):
        start = [0, 10, 20, 30, 40, 50, 60]
        parent = receipt(start)
        target = plan(parent)["shots"][0]["azimuth"]
        child = self.child(start, [target], turn=0)
        child["metrics"]["cameras"][-1]["points"] = 20  # linked, but weakly
        found = progress(parent, child)
        self.assertEqual((found["added_linked"], found["added_weak"], found["filled"]), (1, 1, 0))
        after = plan(child)
        self.assertEqual(after["weak"], [7])
        self.assertEqual(after["span_degrees"], 60)
        self.assertIn("capture-map__photo--weak", svg(after))

    def test_only_added_runs_of_that_parent_have_progress(self):
        parent = receipt([0, 10, 20, 30, 40, 50, 60])
        other = self.child([0, 10, 20, 30, 40, 50, 60], [80], turn=0)
        other["lineage"]["run"] = "z"
        self.assertIsNone(progress(parent, other))
        self.assertIsNone(progress(parent, receipt([0, 10, 20], ident="c")))


if __name__ == "__main__":
    unittest.main()
