"""Cross-check every saved metric of the main L10-L14 reports without retraining."""

import json
import unittest

from scripts import levels


def report(key):
    return json.loads((levels.LEDGER.parent / key).read_text(encoding="utf-8"))


class LedgerReportTests(unittest.TestCase):
    def compare(self, prefix, actual):
        (level,) = [entry for key, entry in levels.load().items() if key.startswith(prefix + "-")]
        self.assertEqual(set(actual), set(level["metrics"]))
        for key, value in actual.items():
            with self.subTest(level=prefix, metric=key):
                self.assertTrue(levels.matches(level["metrics"][key], value), value)

    def test_replica_reports(self):
        for prefix, filename in (("L10", "matching"), ("L11", "p03-asift")):
            data = report(f"replica/nufood-360x10-{filename}.json")
            rows = {(r["run"], r["method"]): r for r in data["aggregate_all_dishes"]}
            burgers = data["cheese_burger_supported_of_pairs"]

            def count(run, method, table=rows):
                return table[run, method]["overlap_supported"]

            actual = {}
            for ring, run in (("low", "orig-1-12"), ("mid", "orig-13-24"), ("top", "orig-25-36")):
                methods = ("sift", "orb") if prefix == "L10" else ("p03_gradient", "affine_sift")
                for method in methods:
                    actual[f"{ring}_ring_{method.removesuffix('_gradient')}_supported"] = count(
                        run, method
                    )
            if prefix == "L10":
                actual.update(
                    top_ring_sift_homography_dominant=rows["orig-25-36", "sift"][
                        "inconclusive_failed_gates"
                    ]["homography_dominant"],
                    grabcut_low_ring_sift_supported=count("grab-1-12", "sift"),
                    cross_ring_low_mid_supported=sum(
                        count("orig-x1-24", m) for m in ("sift", "orb")
                    ),
                    cross_ring_mid_top_sift_supported=count("orig-x13-36", "sift"),
                    cheese_burger_supported=sum(v[1] for v in burgers.values()),
                )
            else:
                actual.update(
                    low_ring_rootsift_dense_supported=count("orig-1-12", "rootsift_dense"),
                    grabcut_low_ring_affine_sift_supported=count("grab-1-12", "affine_sift"),
                    cross_ring_low_mid_affine_sift_supported=count("orig-x1-24", "affine_sift"),
                    cheese_burger_low_ring_affine_sift_supported=burgers["orig-1-12/affine_sift"][
                        1
                    ],
                )
                for ring, run, method in (
                    ("low", "orig-1-12", "affine_sift"),
                    ("top", "orig-25-36", "affine_sift"),
                    ("low", "orig-1-12", "sift"),
                ):
                    actual[f"{ring}_ring_fully_linked_dishes_{method}"] = rows[run, method][
                        "dishes_fully_linked_ring"
                    ]
            self.compare(prefix, actual)

    def test_pilot(self):
        data = report("real_food/burger-pilot-2026-12-16.json")["results"]
        rows = data["full_frame"]["by_subset"]
        actual = {
            "tray_" + r["method"].removesuffix("_gradient") + "_supported": r["overlap_supported"]
            for r in rows
            if r["subset"] == "tray_scene"
        }

        def maximum(items, subset):
            return max(r["overlap_supported"] for r in items if r["subset"] == subset)

        # Only zero supports are derivable without a per-pair union across methods.
        actual.update(
            wood_any_method_supported=maximum(rows, "wood_scene"),
            food_box_any_method_supported=max(
                maximum(data["food_box"]["by_subset"], s) for s in ("tray_scene", "wood_scene")
            ),
            cross_scene_false_supported=maximum(rows, "cross_scene_negative"),
        )
        self.assertEqual(
            sum(
                actual[k]
                for k in (
                    "wood_any_method_supported",
                    "food_box_any_method_supported",
                    "cross_scene_false_supported",
                )
            ),
            0,
        )
        self.compare("L12", actual)

    def test_nutrition(self):
        saved = report("real_food/nutrition5k-side-angles-matching.json")["results"]
        rows = {
            (r["variant"], r["step"], r["method"]): r["overlap_supported"]
            for r in saved["by_variant_step"]
        }
        actual = {}
        for variant, label in (("full", "full_frame"), ("mask", "masked")):
            actual[f"negative_{label}_false_supported"] = sum(
                r["overlap_supported"] for r in saved["negative_control"] if r["variant"] == variant
            )
            for method in ("affine_sift", "p03_gradient"):
                short = method.removesuffix("_gradient")
                if variant == "full":
                    actual[f"step7_{short}_supported"] = rows[variant, "s7", method]
                suffix = "masked_" if variant == "mask" else ""
                actual[f"step3_{suffix}{short}_supported"] = rows[variant, "s3", method]
        for method in ("sift", "orb", "rootsift_dense"):
            actual[f"step3_{method}_supported"] = rows["full", "s3", method]
        self.compare("L13", actual)
        sparse = report("real_food/nutrition5k-colmap-sparse.json")
        best = sparse["largest_model"]
        self.compare(
            "L14",
            dict(
                frames_input=sparse["frames"]["total"],
                largest_model_registered=best["registered"],
                largest_model_points=best["points"],
                largest_model_mean_reprojection=best["mean_reprojection_px"],
                largest_model_mean_track_length=best["mean_track_length"],
                disconnected_models=len(sparse["models"]),
                burger_pilot_models=sparse["burger_pilot_same_tool"]["models"],
            ),
        )
