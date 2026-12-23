"""Versioned private data: SHA-256 record, incremental store, refusal rules and divergence.

The fast tests replace DVC with a small stand-in. Set MENUAR_TEST_DVC=1 to run the same round
trip with the real pinned DVC (needs uv and PyPI); CI does this.
"""

import json
import os
import re
import shutil
import unittest
from hashlib import md5
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import data_versions as dv


def fake_dvc(project: Path, *args: str) -> None:
    """Content-addressed stand-in for `dvc add`, `push`, `pull` and `checkout`."""
    config = (project / ".dvc" / "config").read_text("utf-8")
    cache = Path(re.search(r"dir = (.+)", config)[1])
    url = re.search(r"url = (.+)", config)
    command, target = args[0], project / args[1]

    def put(store: Path, data: bytes, suffix: str = "") -> str:
        key = md5(data).hexdigest() + suffix
        path = store / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    if command == "add":
        listing = {
            p.relative_to(target).as_posix(): put(cache, p.read_bytes())
            for p in sorted(target.rglob("*"))
            if p.is_file()
        }
        key = put(cache, json.dumps(listing, sort_keys=True).encode(), ".dir")
        target.with_name(target.name + ".dvc").write_text(f"outs:\n- md5: {key}\n")
        return
    key = re.search(r"md5: (\S+)", target.read_text())[1]
    remote = Path(url[1]) if url else None
    if command == "pull":
        source = cache if (cache / key).exists() else remote
    else:
        source = cache
    listing = json.loads((source / key).read_text())
    if command == "push":
        remote.mkdir(parents=True, exist_ok=True)
        for item in [key, *listing.values()]:
            if not (remote / item).exists():
                shutil.copyfile(cache / item, remote / item)
        return
    for name, item in listing.items():
        path = target.with_suffix("") / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / item, path)


class DataVersionTests(unittest.TestCase):
    run_dvc = staticmethod(fake_dvc)

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.records = self.root / "data-versions.json"
        self.records.write_text(
            json.dumps(
                {
                    "format": dv.FORMAT,
                    "collections": {
                        "unit": {"path": "unit", "scope": "private-team", "rights": "authored"},
                        "held": {
                            "path": "held",
                            "scope": "local-only",
                            "rights": "unknown licence",
                        },
                    },
                    "versions": [],
                }
            ),
            "utf-8",
        )
        self.drive = self.root / "drive" / "dvc-store"
        self.drive.parent.mkdir()
        self.first = self.computer("one")
        self.write(self.first, "photos/a.jpg", b"a" * 2000)
        self.write(self.first, "photos/b.jpg", b"b" * 3000)

    def computer(self, name: str) -> dv.Store:
        store = dv.Store(self.root / name, self.records, self.run_dvc)
        store.set_remote(self.drive)
        return store

    @staticmethod
    def write(store: dv.Store, name: str, body: bytes) -> None:
        path = store.data / "unit" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)

    def test_two_computers_share_versions_and_only_changes_are_sent(self):
        one = self.first.publish("unit")
        self.assertEqual(self.first.publish("unit")["status"], "unchanged")
        (sent,) = self.first.push(["unit"])
        self.assertEqual(sent["files_verified"], 2)

        second = self.computer("two")
        restored = Path(second.restore("unit")["into"])
        self.assertEqual((restored / "photos/a.jpg").read_bytes(), b"a" * 2000)
        self.assertEqual(second.restore("unit")["status"], "already restored")

        self.write(self.first, "photos/c.jpg", b"c" * 10)
        two = self.first.publish("unit")
        self.assertEqual(two["parents"], [one["version"]])
        (sent,) = self.first.push(["unit"])
        # The new photo, the file list and the folder address. Never the 5,000 old bytes.
        self.assertEqual(sent["new_objects"], 3)
        self.assertLess(sent["new_bytes"], 1500)
        self.assertEqual(self.first.push(["unit"])[0]["new_objects"], 0)

        old = second.restore("unit", one["version"], self.root / "old")
        self.assertEqual(old["files"], 2)
        self.assertFalse((self.root / "old" / "photos/c.jpg").exists())

    def test_damage_in_the_store_is_found(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        damaged = md5(b"a" * 2000).hexdigest()
        (item,) = [
            p for p in self.drive.rglob("*") if p.is_file() and damaged.endswith(p.name[-30:])
        ]
        item.chmod(0o644)
        item.write_bytes(b"x" * 2000)
        second = self.computer("two")
        with self.assertRaises(ValueError):
            second.restore("unit")
        self.assertFalse(
            (second.data / "versions" / "unit").exists()
            and any((second.data / "versions" / "unit").iterdir())
        )

    def test_local_edits_are_never_overwritten(self):
        self.first.publish("unit")
        into = Path(self.first.restore("unit")["into"])
        (into / "photos/a.jpg").write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "local edits"):
            self.first.restore("unit")
        self.assertEqual((into / "photos/a.jpg").read_bytes(), b"edited")
        with self.assertRaisesRegex(ValueError, "new folder"):
            self.first.restore("unit", into=into)

    def test_diverged_versions_need_a_decision(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        base = self.records.read_text("utf-8")
        self.write(self.first, "photos/a.jpg", b"from one")
        self.first.publish("unit")
        self.first.push(["unit"])
        ours = json.loads(self.records.read_text("utf-8"))

        self.records.write_text(base, "utf-8")
        second = self.computer("two")
        for name, body in {"a.jpg": b"from two", "b.jpg": b"b" * 3000, "d.jpg": b"d"}.items():
            self.write(second, f"photos/{name}", body)
        second.publish("unit")
        second.push(["unit"])
        ours["versions"].append(json.loads(self.records.read_text("utf-8"))["versions"][-1])
        self.records.write_text(json.dumps(ours), "utf-8")

        self.assertIn("diverged", self.first.status()["collections"][0]["state"])
        with self.assertRaisesRegex(ValueError, "diverged"):
            self.first.publish("unit")
        with self.assertRaisesRegex(ValueError, "photos/a.jpg"):
            self.first.merge("unit")
        joined = self.first.merge("unit", keep_both=True)
        self.assertEqual(joined["kept_both"], ["photos/a.jpg"])
        self.assertEqual(len(joined["parents"]), 2)
        folder = Path(self.first.restore("unit")["into"])
        bodies = {p.read_bytes() for p in (folder / "photos").iterdir()}
        self.assertEqual(bodies, {b"from one", b"from two", b"b" * 3000, b"d"})

    def test_held_live_and_secret_files_are_refused(self):
        (self.first.data / "held").mkdir()
        with self.assertRaisesRegex(ValueError, "stays on this computer"):
            self.first.publish("held")
        for name in (
            "menuar.sqlite3",
            "menuar.sqlite3-wal",
            "model.pth",
            ".env",
            "access-token.txt",
        ):
            with self.subTest(name):
                self.write(self.first, name, b"x")
                with self.assertRaisesRegex(ValueError, "not allowed"):
                    self.first.publish("unit")
                (self.first.data / "unit" / name).unlink()

    def test_status_names_changes_and_undecided_folders(self):
        (self.first.data / "surprise").mkdir()
        self.assertEqual(self.first.status()["collections"][0]["state"], "no version yet")
        self.first.publish("unit")
        self.assertEqual(self.first.status()["collections"][0]["state"], "matches newest version")
        self.write(self.first, "new.txt", b"new")
        status = self.first.status()
        self.assertEqual(status["collections"][0]["state"], "changed since newest version")
        self.assertEqual(status["undecided_folders"], ["surprise"])

    def test_committed_records_are_valid(self):
        book = dv.load()
        self.assertEqual(book["collections"]["wsl-recovery"]["scope"], "local-only")
        for entry in book["versions"]:
            self.assertEqual(book["collections"][entry["collection"]]["scope"], "private-team")


@unittest.skipUnless(os.environ.get("MENUAR_TEST_DVC"), "set MENUAR_TEST_DVC=1 to run real DVC")
class RealDvcTests(DataVersionTests):
    run_dvc = staticmethod(dv.dvc)


if __name__ == "__main__":
    unittest.main()
