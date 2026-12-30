"""Trial portability and repeatability under the local workspace boundary."""

import json
import unittest
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from backend.playground import BASE, Playground
from scripts.playground_backup import transfer, verify


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / uuid4().hex
        self.destination = self.root / "received"
        photo = {}
        for folder, field in (("input", "input_sha256"), ("original", "sha256")):
            target = self.source / folder
            target.mkdir(parents=True)
            (target / "00.jpg").write_bytes(folder.encode())
            photo[field] = sha256(folder.encode()).hexdigest()
        self.record = dict(
            id=self.source.name,
            photos=[photo],
            trials={"colmap-sparse-v1": dict(status="failed", commit=BASE)},
        )
        self.write()

    def write(self):
        (self.source / "trial.json").write_text(json.dumps(self.record))

    def test_roundtrip_excludes_database_and_deduplicates(self):
        (self.source / "local.db").write_bytes(b"private")
        fingerprint = transfer(self.source, self.destination)
        self.assertEqual(fingerprint, transfer(self.source, self.destination, fingerprint))
        restored = self.destination / self.source.name
        self.assertFalse((restored / "local.db").exists())
        self.assertEqual(verify(restored)[2], fingerprint)
        with patch("backend.playground.RUNS", self.destination):
            self.assertEqual(list(Playground(None).history()), [self.record])

    def test_wrong_receipt_or_damaged_original_stops_restore(self):
        with self.assertRaises(ValueError):
            transfer(self.source, self.destination, "0" * 64)
        (self.source / "original/00.jpg").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            transfer(self.source, self.destination)
        self.assertFalse(self.destination.exists())

    def test_new_receipt_checks_batch_and_count(self):
        from backend.playground import verified_batch

        photos = self.record["photos"]
        photos[0]["name"] = "00.jpg"
        trial = self.record["trials"]["colmap-sparse-v1"]
        trial.update(batch_sha256=verified_batch(self.source / "input", photos), input_count=1)
        self.write()
        transfer(self.source, self.destination)
        for field, value in (("input_count", 2), ("batch_sha256", "0" * 64)):
            original = trial[field]
            trial[field] = value
            self.write()
            with self.assertRaisesRegex(ValueError, "Batch receipt"):
                verify(self.source)
            trial[field] = original

    def test_incomplete_trial_is_held(self):
        self.record["trials"]["colmap-sparse-v1"]["status"] = "processing"
        self.write()
        with self.assertRaises(ValueError):
            transfer(self.source, self.destination)

    def test_conflict_preserves_first_record(self):
        first = transfer(self.source, self.destination)
        self.record["dish"] = "Different"
        self.write()
        with self.assertRaises(FileExistsError):
            transfer(self.source, self.destination)
        self.assertEqual(first, verify(self.destination / self.source.name)[2])


class ProfileTests(unittest.TestCase):
    def test_storage_contract(self):
        from backend.playground import MASK, PROFILE, model_dir

        self.assertEqual(model_dir(MASK), "model")
        self.assertEqual(model_dir(PROFILE), "output")

    def test_description(self):
        from frontend.library import geometry

        _, fact = geometry(
            dict(level="burger-profile-v1", representation="textured_mesh", mesh={"triangles": 100})
        )
        self.assertIn("manual shape", fact)
        self.assertIn("no camera poses", fact)

    def test_bound_profile_and_parity(self):
        import importlib.util

        if not importlib.util.find_spec("cv2"):
            self.skipTest("OpenCV is optional")
        from PIL import Image

        from ai.burger_profile import build

        with TemporaryDirectory() as temp:
            root = Path(temp)
            photo = root / "a.jpg"
            Image.new("RGB", (64, 64), "orange").save(photo)
            recipe = dict(
                sha256="invalid",
                source="fixture",
                rings=[
                    [2, 0, 30, 0, 15, 15],
                    [1, 1, 30, 18, 30, 32],
                    [0.5, 0.8, 30, 15, 38, 40],
                    [0, 0, 30, 0, 51, 51],
                ],
            )
            with self.assertRaises(ValueError):
                build(photo, recipe, root / "result", "fixture")
            recipe["sha256"] = sha256(photo.read_bytes()).hexdigest()
            build(photo, recipe, root / "result", "fixture")
            manifest = json.loads((root / "result/fixture.json").read_bytes())
            self.assertTrue(manifest["mesh"]["parity"]["ok"])
            self.assertEqual(manifest["input"]["registered"], 0)
            self.assertEqual(manifest["mesh"]["triangles"], 384)
