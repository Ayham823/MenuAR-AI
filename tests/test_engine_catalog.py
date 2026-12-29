"""Engine versions: pinned history, validation, and a new version that needs one file only."""

import json
import subprocess
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from backend import engine_catalog as catalog
from backend import playground

BASE = "704bace4e6cfa11a778099503dbf5cfa6ece1a7a"
SURFACE = ["ai/ar_model.py", "ai/surface.py", "ai/textured_ar.py", "scripts/surface.py"]
SFM = ["scripts.engines", "sfm", "IN", "OUT", "--camera-mode", "SINGLE", "--cpu-profile"]


def surface(level):
    return ["scripts.surface", "build", "IN", "OUT", "--id", "NAME", "--level", level] + [
        "--title",
        level,
    ]


# What each published version ran before the catalog existed. These values never change.
PUBLISHED = {
    "colmap-sparse-v1": (BASE, ["scripts/engines.py"], SFM, "model"),
    "colmap-surface-v1": (BASE, SURFACE, surface("colmap-surface-v1"), "output"),
    "colmap-surface-v2": (
        "8f9c09e13a4e9e2c82e752a80ce763c948cc5626",
        [*SURFACE, "ai/surface_realism.py"],
        surface("colmap-surface-v2"),
        "output",
    ),
    "burger-profile-v1": (
        "55888bb7ab24d7a93d59847705842afe14043567",
        ["ai/burger_profile.py", "scripts/surface.py", "ai/ar_model.py", "ai/textured_ar.py"],
        ["ai.burger_profile", str(Path("IN/00.jpg")), "OUT", "NAME"],
        "output",
    ),
    "colmap-food-pre-v1": (
        "fcefebfe390f688f580b78aef34ea110bdb1d427",
        ["scripts/engines.py", "ai/food_mask.py"],
        [*SFM, "--mask-dir", "masks"],
        "model",
    ),
}

ENGINE = """
import json, sys
from pathlib import Path

out = Path(sys.argv[2])
out.mkdir()
photos = sorted(Path(sys.argv[1]).glob("*.jpg"))
if photos[0].read_bytes() == b"crash":
    raise SystemExit(3)
if photos[0].read_bytes() == b"mutate":
    photos[0].write_bytes(b"changed")
rows = [f"{x} {y} {x * y % 3} 200 120 40" for x in range(6) for y in range(6)]
kinds = ["float x", "float y", "float z", "uchar red", "uchar green", "uchar blue"]
header = ["ply", "format ascii 1.0", f"element vertex {len(rows)}"]
header += [f"property {kind}" for kind in kinds] + ["end_header"]
(out / "points.ply").write_bytes(("\\n".join(header + rows) + "\\n").encode())
models = [{"registered": len(photos), "points": len(rows), "ply": "points.ply"}]
(out / "summary.json").write_text(json.dumps({"options": {"seed": 1}, "models": models}))
"""


class PublishedVersionTests(unittest.TestCase):
    def test_batch_refuses_extra_missing_and_reordered_images(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            photos = []
            for name in ("00.jpg", "01.jpg"):
                path = root / name
                path.write_bytes(name.encode())
                photos.append({"name": name, "input_sha256": playground.digest(path)})
            self.assertIsNotNone(playground.verified_batch(root, photos))
            self.assertIsNone(playground.verified_batch(root, photos[::-1]))
            self.assertIsNone(playground.verified_batch(root, photos[:1]))
            path.rename(root / "02.jpg")
            self.assertIsNone(playground.verified_batch(root, photos))

    def test_published_versions_keep_their_commit_sources_and_command(self):
        versions = catalog.load()
        self.assertEqual(list(versions)[:5], list(PUBLISHED))
        for ident, (commit, sources, command, folder) in PUBLISHED.items():
            with self.subTest(ident):
                version = versions[ident]
                self.assertEqual(playground.VERSIONS[ident], commit)
                self.assertEqual(playground.sources(ident), sources)
                self.assertEqual(playground.model_dir(ident), folder)
                arguments = version.arguments(inputs=Path("IN"), output=Path("OUT"), ident="NAME")
                self.assertEqual(arguments, command)
        self.assertEqual([v for v in PUBLISHED if not versions[v].selected], ["burger-profile-v1"])


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = catalog.record(catalog.load()["colmap-sparse-v1"])

    def test_record_round_trip(self):
        self.assertEqual(catalog.record(catalog.parse(self.valid, self.valid["id"])), self.valid)

    def test_unsafe_or_incomplete_records_are_refused(self):
        cases = {
            "commit": "704bace",
            "sources": ["../secret.py"],
            "command": ["scripts.other", "{output}"],
            "result": "video",
            "prepare": "unknown",
            "engines": ["E09"],
            "timeout_seconds": 0,
            "packages": "numpy",
            "title": None,
            "surprise": 1,
            "steps": [["Only a name"]],
            "format": "other",
        }
        for key, value in cases.items():
            with self.subTest(key), self.assertRaises(ValueError):
                catalog.parse(self.valid | {key: value}, self.valid["id"])
        with self.assertRaisesRegex(ValueError, "placeholders"):
            command = ["scripts.engines", "{output}", "{home}"]
            catalog.parse(self.valid | {"command": command}, self.valid["id"])
        with self.assertRaisesRegex(ValueError, "file name"):
            catalog.parse(self.valid, "other")

    def test_every_name_fits_into_a_model_name(self):
        from scripts.phone_ar import IDENT

        longest = "a" * 25
        self.assertTrue(catalog.IDENT.fullmatch(longest))
        self.assertTrue(IDENT.fullmatch(f"trial-{uuid4().hex}-{longest}"))
        self.assertFalse(catalog.IDENT.fullmatch(longest + "a"))

    def test_broken_file_is_named(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "broken-v1.json").write_text("{")
            with self.assertRaisesRegex(ValueError, "broken-v1"):
                catalog.load(Path(folder))


class NewVersionTests(unittest.TestCase):
    """A small repository with one authored engine stands in for a new research version."""

    def setUp(self):
        stack = self.enterContext(ExitStack())
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        self.repository = self.root / "repository"
        (self.repository / "ai").mkdir(parents=True)
        self.engine = self.repository / "ai" / "fresh_engine.py"
        self.engine.write_text(ENGINE)
        for name in ("backend/measured_run.py", "training/resources.py"):
            (self.repository / name).parent.mkdir()
            (self.repository / name).write_bytes((playground.ROOT / name).read_bytes())
        self.git("init", "-q")
        self.commit = self.save()
        self.folder = self.root / "engines"
        self.folder.mkdir()
        record = catalog.record(catalog.load()["colmap-sparse-v1"]) | {
            "id": "fresh-v1",
            "commit": self.commit,
            "sources": ["ai/fresh_engine.py"],
            "command": ["ai.fresh_engine", "{inputs}", "{output}"],
        }
        (self.folder / "fresh-v1.json").write_text(json.dumps(record))
        self.engines = catalog.load(self.folder)
        for target, name, value in (
            (catalog, "ROOT", self.repository),
            (playground, "ROOT", self.repository),
            (playground, "ENGINES", self.engines),
            (playground, "VERSIONS", {"fresh-v1": self.commit}),
            (playground, "RUNS", self.root / "runs"),
        ):
            stack.enter_context(patch.object(target, name, value))
        playground.RUNS.mkdir()

    def git(self, *args):
        identity = ("-c", "user.name=test", "-c", "user.email=test@example.invalid")
        return subprocess.run(
            ["git", *identity, *args], cwd=self.repository, check=True, capture_output=True
        ).stdout

    def save(self):
        self.git("add", ".")
        self.git("commit", "-q", "-m", "authored engine")
        return self.git("rev-parse", "HEAD").decode().strip()

    def run_trial(self, photo=b"photo"):
        folder = playground.RUNS / uuid4().hex
        (folder / "input").mkdir(parents=True)
        photos = []
        for index in range(4):
            path = folder / "input" / f"{index:02d}.jpg"
            path.write_bytes(photo)
            photos.append({"name": path.name, "input_sha256": playground.digest(path)})
        trial = {"commit": self.commit, "status": "queued"}
        record = {"id": folder.name, "photos": photos, "trials": {"fresh-v1": trial}}
        store = SimpleNamespace(lock=Lock())
        store.lock.acquire()
        lab = playground.Playground(store)
        lab.current = folder.name
        with patch("scripts.playground_backup.transfer", side_effect=OSError("disk")) as transfer:
            with self.assertLogs("backend.playground", "ERROR") as log:
                lab.run(folder, record)
        transfer.assert_called_once()
        self.assertIn("has no backup", log.output[0])
        self.assertFalse(store.lock.locked())
        self.assertIsNone(lab.current)
        return lab, next(lab.history())["trials"]["fresh-v1"]

    def test_changed_input_blocks_publication(self):
        lab, trial = self.run_trial(b"mutate")
        self.assertEqual(trial["status"], "failed")
        self.assertEqual(trial["reason"], "input_changed")
        self.assertEqual(list(lab.entries()), [])

    def test_one_file_makes_a_new_version_run_and_a_failed_backup_keeps_the_result(self):
        lab, trial = self.run_trial()
        self.assertEqual(trial["status"], "succeeded", trial)
        self.assertEqual(trial["input_count"], 4)
        self.assertEqual(len(trial["batch_sha256"]), 64)
        self.assertGreater(trial["resources"]["wall_seconds"], 0)
        self.assertEqual(trial["metrics"]["registered"], 4)
        self.assertEqual(trial["options"], {"seed": 1})
        (entry,) = lab.entries()
        self.assertEqual(entry.ident, trial["model"])

    def test_engine_crash_is_recorded_as_a_failure(self):
        lab, trial = self.run_trial(b"crash")
        self.assertEqual((trial["status"], trial["reason"]), ("failed", "engine_error"))
        self.assertEqual(list(lab.entries()), [])

    def test_changed_model_file_is_no_longer_offered(self):
        lab, trial = self.run_trial()
        self.assertEqual(len(list(lab.entries())), 1)
        (model,) = playground.RUNS.glob("*/fresh-v1/model/*.glb")
        model.write_bytes(model.read_bytes() + b"x")
        self.assertEqual(list(lab.entries()), [])

    def test_create_and_check_report_what_is_missing(self):
        self.assertEqual(catalog.check(self.engines["fresh-v1"], published=None), [])
        self.engine.write_text("from ai.helper import work\n")
        changed = self.save()
        catalog.create("fresh-v2", "fresh-v1", "HEAD", self.folder, title="Second")
        second = catalog.load(self.folder)["fresh-v2"]
        self.assertEqual((second.commit, second.title), (changed, "Second"))
        self.assertTrue(self.engines["fresh-v1"].steps)
        self.assertEqual(second.steps, ())
        self.assertIn("ai/helper.py", catalog.check(second, published=None)[0])
        with self.assertRaisesRegex(ValueError, "exists"):
            catalog.create("fresh-v2", "fresh-v1", "HEAD", self.folder)
        with self.assertRaisesRegex(ValueError, "not in this repository"):
            catalog.create("fresh-v3", "fresh-v1", "missing", self.folder)

    def test_published_version_cannot_move_to_another_commit(self):
        saved = self.repository / "configs" / "engines"
        saved.mkdir(parents=True)
        (saved / "fresh-v1.json").write_bytes((self.folder / "fresh-v1.json").read_bytes())
        head = self.save()
        self.assertEqual(catalog.check(self.engines["fresh-v1"], published=head), [])
        record = catalog.record(self.engines["fresh-v1"]) | {"commit": head}
        moved = catalog.parse(record, "fresh-v1")
        self.assertIn("commit differs", catalog.check(moved, published=head)[0])


if __name__ == "__main__":
    unittest.main()
