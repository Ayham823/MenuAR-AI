import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.levels import LEDGER, ROOT, check, compare, load, register, reproduce

LEVEL = {
    "id": "T",
    "title": "t",
    "stage": "S08",
    "engines": [],
    "classification": "authored",
    "outcome": "positive",
    "commit": "a" * 40,
    "sources": [],
    "reproduce": {"module": "backend.stage08_demo", "args": ["{out}"]},
    "metrics": {
        "count": {"path": "a.count", "value": 64, "unit": "artifacts"},
        "mae": {"path": "a.mae", "value": 0.5, "unit": "m", "rel_tol": 1e-3},
        "flag": {"path": "ok", "value": True, "unit": None},
    },
    "limitations": "",
}


class LedgerTests(unittest.TestCase):
    def test_committed_ledger_is_valid_and_preserves_negative_results(self):
        levels = load()
        self.assertGreaterEqual(len(levels), 9)
        self.assertTrue(any(level["outcome"] == "negative" for level in levels.values()))
        for level in levels.values():
            if level["classification"].startswith("real"):
                self.assertIsNone(level["reproduce"], level["id"])

    def test_invalid_ledgers_are_rejected(self):
        broken = [
            [LEVEL, LEVEL],
            [dict(LEVEL, classification="measured")],
            [dict(LEVEL, commit="abc")],
            [dict(LEVEL, reproduce=None)],
            [dict(LEVEL, metrics={"x": {"value": 1, "unit": None}})],
        ]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "levels.json"
            for levels in broken:
                with self.subTest(levels=levels):
                    path.write_text(json.dumps({"levels": levels}), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load(path)

    def test_check_is_exact_except_for_tolerant_floats(self):
        output = {"a": {"count": 64, "mae": 0.50001}, "ok": True}
        self.assertTrue(all(item["match"] for item in check(LEVEL, output).values()))
        wrong = check(LEVEL, {"a": {"count": 64.0, "mae": 0.6}})
        self.assertFalse(wrong["count"]["match"])
        self.assertFalse(wrong["mae"]["match"])
        self.assertIsNone(wrong["flag"]["actual"])

    def test_compare_marks_missing_or_unit_mismatch(self):
        other = dict(
            LEVEL,
            metrics={
                "count": {"value": 31, "unit": "artifacts"},
                "mae": {"value": 1, "unit": "mm"},
            },
        )
        rows = {row["metric"]: row for row in compare(LEVEL, other)}
        self.assertTrue(rows["count"]["comparable"])
        self.assertFalse(rows["mae"]["comparable"])
        self.assertFalse(rows["flag"]["comparable"])

    def test_replica_level_matches_its_saved_sweep(self):
        level = load()["L10-nufood-replica-matching-sweep"]
        self.assertEqual(level["classification"], "external_replica")
        sweep = json.loads((ROOT / "evaluation/replica/nufood-360x10-matching.json").read_text())
        self.assertEqual(sweep["classification"], "external_replica")
        rows = {(row["run"], row["method"]): row for row in sweep["aggregate_all_dishes"]}
        self.assertEqual(rows["orig-25-36", "sift"]["overlap_supported"], 17)
        self.assertEqual(
            rows["orig-25-36", "sift"]["inconclusive_failed_gates"]["homography_dominant"],
            level["metrics"]["top_ring_sift_homography_dominant"]["value"],
        )
        self.assertEqual(rows["orig-1-12", "orb"]["overlap_supported"], 3)


class ReplicaComparisonTests(unittest.TestCase):
    def test_p03_and_affine_level_matches_its_saved_sweep(self):
        level = load()["L11-nufood-replica-p03-asift"]
        sweep = json.loads((ROOT / "evaluation/replica/nufood-360x10-p03-asift.json").read_text())
        rows = {(row["run"], row["method"]): row for row in sweep["aggregate_all_dishes"]}
        metrics = level["metrics"]
        for name, key in (
            ("low_ring_p03_supported", ("orig-1-12", "p03_gradient")),
            ("top_ring_affine_sift_supported", ("orig-25-36", "affine_sift")),
            ("cross_ring_low_mid_affine_sift_supported", ("orig-x1-24", "affine_sift")),
        ):
            self.assertEqual(rows[key]["overlap_supported"], metrics[name]["value"], name)
        self.assertEqual(
            rows["orig-1-12", "affine_sift"]["dishes_fully_linked_ring"],
            metrics["low_ring_fully_linked_dishes_affine_sift"]["value"],
        )
        earlier = json.loads((ROOT / "evaluation/replica/nufood-360x10-matching.json").read_text())
        for row in earlier["aggregate_all_dishes"]:
            again = rows[row["run"], row["method"]]
            self.assertEqual(again["status"], row["status"], (row["run"], row["method"]))


class PublicRealFoodTests(unittest.TestCase):
    def test_nutrition5k_level_matches_its_saved_sweep(self):
        level = load()["L13-public-real-food-nutrition5k"]
        saved = json.loads(
            (ROOT / "evaluation/real_food/nutrition5k-side-angles-matching.json").read_text()
        )
        self.assertEqual(level["classification"], saved["classification"])
        self.assertEqual(saved["data_class"], "public_real_food")
        self.assertEqual(saved["source"]["license"], "CC BY 4.0")
        self.assertEqual(len(saved["source"]["videos"]), 28)
        rows = {
            (row["variant"], row["step"], row["method"]): row
            for row in saved["results"]["by_variant_step"]
        }
        metrics = level["metrics"]
        for name, key in (
            ("step3_affine_sift_supported", ("full", "s3", "affine_sift")),
            ("step3_p03_supported", ("full", "s3", "p03_gradient")),
            ("step3_masked_affine_sift_supported", ("mask", "s3", "affine_sift")),
            ("step7_p03_supported", ("full", "s7", "p03_gradient")),
        ):
            self.assertEqual(rows[key]["overlap_supported"], metrics[name]["value"], name)
        negative = saved["results"]["negative_control"]
        for variant, name in (
            ("full", "negative_full_frame_false_supported"),
            ("mask", "negative_masked_false_supported"),
        ):
            total = sum(r["overlap_supported"] for r in negative if r["variant"] == variant)
            self.assertEqual(total, metrics[name]["value"], variant)


class RegisterTests(unittest.TestCase):
    def entry(self, **changes):
        level = {
            "id": "L99-example",
            "title": "Example appended level",
            "stage": "S14",
            "engines": ["E02"],
            "classification": "authored",
            "outcome": "mixed",
            "commit": subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout.strip(),
            "sources": ["https://github.com/Ayham823/MenuAR-AI/pull/1"],
            "reproduce": None,
            "reproduce_note": "Saved for the registration test only.",
            "metrics": {"pairs": {"value": 3, "unit": "pairs"}},
            "limitations": "Test entry.",
        }
        level.update(changes)
        return level

    def test_register_appends_without_touching_earlier_bytes(self):
        with TemporaryDirectory() as folder:
            ledger = Path(folder) / "levels.json"
            original = LEDGER.read_text("utf-8")
            ledger.write_text(original, "utf-8")
            earlier = list(load(ledger))
            self.assertEqual(register(self.entry(), ledger), "L99-example")
            updated = ledger.read_text("utf-8")
            prefix = original[: original.rstrip().rfind("\n  ]")]
            self.assertTrue(updated.startswith(prefix))
            levels = load(ledger)
            self.assertEqual(list(levels)[-1], "L99-example")
            self.assertEqual(list(levels)[:-1], earlier)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                register(self.entry(), ledger)

    def test_register_rejects_incomplete_or_unknown_entries(self):
        with TemporaryDirectory() as folder:
            ledger = Path(folder) / "levels.json"
            ledger.write_text(LEDGER.read_text("utf-8"), "utf-8")
            before = ledger.read_bytes()
            entry = self.entry()
            del entry["limitations"]
            for bad, message in (
                (entry, "missing fields"),
                (self.entry(stage="S36"), "stage"),
                (self.entry(engines=["E09"]), "engines"),
                (self.entry(classification="real"), "classification"),
                (self.entry(metrics={"pairs": 3}), "saved value"),
                (self.entry(commit="0" * 40), "not in this repository"),
            ):
                with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                    register(bad, ledger)
            self.assertEqual(ledger.read_bytes(), before)


class ReproduceTests(unittest.TestCase):
    def test_reproduce_recovery_drill_in_pinned_worktree_and_refuse_reuse(self):
        head = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
        level = dict(load()["L02-stage08-recovery-drill"], commit=head)
        with TemporaryDirectory() as folder:
            target = Path(folder) / "run"
            receipt = reproduce(level, target)
            self.assertTrue(receipt["reproduced"], receipt)
            self.assertEqual(receipt["commit"], head)
            self.assertEqual(receipt["checkout"], "pinned_worktree")
            self.assertTrue((target / "receipt.json").is_file())
            self.assertFalse((target / "source").exists())
            with self.assertRaises(FileExistsError):
                reproduce(level, target)

    def test_mismatched_metric_is_not_reproduced(self):
        level = load()["L02-stage08-recovery-drill"]
        level = dict(
            level,
            metrics=dict(
                level["metrics"],
                artifacts_verified={"path": "artifacts_verified", "value": 65, "unit": "artifacts"},
            ),
        )
        with TemporaryDirectory() as folder:
            receipt = reproduce(level, Path(folder) / "run", current=True)
        self.assertFalse(receipt["reproduced"])
        self.assertFalse(receipt["metrics"]["artifacts_verified"]["match"])

    def test_saved_only_levels_explain_why(self):
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "not reproducible"):
            reproduce(load()["L07-real-food-burger-screening"], Path(folder) / "run")


class ContainerContextTests(unittest.TestCase):
    def test_container_image_includes_the_ledger_the_pages_read(self):
        ignore = (ROOT / ".dockerignore").read_text("utf-8").splitlines()
        docker = (ROOT / "Dockerfile").read_text("utf-8")
        for path in ("scripts/levels.py", "evaluation/levels.json"):
            self.assertIn(f"!{path}", ignore)
        self.assertIn("COPY evaluation/levels.json", docker)


if __name__ == "__main__":
    unittest.main()
