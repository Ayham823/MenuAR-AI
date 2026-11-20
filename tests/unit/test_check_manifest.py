"""Data-contract acceptance cases, including leakage and filesystem boundaries."""
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts.check_manifest import main, validate_manifest


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "a.png").write_bytes(b"fixture-a")
        (self.root / "b.png").write_bytes(b"fixture-b")
        self.record = dict(sample_id="view-1", object_id="dish-1", category="food",
                           source="test-fixture", license="CC0-1.0", split="development",
                           image_path="a.png", image_sha256=hashlib.sha256(b"fixture-a").hexdigest(),
                           mesh_path=None, is_synthetic=True)
        self.payload = dict(schema_version="0.1", purpose="development", records=[self.record])

    def codes(self):
        return {e["code"] for e in validate_manifest(self.payload, self.root)["errors"]}

    def second(self, **changes):
        record = dict(self.record, sample_id="view-2", image_path="b.png",
                      image_sha256=hashlib.sha256(b"fixture-b").hexdigest())
        record.update(changes)
        self.payload["records"].append(record)
        return record

    def test_valid_development_manifest(self):
        self.assertEqual(self.codes(), set())

    def test_bundled_development_example(self):
        folder = Path(__file__).resolve().parents[2] / "data/examples/manifest_v0_1"
        payload = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(validate_manifest(payload, folder)["valid"])

    def test_multiple_views_of_same_object_in_one_split_are_valid(self):
        self.second()
        self.assertEqual(self.codes(), set())

    def test_duplicate_sample_id(self):
        self.second(sample_id="view-1")
        self.assertIn("duplicate_sample", self.codes())

    def test_same_object_cannot_cross_splits(self):
        self.second(split="train", is_synthetic=False)
        self.assertIn("object_leakage", self.codes())

    def test_renamed_identical_image_cannot_cross_splits(self):
        (self.root / "b.png").write_bytes(b"fixture-a")
        self.second(object_id="dish-2", split="locked_test", is_synthetic=False,
                    image_sha256=hashlib.sha256(b"fixture-a").hexdigest())
        self.assertIn("content_leakage", self.codes())

    def test_declared_hash_cannot_hide_changed_file(self):
        (self.root / "a.png").write_bytes(b"changed")
        self.assertIn("hash_mismatch", self.codes())

    def test_missing_asset(self):
        self.record["image_path"] = "absent.png"
        self.assertIn("asset", self.codes())

    def test_rejects_nonportable_and_escaping_paths(self):
        for path in ("../a.png", "/etc/passwd", "C:/a.png", "x\\a.png", "./a.png"):
            with self.subTest(path=path):
                self.record["image_path"] = path
                self.assertIn("asset", self.codes())

    def test_symlink_cannot_escape_data_root(self):
        with tempfile.TemporaryDirectory() as outside:
            target = Path(outside) / "image.png"
            target.write_bytes(b"outside")
            try:
                (self.root / "escape.png").symlink_to(target)
            except OSError:
                self.skipTest("symlinks unavailable")
            self.record["image_path"] = "escape.png"
            self.assertIn("asset", self.codes())

    def test_category_consistency(self):
        self.second(category="other")
        self.assertIn("category_conflict", self.codes())

    def test_unknown_split(self):
        self.record["split"] = "test-ish"
        self.assertIn("split", self.codes())

    def test_synthetic_samples_cannot_be_research_results(self):
        self.payload["purpose"] = "research"
        self.assertIn("synthetic_scope", self.codes())

    def test_required_fields_and_explicit_types(self):
        for key, value in (("source", ""), ("license", None), ("object_id", 42), ("is_synthetic", "false")):
            with self.subTest(key=key):
                payload = copy.deepcopy(self.payload)
                payload["records"][0][key] = value
                self.assertFalse(validate_manifest(payload, self.root)["valid"])

    def test_hash_format_and_optional_mesh(self):
        self.record.update(image_sha256="bad", mesh_path="missing.glb")
        self.assertTrue({"hash_format", "asset"} <= self.codes())

    def test_top_level_shape(self):
        for payload in ([], {}, dict(schema_version="0.2", purpose="development", records=[]),
                        dict(schema_version="0.1", purpose="development", records=[None])):
            with self.subTest(payload=payload):
                self.assertFalse(validate_manifest(payload, self.root)["valid"])

    def test_cli_exit_codes_and_json_report(self):
        path = self.root / "manifest.json"
        with contextlib.redirect_stdout(io.StringIO()) as output:
            path.write_text(json.dumps(self.payload))
            self.assertEqual(main([str(path)]), 0)
            self.assertTrue(json.loads(output.getvalue())["valid"])
        self.record["image_path"] = "absent.png"
        path.write_text(json.dumps(self.payload))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([str(path)]), 1)
            path.write_text('{"records": [], "records": []}')
            self.assertEqual(main([str(path)]), 2)
            self.assertEqual(main([str(self.root / "missing.json")]), 2)


if __name__ == "__main__":
    unittest.main()
