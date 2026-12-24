"""Versioned private data: SHA-256 record, incremental store, refusal rules and divergence.

The fast tests replace DVC with a small stand-in. Set MENUAR_TEST_DVC=1 to run the same round
trip with the real pinned DVC (needs uv and PyPI); CI does this.
"""

import json
import os
import re
import shutil
import unittest
from functools import partial
from hashlib import md5
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import mock

from scripts import data_versions as dv


def link_folder(target: Path, link: Path) -> None:
    if os.name == "nt":
        import _winapi  # a junction needs no administrator rights

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def fake_dvc(project: Path, *args: str) -> None:
    """Stand-in for `dvc add`, `push`, `pull` and `checkout` with DVC's own file layout.

    Like DVC, it never rewrites an object that is already there, not even a damaged one.
    """
    config = (project / ".dvc" / "config").read_text("utf-8")
    cache = Path(re.search(r"dir = (.+)", config)[1])
    url = re.search(r"url = (.+)", config)
    remote = Path(url[1]) if url else None
    command, target = args[0], project / args[1]

    def put(data: bytes, suffix: str = "") -> str:
        key = md5(data).hexdigest() + suffix
        path = dv.address(cache, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(data)
        return key

    def send(key: str, source: Path, into: Path) -> None:
        if not dv.address(source, key).exists():
            raise ValueError(f"dvc {command} failed: missing {key}")
        if not dv.address(into, key).exists():
            dv.address(into, key).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dv.address(source, key), dv.address(into, key))

    if command == "add":
        listing = [
            {"md5": put(p.read_bytes()), "relpath": p.relative_to(target).as_posix()}
            for p in sorted(target.rglob("*"))
            if p.is_file() and ".git" not in p.parts  # real DVC skips these without a word
        ]
        key = put(json.dumps(listing).encode(), ".dir")
        target.with_name(target.name + ".dvc").write_text(f"outs:\n- md5: {key}\n")
        return
    key = re.search(r"md5: (\S+)", target.read_text())[1]
    source, into = (cache, remote) if command == "push" else (remote, cache)
    if command == "pull" and not dv.address(cache, key).exists():
        send(key, source, into)
    if not dv.address(cache, key).exists():
        raise ValueError(f"dvc {command} failed: missing {key}")
    listing = json.loads(dv.address(cache, key).read_text())
    for item in listing:
        if command == "push" or (command == "pull" and not dv.address(cache, item["md5"]).exists()):
            send(item["md5"], source, into)
        if command != "push":
            path = target.with_suffix("") / item["relpath"]
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dv.address(cache, item["md5"]), path)
    if command == "push":
        send(key, source, into)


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
                        "unit": {
                            "path": "unit",
                            "scope": "private-team",
                            "types": [".jpg", ".json", ".txt"],
                            "rights": "authored",
                        },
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

    def damage(self) -> dv.Store:
        """Change one photo in the store after a good push."""
        self.first.publish("unit")
        self.first.push(["unit"])
        damaged = md5(b"a" * 2000).hexdigest()
        (item,) = [
            p for p in self.drive.rglob("*") if p.is_file() and damaged.endswith(p.name[-30:])
        ]
        item.chmod(0o644)
        item.write_bytes(b"x" * 2000)
        return self.computer("two")

    def test_damage_in_the_store_is_found(self):
        second = self.damage()
        (row,) = self.first.push(["unit"])
        self.assertIn("the store is damaged", row["problem"])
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
        second.update("unit")
        for name, body in {"a.jpg": b"from two", "d.jpg": b"d"}.items():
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
            *(
                "menuar.sqlite3",
                "menuar.sqlite3-wal",
                "menuar.sqlite3.bak",
                "a.db.txt",
                "b.sqlite3-wal.txt",
            ),
            *("model.pth", "model.pkl", "model.gguf", "model.pth.json"),
            *(".env", ".env/x.txt", "access-token.txt", "accessToken.json", "apikey.txt"),
            *(
                "service-account.json",
                "APIKey.json",
                "myAPIToken.json",
                "cookies.txt",
                "secrets/note.txt",
                "dbpassword.txt",
                "server.pem",
                "id_rsa.txt",
                "otp.txt",
                "recovery-codes.txt",
                "seedPhrase.txt",
            ),
            *(".git/config.txt", ".dvcignore", "archive.zip"),
        ):
            with self.subTest(name):
                self.write(self.first, name, b"x")
                with self.assertRaisesRegex(ValueError, "not allowed"):
                    self.first.publish("unit")
                (self.first.data / "unit" / name).unlink()

    def files(self, store: dv.Store) -> set[str]:
        shutil.rmtree(store.data / "versions", ignore_errors=True)
        return {p.name for p in Path(store.restore("unit")["into"]).glob("photos/*")}

    def test_own_work_after_a_pull_diverges_and_never_replaces_the_newest(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        # The other computer has the pulled record, and only its own file.
        second = self.computer("two")
        self.write(second, "photos/own.jpg", b"own")
        self.assertIn("own work", second.status()["collections"][0]["state"])
        saved = second.publish("unit")
        self.assertEqual((saved["parents"], saved["status"]), ([], "published; merge needed"))
        second.push(["unit"])
        second.merge("unit")
        self.assertEqual(self.files(second), {"a.jpg", "b.jpg", "own.jpg"})

    def test_publishing_after_a_merge_keeps_the_other_computers_files(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        second = self.computer("two")
        self.write(second, "photos/own.jpg", b"own")
        second.publish("unit")
        second.push(["unit"])
        self.first.merge("unit")
        self.first.push(["unit"])

        self.assertIn("older", self.first.status()["collections"][0]["state"])
        with self.assertRaisesRegex(ValueError, "run update"):
            self.first.publish("unit")
        self.assertEqual(self.first.update("unit")["added"], 1)
        self.write(self.first, "photos/next.jpg", b"next")
        self.assertEqual(self.first.publish("unit")["status"], "published")
        self.assertEqual(self.files(self.first), {"a.jpg", "b.jpg", "own.jpg", "next.jpg"})

    def test_update_stops_at_a_file_that_differs(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        second = self.computer("two")
        self.write(second, "photos/a.jpg", b"mine")
        with self.assertRaisesRegex(ValueError, "photos/a.jpg"):
            second.update("unit")
        self.assertEqual((second.data / "unit/photos/a.jpg").read_bytes(), b"mine")
        self.assertFalse((second.data / "unit/photos/b.jpg").exists())
        self.assertEqual(second.base(dv.load(self.records), "unit"), (None, {}))

    def shared_start(self) -> dv.Store:
        """Both computers hold the same first version."""
        self.first.publish("unit")
        self.first.push(["unit"])
        second = self.computer("two")
        second.update("unit")
        return second

    def test_files_that_vanished_stop_the_publish(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        shutil.rmtree(self.first.data / "unit")
        self.write(self.first, "photos/new.jpg", b"new")
        self.assertIn("missing", self.first.status()["collections"][0]["state"])
        with self.assertRaisesRegex(ValueError, "photos/a.jpg"):
            self.first.publish("unit")
        self.first.update("unit")
        saved = self.first.publish("unit")
        self.assertEqual((saved["added"], saved["removed"]), (1, 0))
        self.assertEqual(self.files(self.first), {"a.jpg", "b.jpg", "new.jpg"})

    def test_a_note_copied_from_another_computer_does_not_count(self):
        second = self.shared_start()
        self.write(self.first, "photos/a.jpg", b"better")
        self.first.publish("unit")
        self.first.push(["unit"])
        shutil.copyfile(self.first.bases, second.bases)
        self.assertIn("older", second.status()["collections"][0]["state"])
        with self.assertRaisesRegex(ValueError, "run update"):
            second.publish("unit")
        # Unedited files follow the newest version, also when the note is lost.
        self.assertEqual(second.update("unit")["replaced"], 1)
        self.assertEqual((second.data / "unit/photos/a.jpg").read_bytes(), b"better")

    def test_names_that_differ_only_in_case_never_replace_each_other(self):
        second = self.shared_start()
        self.write(self.first, "photos/img_1.jpg", b"from one")
        self.write(second, "photos/IMG_1.JPG", b"from two")
        self.first.publish("unit")
        second.publish("unit")
        self.first.push(["unit"])
        second.push(["unit"])
        with self.assertRaisesRegex(ValueError, "img_1"):
            self.first.merge("unit")
        saved = self.first.merge("unit", keep_both=True)
        self.assertEqual(saved["files"], 4)
        copy = Path(self.first.restore("unit")["into"])
        bodies = {p.read_bytes() for p in copy.rglob("*.*") if "img_1" in p.name.lower()}
        self.assertEqual(bodies, {b"from one", b"from two"})

    def test_a_renamed_letter_never_removes_the_photo(self):
        second = self.shared_start()
        photo = second.data / "unit/photos/a.jpg"
        photo.rename(photo.with_name("x.jpg"))
        photo.with_name("x.jpg").rename(photo.with_name("A.jpg"))
        self.assertEqual(second.status()["collections"][0]["state"], "matches newest version")
        self.write(second, "photos/two.jpg", b"two")
        self.write(self.first, "photos/one.jpg", b"one")
        self.first.publish("unit")
        second.publish("unit")
        self.first.push(["unit"])
        second.push(["unit"])
        self.assertEqual((joined := second.merge("unit"))["files"], 4, joined)
        self.assertEqual(joined["removed"], [])
        second.push(["unit"])
        for store in (self.first, second):
            store.update("unit")
            self.assertEqual(store.status()["collections"][0]["state"], "matches newest version")

    def test_a_removed_photo_stays_removed_when_the_other_side_renamed_a_letter(self):
        second = self.shared_start()
        (self.first.data / "unit/photos/b.jpg").unlink()
        self.first.publish("unit", allow_removals=True)
        photo = second.data / "unit/photos/b.jpg"
        photo.rename(photo.with_name("x.jpg")).rename(photo.with_name("B.jpg"))
        self.write(second, "photos/two.jpg", b"two")
        second.publish("unit")
        for store in (self.first, second):
            store.push(["unit"])
        self.assertEqual([p.lower() for p in second.merge("unit")["removed"]], ["photos/b.jpg"])
        self.assertEqual(self.files(second), {"a.jpg", "two.jpg"})

    def test_a_version_that_windows_cannot_hold_is_refused(self):
        for names in (
            ("a.jpg", "A.JPG"),
            ("Photos/a.jpg", "photos/b.jpg"),
            ("e\u0301.jpg", "\u00e9.jpg"),
        ):
            with self.subTest(names), self.assertRaisesRegex(ValueError, "letter case"):
                dv.refuse_unsafe(dict.fromkeys(names, "0"), [".jpg"])
        dv.refuse_unsafe(
            dict.fromkeys(
                ("chocolate-cookies/cookie-01.jpg", "photo_to_kenya.txt", "seed-7/recovery.txt"),
                "0",
            ),
            [".jpg", ".txt"],
        )

    def test_an_update_checks_every_name_before_it_moves_a_file(self):
        second = self.shared_start()
        self.write(self.first, "photos/a.jpg", b"better")
        self.write(self.first, "photos/set.jpg", b"set")
        self.first.publish("unit")
        self.first.push(["unit"])
        (second.data / "unit/photos/set.jpg").mkdir()
        with self.assertRaisesRegex(ValueError, "nothing was touched"):
            second.update("unit")
        self.assertEqual((second.data / "unit/photos/a.jpg").read_bytes(), b"a" * 2000)

    def test_a_merge_says_when_the_common_version_is_gone(self):
        second = self.shared_start()
        (self.first.data / "unit/photos/b.jpg").unlink()
        self.first.publish("unit", allow_removals=True)
        self.write(second, "photos/own.jpg", b"own")
        second.publish("unit")
        common = dv.load(self.records)["versions"][0]
        for store in (self.first, second):
            store.push(["unit"])
        for root in (self.drive, second.cache):
            if (path := dv.address(root, common["dvc_md5"])).exists():
                path.chmod(0o644)
                path.unlink()
        with self.assertRaisesRegex(ValueError, "which both came from"):
            second.merge("unit")
        self.assertEqual(second.merge("unit", keep_both=True)["files"], 3)

    def test_opposite_edits_on_one_day_leave_one_newest_version(self):
        self.first.publish("unit")
        self.write(self.first, "photos/a.jpg", b"better")
        self.first.publish("unit")
        old, new = dv.load(self.records)["versions"]
        self.change(
            lambda book: book["versions"].extend(
                [new | {"parents": []}, old | {"parents": [new["version"]]}]
            )
        )
        self.assertEqual(dv.heads(dv.load(self.records), "unit"), [new])

    def test_work_goes_on_in_a_new_store_after_damage(self):
        for order in ("good computer first", "damaged computer first"):
            with self.subTest(order):
                self.setUp()
                second = self.damage()
                with self.assertRaises(ValueError):
                    second.restore("unit")
                self.drive = self.drive.with_name("new-store")
                for store in (self.first, second):
                    store.set_remote(self.drive)
                if order == "damaged computer first":
                    (row,) = second.push(["unit"])
                    self.assertIn("no good copy here", row["problem"])
                    self.assertEqual(list(self.drive.iterdir()), [])
                self.assertEqual(self.first.push(["unit"])[0]["files_verified"], 2)
                self.assertEqual(second.restore("unit")["files"], 2)
                # Both go on working, also at the same time.
                second.update("unit")
                self.write(second, "photos/two.jpg", b"two")
                self.write(self.first, "photos/one.jpg", b"one")
                for store in (self.first, second):
                    store.publish("unit")
                    self.assertFalse([row for row in store.push(["unit"]) if "problem" in row])
                self.assertEqual(second.merge("unit")["files"], 4)

    def spoil(self, cache: Path, body: bytes) -> None:
        path = dv.address(cache, md5(body).hexdigest())
        path.chmod(0o644)
        path.write_bytes(b"spoiled")

    def test_a_damaged_cache_never_enters_a_version(self):
        self.first.publish("unit")
        self.spoil(self.first.cache, b"a" * 2000)
        self.write(self.first, "photos/c.jpg", b"c")
        self.first.publish("unit")
        self.assertFalse([row for row in self.first.push(["unit"]) if "problem" in row])
        self.assertEqual(self.computer("two").restore("unit")["files"], 3)
        # The cache is clean again. DVC may replace a damaged object itself. The tool keeps the bytes.
        self.assertEqual(self.first.set_damaged_aside(), 0)
        kept = [p.read_bytes() for p in (self.first.root / "damaged").rglob("*") if p.is_file()]
        self.assertEqual(kept, [] if self.run_dvc is dv.dvc else [b"spoiled"])

    def test_a_version_can_be_sent_after_its_cache_was_lost(self):
        self.first.publish("unit")
        self.first.cache.rename(self.first.root / "cache-lost")
        self.assertEqual(self.first.push(["unit"])[0]["files_verified"], 2)
        self.first.cache.rename(self.first.root / "cache-lost-again")
        self.write(self.first, "photos/c.jpg", b"c")
        saved = self.first.publish("unit")
        self.first.restore("unit")
        self.spoil(self.first.cache, b"c")
        (self.first.data / "unit/photos/c.jpg").unlink()
        self.assertNotIn("problem", self.first.push(["unit"])[-1])
        self.assertEqual(self.computer("two").restore("unit", saved["version"])["files"], 3)

    def test_a_lost_cache_is_rebuilt_after_a_rename_in_letter_case(self):
        saved = self.first.publish("unit")
        self.first.cache.rename(self.root / "lost-cache")
        photo = self.first.data / "unit" / "photos" / "a.jpg"
        photo.rename(photo.with_name("moving"))
        photo.with_name("moving").rename(photo.with_name("A.JPG"))
        self.assertEqual(self.first.push(["unit"])[0]["files_verified"], 2)
        copy = Path(self.computer("two").restore("unit", saved["version"])["into"])
        self.assertIn("a.jpg", [p.name for p in copy.glob("photos/*")])

    def test_one_failed_rebuild_does_not_stop_a_push(self):
        first = self.first.publish("unit")
        self.write(self.first, "photos/c.jpg", b"c")
        second = self.first.publish("unit")
        lost = dv.address(self.first.cache, second["dvc_md5"])
        lost.rename(self.root / "lost.dir")
        real = self.first.run

        def offline(project, *args):
            if args[0] == "add":
                raise ValueError("dvc add failed: offline")
            real(project, *args)

        self.first.run = offline
        good, bad = self.first.push(["unit"])
        self.assertEqual((good["version"], good["files_verified"]), (first["version"], 2))
        self.assertIn("could not rebuild", bad["problem"])
        self.first.run = real
        self.assertNotIn("problem", self.first.push(["unit"])[-1])

    def test_a_restore_repairs_the_cache_only_when_nothing_else_runs(self):
        saved = self.first.publish("unit")
        self.first.push(["unit"])
        listing = json.loads(dv.address(self.first.cache, saved["dvc_md5"]).read_text())
        damaged = dv.address(self.first.cache, listing[-1]["md5"])
        damaged.chmod(0o644)
        damaged.write_bytes(b"spoiled")
        if self.run_dvc is not dv.dvc:  # real DVC repairs this case itself
            with self.first.lock():
                with self.assertRaisesRegex(ValueError, "another data action"):
                    self.first.restore("unit")
                self.assertEqual(damaged.read_bytes(), b"spoiled")
        self.assertEqual(self.first.restore("unit")["files"], 2)

    def test_two_names_that_count_as_one_are_never_reported_as_saved(self):
        for old, new in (("e\u0301.txt", "\u00e9.txt"), ("stra\u00dfe.txt", "strasse.txt")):
            for published, added in ((old, new), (new, old)):
                with self.subTest(published=published):
                    self.setUp()
                    self.write(self.first, published, b"published")
                    self.first.publish("unit")
                    self.write(self.first, added, b"new work")
                    self.assertIn("changed", self.first.status()["collections"][0]["state"])
                    with self.assertRaisesRegex(ValueError, "letter case or Unicode form"):
                        self.first.publish("unit")
        files = {"a": "1", "A": "2", "B/x": "3", "b/y": "4", "c": "5"}
        for like in ((), ("A",), ("a", "b/z"), ("B/y", "C")):
            self.assertEqual(sorted(dv.renamed(files, like).values()), ["1", "2", "3", "4", "5"])

    def test_old_files_brought_back_on_purpose_stay(self):
        self.first.publish("unit")
        self.write(self.first, "photos/a.jpg", b"newer")
        self.first.publish("unit")
        self.first.push(["unit"])
        second = self.computer("two")
        second.update("unit")
        self.write(second, "photos/a.jpg", b"a" * 2000)
        self.write(self.first, "photos/c.jpg", b"c")
        self.first.publish("unit")
        self.first.push(["unit"])
        self.assertIn("own work", second.status()["collections"][0]["state"])
        self.assertEqual(second.update("unit")["own_work_kept"], ["photos/a.jpg"])
        self.assertEqual((second.data / "unit/photos/a.jpg").read_bytes(), b"a" * 2000)
        self.assertEqual(second.publish("unit")["changed"], 1)

    def test_an_untouched_folder_follows_changes_and_removals(self):
        second = self.shared_start()
        self.write(second, "photos/own.jpg", b"own")
        self.write(self.first, "photos/a.jpg", b"better")
        (self.first.data / "unit/photos/b.jpg").unlink()
        self.first.publish("unit", allow_removals=True)
        self.first.push(["unit"])
        done = second.update("unit")
        self.assertEqual((done["replaced"], done["withdrawn"]), (1, 1))
        self.assertEqual(done["own_work_kept"], ["photos/own.jpg"])
        aside = Path(done["set_aside_in"])
        self.assertEqual((aside / "photos/a.jpg").read_bytes(), b"a" * 2000)
        self.assertEqual((aside / "photos/b.jpg").read_bytes(), b"b" * 3000)
        self.assertEqual(second.publish("unit")["status"], "published")
        # The removed photo does not come back, and the better one stays.
        self.assertEqual(self.files(second), {"a.jpg", "own.jpg"})
        self.assertEqual((second.data / "unit/photos/a.jpg").read_bytes(), b"better")

    def test_both_computers_settle_after_a_conflict(self):
        second = self.shared_start()
        for store, body in ((self.first, b"one"), (second, b"two")):
            self.write(store, "photos/a.jpg", body)
        self.first.publish("unit")
        self.first.push(["unit"])
        with self.assertRaisesRegex(ValueError, "nothing was touched"):
            second.update("unit")
        second.publish("unit")
        second.push(["unit"])
        second.merge("unit", keep_both=True)
        second.push(["unit"])
        for store in (self.first, second):
            store.update("unit")
            self.assertEqual(store.status()["collections"][0]["state"], "matches newest version")
        for number, store in enumerate((self.first, second, self.first)):
            store.update("unit")
            self.write(store, f"photos/n{number}.jpg", b"n%d" % number)
            self.assertEqual(store.publish("unit")["status"], "published")
            store.push(["unit"])
        self.assertEqual(len(self.files(self.first)), 6)

    def test_merge_takes_a_change_that_only_one_side_made(self):
        second = self.shared_start()
        self.write(self.first, "photos/a.jpg", b"better")
        (self.first.data / "unit/photos/b.jpg").unlink()
        self.first.publish("unit", allow_removals=True)
        self.first.push(["unit"])
        self.write(second, "photos/own.jpg", b"own")
        self.assertEqual(second.publish("unit")["status"], "published; merge needed")
        joined = second.merge("unit")
        self.assertEqual((joined["kept_both"], joined["removed"]), ([], ["photos/b.jpg"]))
        self.assertEqual(self.files(second), {"a.jpg", "own.jpg"})

    def test_three_newest_versions_merge_in_two_steps(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        base = self.records.read_text("utf-8")
        entries = []
        for name in ("two", "three", "four"):
            self.records.write_text(base, "utf-8")
            store = self.computer(name)
            store.update("unit")
            self.write(store, f"photos/{name}.jpg", name.encode())
            store.publish("unit")
            store.push(["unit"])
            entries.append(json.loads(self.records.read_text("utf-8"))["versions"][-1])
        self.records.write_text(base, "utf-8")
        self.change(lambda book: book["versions"].extend(entries))
        self.assertTrue(self.first.merge("unit")["still_diverged"])
        self.assertFalse(self.first.merge("unit")["still_diverged"])
        self.assertEqual(len(self.files(self.first)), 5)

    def test_a_damaged_note_or_a_linked_folder_does_not_stop_status(self):
        self.first.publish("unit")
        for text in ("{", "[]", "", '{"unit": "old form"}', '{"unit": {"version": 1, "files": 2}}'):
            with self.subTest(text):
                self.first.bases.write_text(text, "utf-8")
                self.first.status()
                self.assertEqual(self.first.base(dv.load(self.records), "unit"), (None, {}))
        # Folders that live on another disk are reported. They do not stop the command.
        shutil.move(self.first.data / "unit", self.root / "unit-elsewhere")
        (self.root / "held-elsewhere").mkdir()
        for name in ("unit", "held"):
            link_folder(self.root / f"{name}-elsewhere", self.first.data / name)
        states = {row["collection"]: row["state"] for row in self.first.status()["collections"]}
        self.assertEqual(states, {"unit": "could not be read", "held": "local only"})
        with self.assertRaisesRegex(ValueError, "leaves the data folder"):
            self.first.publish("unit")

    def test_the_file_list_is_the_same_on_every_system(self):
        kept = {}

        def keep(project, *args):
            if args[0] == "add":
                kept["list"] = (project / args[1] / dv.MANIFEST).read_bytes()
            fake_dvc(project, *args)

        self.first.run = keep
        self.first.publish("unit")
        self.assertNotIn(b"\r", kept["list"])

    def test_an_interrupted_update_leaves_no_partial_file(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        second, real, calls = self.computer("two"), Path.rename, []

        def full_disk(path, target):
            if "newest" in path.parts:
                calls.append(path)
                if len(calls) == 2:
                    raise OSError("disk full")
            return real(path, target)

        with mock.patch.object(dv.Path, "rename", full_disk), self.assertRaises(OSError):
            second.update("unit")
        self.assertEqual(second.update("unit")["added"], 1)
        self.assertEqual(second.status()["collections"][0]["state"], "matches newest version")

    def test_push_sends_every_version_and_names_what_it_cannot(self):
        old = self.first.publish("unit")
        self.write(self.first, "photos/c.jpg", b"c")
        self.first.publish("unit")
        self.assertEqual(len(self.first.status()["collections"][0]["not_in_store"]), 2)
        second = self.computer("two")
        self.assertEqual(len([r for r in second.push(["unit"]) if "problem" in r]), 2)
        self.assertEqual(len(self.first.push([])), 2)
        self.assertEqual(self.first.status()["collections"][0]["not_in_store"], [])
        self.assertEqual(second.restore("unit", old["version"])["files"], 2)
        with self.assertRaisesRegex(ValueError, "unknown collection"):
            self.first.push(["untt"])

    def change(self, edit) -> None:
        book = json.loads(self.records.read_text("utf-8"))
        edit(book)
        self.records.write_text(json.dumps(book), "utf-8")

    def test_withdrawn_rights_stop_every_way_out(self):
        self.first.publish("unit")
        self.change(lambda book: book["collections"]["unit"].update(scope="local-only"))
        for action in (self.first.publish, self.first.merge, lambda name: self.first.push([name])):
            with self.assertRaisesRegex(ValueError, "stays on this computer"):
                action("unit")
        self.assertEqual(self.first.push([]), [])
        self.assertEqual(list(self.drive.iterdir()), [])

    def test_files_that_dvc_skips_are_never_recorded(self):
        def lossy(project, *args):
            if args[0] == "add":
                (project / args[1] / "photos/b.jpg").unlink()
            fake_dvc(project, *args)

        self.first.run = lossy
        with self.assertRaisesRegex(ValueError, "did not save every file"):
            self.first.publish("unit")
        self.assertEqual(dv.load(self.records)["versions"], [])

    def test_the_same_files_saved_on_two_computers_are_one_version(self):
        self.first.publish("unit")
        self.change(lambda book: book["versions"].append(dict(book["versions"][0], created="x")))
        self.assertEqual(self.first.status()["collections"][0]["state"], "matches newest version")
        self.change(lambda book: book["versions"][1].update(dvc_md5="0" * 32 + ".dir"))
        with self.assertRaisesRegex(ValueError, "share a name"):
            dv.load(self.records)

    def test_unsafe_records_are_refused(self):
        self.first.publish("unit")
        good = self.records.read_text("utf-8")
        for path in ("/Windows/Temp", "C:evil", ".", "", "../x", "a/../../b", "a\\b"):
            with self.subTest(path), self.assertRaises(ValueError):
                self.change(lambda book, p=path: book["collections"]["unit"].update(path=p))
                dv.load(self.records)
            self.records.write_text(good, "utf-8")
        self.change(lambda book: book["versions"][0].update(version="../../../escaped"))
        with self.assertRaisesRegex(ValueError, "invalid version name"):
            self.first.restore("unit")

    def test_going_back_to_old_files_makes_a_version_that_can_be_named(self):
        first = self.first.publish("unit")
        self.write(self.first, "photos/c.jpg", b"c")
        self.first.publish("unit")
        (self.first.data / "unit/photos/c.jpg").unlink()
        third = self.first.publish("unit", allow_removals=True)
        self.assertNotEqual(first["version"], third["version"])
        for entry in (first, third):
            self.assertEqual(
                self.first.restore("unit", entry["version"])["version"], entry["version"]
            )

    def test_a_running_publish_and_the_checkout_are_protected(self):
        self.first.publish("unit")
        with self.first.lock(), self.assertRaisesRegex(ValueError, "another data action"):
            self.first.publish("unit")
        with self.assertRaisesRegex(ValueError, "code checkout"):
            self.first.restore("unit", into=dv.ROOT / "private-copy")

    def test_status_checks_restored_files_and_the_store(self):
        self.first.publish("unit")
        self.first.push(["unit"])
        second = self.computer("two")
        copy = Path(second.restore("unit")["into"])
        state = lambda: second.status()["collections"][0]["state"]  # noqa: E731
        self.assertEqual(state(), "newest version restored")
        (copy / "photos/a.jpg").unlink()
        self.assertEqual(state(), "restored copy was changed")
        self.drive.rename(self.drive.with_name("unplugged"))
        self.assertIn("missing", second.status()["warnings"][0])
        with self.assertRaisesRegex(ValueError, "missing or not connected"):
            self.first.push(["unit"])
        self.assertFalse(self.drive.exists())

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


class RandomWorkTests(unittest.TestCase):
    """Random work on three computers that share Git and the store."""

    def test_no_file_is_lost_and_every_computer_settles(self):
        for seed in range(6):
            with self.subTest(seed=seed), TemporaryDirectory() as folder:
                self.work(Path(folder), Random(seed))

    def work(self, root: Path, pick: Random) -> None:
        book = {"path": "unit", "scope": dv.SHARED, "types": [".jpg"], "rights": "authored"}
        book = {"format": dv.FORMAT, "collections": {"unit": book}, "versions": []}
        self.stores = []
        for name in ("one", "two", "three"):
            (root / name).mkdir()
            (root / f"{name}.json").write_text(json.dumps(book), "utf-8")
            self.stores.append(dv.Store(root / name, root / f"{name}.json", fake_dvc))
            self.stores[-1].set_remote(root / "store")
        written, replaced = set(), set()
        for number in range(22):
            store = pick.choice(self.stores)
            act = pick.choice(["write", "write", "write", "rename", "lose note", "pull", "follow"])
            if act == "write":
                folder = store.data / "unit"
                name = pick.choice(["a.jpg", "A.JPG", "sub/b.jpg", "Sub/c.jpg"])
                # Linux could hold both spellings in one folder. The tool refuses that.
                (name,) = dv.respell([name], dv.inventory(folder) if folder.is_dir() else [])
                path = folder / name
                if path.exists():
                    replaced.add(path.read_text())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f"photo {number}")
                written.add(f"photo {number}")
            elif act == "rename" and (photos := sorted((store.data / "unit").rglob("*.jpg"))):
                if not (target := photos[0].with_name(photos[0].name.swapcase())).exists():
                    photos[0].rename(target)
            elif act == "lose note":
                store.bases.unlink(missing_ok=True)
            elif act == "pull":
                self.pull(store)
            elif act == "follow":
                self.follow(store)
        for _ in range(12):
            for store in self.stores:
                self.pull(store)
                self.follow(store)
        for store in self.stores:
            photos = {p.read_text() for p in (store.data / "unit").rglob("*") if p.is_file()}
            self.assertLessEqual(written - replaced, photos)
            self.assertFalse(self.follow(store))

    def pull(self, store: dv.Store) -> None:
        """Git brings the records of the others. A conflict keeps both entries."""
        book = json.loads(store.records.read_text("utf-8"))
        for other in self.stores:
            for entry in json.loads(other.records.read_text("utf-8"))["versions"]:
                if entry not in book["versions"]:
                    book["versions"].append(entry)
        store.records.write_text(json.dumps(book), "utf-8")

    def follow(self, store: dv.Store) -> bool:
        """Do what status advises. False when there is nothing left to do."""
        state = store.status()["collections"][0]["state"]
        steps = {
            "no version yet": [store.publish],
            "changed since newest version": [store.publish],
            "diverged: merge needed": [partial(store.merge, keep_both=True)],
            "not on this computer": [store.update],
            "older than newest version": [store.update],
            "files of newest version are missing": [store.update],
            "own work, not based on newest version": [store.update, store.publish],
        }.get(state, [])
        for step in steps:
            try:
                step("unit")
            except ValueError:
                continue
            store.push(["unit"])
            return True
        self.assertEqual(steps, [], f"no way out of: {state}")
        return False


@unittest.skipUnless(os.environ.get("MENUAR_TEST_DVC"), "set MENUAR_TEST_DVC=1 to run real DVC")
class RealDvcTests(DataVersionTests):
    run_dvc = staticmethod(dv.dvc)


if __name__ == "__main__":
    unittest.main()
