"""The benchmark's fairness rules, checked on an authored ball without any engine."""

import json
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from ai import view_benchmark as vb

ROOT = Path(__file__).resolve().parents[1]


class Ball:
    """Points on a unit ball seen by cameras on a dome. It records which photos were opened."""

    sensor = "photo"

    def __init__(self, step_deg=None, broken=(), hidden=0.0, sensor="photo"):
        self.name, self.step_deg, self.broken, self.sensor = "ball", step_deg, broken, sensor
        self.sites = np.concatenate(
            [3 * self.ring(e, 24) + [0, 0, 0] for e in (20, 45, 70)]
        )  # fmt: skip
        self.names = [f"p{i:03d}" for i in range(len(self.sites))]
        self.files = [Path(n) for n in self.names]
        rng = np.random.default_rng(1)
        self.surface = vb.unit(rng.normal(size=(400, 3)))
        self.view = self.surface @ vb.unit(self.sites).T > 0.5
        self.hidden, self.opened = hidden, []

    @staticmethod
    def ring(elevation, count):
        a, e = 2 * np.pi * np.arange(count) / count, np.radians(elevation)
        return np.c_[np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.full(count, np.sin(e))]

    def plan(self, start, count):
        return np.roll(self.ring(45, count + 1), -1, axis=0)[:count]

    def evidence(self, taken):
        self.opened.append(taken)
        seen = self.view[:, list(taken)]
        # ``hidden`` changes what every photo not yet taken would show.
        rest = np.setdiff1d(np.arange(len(self.sites)), taken)
        self.view[:, rest] ^= np.random.default_rng(2).random((400, len(rest))) < self.hidden
        known = seen.sum(axis=1) >= (1 if self.sensor == "depth" else 2)
        linked = np.array([i not in self.broken for i in taken])
        return vb.Evidence(self.surface[known], seen[known], linked)


START = (24, 25)


class FairnessTest(unittest.TestCase):
    def test_same_start_same_count_and_repeatable(self):
        for sensor in ("photo", "depth"):
            for method in vb.METHODS:
                with self.subTest(method=method, sensor=sensor):
                    first = vb.run(Ball(sensor=sensor), method, START, 9, 3)
                    again = vb.run(Ball(sensor=sensor), method, START, 9, 3)
                    self.assertEqual(vb.digest(first), vb.digest(again))
                    self.assertEqual(first["taken"][:2], list(START))
                    self.assertEqual(len(set(first["taken"])), 9)

    def test_only_taken_photos_are_opened_or_handed_to_a_method(self):
        states = []

        def spy(state):
            states.append(state)
            return vb.coverage(state)

        scene = Ball()
        with mock.patch.dict(vb.METHODS, {"spy": spy}):
            path = vb.run(scene, "spy", START, 6)
        for k, state in enumerate(states):
            self.assertEqual(tuple(path["taken"][: k + 2]), state.taken)
            self.assertEqual(set(state.files), set(state.taken))
            self.assertEqual(state.seen.shape[1], len(state.taken))
        self.assertEqual(scene.opened, [tuple(path["taken"][:n]) for n in range(2, 7)])

    def test_a_choice_does_not_depend_on_what_untaken_photos_show(self):
        for method in vb.METHODS:
            with self.subTest(method=method):
                plain, changed = Ball(), Ball(hidden=0.3)
                a = vb.run(plain, method, START, 3)["taken"]
                b = vb.run(changed, method, START, 3)["taken"]
                self.assertEqual(a, b)

    def test_a_choice_outside_the_common_rules_is_refused(self):
        with mock.patch.dict(vb.METHODS, {"cheat": lambda state: state.taken[0]}):
            with self.assertRaises(ValueError):
                vb.run(Ball(), "cheat", START, 4)

    def test_photos_that_must_link_stay_near_and_failures_count(self):
        broken = tuple(range(26, 30))
        scene = Ball(step_deg=16, broken=broken)
        for method in vb.METHODS:
            with self.subTest(method=method):
                path = vb.run(scene, method, START, 8)
                way = vb.unit(scene.sites)
                self.assertEqual(len(path["taken"]), 8)
                for k in range(2, 8):
                    good = [i for i in path["taken"][:k] if i not in broken]
                    near = (way[good] @ way[path["taken"][k]]).max()
                    self.assertGreaterEqual(near, np.cos(np.radians(16)) - 1e-6)
                lost = sum(i in broken for i in path["taken"])
                self.assertEqual(path["steps"][-1]["linked"], 8 - lost)

    def test_each_method_does_what_its_name_says(self):
        scene = Ball()
        far = vb.run(scene, "coverage", START, 3)["taken"][2]
        gap = (vb.unit(scene.sites) @ vb.unit(scene.sites)[list(START)].T).max(axis=1)
        self.assertAlmostEqual(gap[far], gap.min())
        ring = vb.run(scene, "fixed", START, 9)["taken"]
        self.assertTrue(all(24 <= i < 48 for i in ring))
        picks = {tuple(vb.run(scene, "random", START, 6, s)["taken"]) for s in range(5)}
        self.assertEqual(len(picks), 5)

    def test_uncertainty_prefers_a_wide_angle_over_a_repeat(self):
        points = np.array([[0, 0, 0.0], [0.05, 0, 0]])
        sites = 3 * vb.unit(
            np.array([[1, 0, 0], [1, 0.05, 0], [1, 0.02, 0], [1, 0.9, 0], [-1, 0, 0]])
        )
        state = vb.State(
            sites, (0, 1), (0, 1), np.array([2, 3, 4]), points, np.ones((2, 2), bool),
            "photo", 2, 3, np.zeros((1, 3)), 0,
        )  # fmt: skip
        self.assertEqual(vb.uncertainty(state), 3)


class CompareTest(unittest.TestCase):
    def rows(self, better):
        return [
            {"scene": f"s{s}", "start": [str(t)], "seed": seed, "method": m, "photos": 8,
             "f": 0.5 + 0.01 * s + (better if m == "coverage" else 0)}
            for s in range(6) for t in range(2) for m in ("random", "coverage")
            for seed in range(3 if m == "random" else 1)
        ]  # fmt: skip

    def test_paired_difference(self):
        pair = vb.compare(self.rows(0.1), "f")["8"]["paired"]["coverage - random"]
        self.assertEqual(pair["mean"], 0.1)
        self.assertEqual(pair["interval_95"], [0.1, 0.1])
        self.assertEqual(pair["better_in"], "6 of 6")

    def test_missing_model_counts_as_zero_and_missing_run_is_refused(self):
        rows = self.rows(0.0)
        rows[0] = rows[0] | {"f": None}
        self.assertLess(vb.compare(rows, "f")["8"]["mean"]["random"], 0.525)
        with self.assertRaises(ValueError):
            vb.compare([r for r in rows if not (r["method"] == "coverage" and r["scene"] == "s0"
                                               and r["start"] == ["1"])], "f")  # fmt: skip


class SettingsTest(unittest.TestCase):
    def test_methods_share_one_start_and_count(self):
        config = json.loads((ROOT / "configs/benchmarks/next-photo-v1.json").read_text("utf-8"))
        self.assertEqual(config["version"], vb.VERSION)
        self.assertGreater(min(config["scanned"]["photos"]), len(config["scanned"]["start_images"]))
        self.assertGreater(min(config["food"]["photos"]), len(config["food"]["start_offsets"]))


if __name__ == "__main__":
    unittest.main()
