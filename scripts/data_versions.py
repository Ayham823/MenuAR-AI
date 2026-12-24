"""Version large private data with DVC and check every file with SHA-256.

DVC stores the bytes by content, so a new version uploads only changed files. Git keeps one small
append-only record per version in ``configs/data-versions.json``: a digest over every file's
SHA-256, the file count, the size and the DVC address. File names and bytes stay private.

Examples:
  python -m scripts.data_versions status
  python -m scripts.data_versions remote "G:/My Drive/MenuAR-AI/dvc-store"
  python -m scripts.data_versions publish playground-trials
  python -m scripts.data_versions push
  python -m scripts.data_versions restore playground-trials
  python -m scripts.data_versions update playground-trials
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Iterable
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from platform import node

from scripts.data_catalog import DATABASE, WEIGHTS
from scripts.resume import uv_command
from scripts.sync_data import DATA, ROOT, inventory

RECORDS = ROOT / "configs" / "data-versions.json"
FORMAT = "menuar.data-versions.v1"
MANIFEST = "MANIFEST.json"
DVC = ("dvc==3.67.1", "2026-12-22")  # version, and the date that also fixes its dependencies
SHARED = "private-team"
SCOPES = {SHARED, "local-only"}
VERSION = re.compile(r"\d{4}-\d{2}-\d{2}-([0-9a-f]{12})(-\d+)?")
FOLDER = re.compile(r"[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*")
# One word of a name. Food words that end in "key" are fine.
SECRET = re.compile(
    "secret|token|passw|passphrase|credential|oauth|kubeconfig"
    "|(?<!mon|tur|don|his)keys?(file|store|ring|id)?$"
    "|^(env|pwd|auth|account|identity|rsa|ssh|otp|totp|mnemonic)s?$"
)
SECRET_PAIR = re.compile("\\b((recovery|backup) (code|phrase)|seed phrase)s?\\b")
MEDIA = {".jpg", ".jpeg", ".png", ".webp", ".glb", ".ply", ".usdz"}  # cookie-01.jpg is food


class Damaged(ValueError):
    """Stored bytes do not match their record."""


class Edited(ValueError):
    """A restored copy has local edits, which are kept."""


def load(path: Path = RECORDS) -> dict:
    """Read and validate the version records."""
    book = json.loads(path.read_text("utf-8"))
    if book["format"] != FORMAT:
        raise ValueError("unknown data version format")
    for name, item in book["collections"].items():
        if not re.fullmatch("[a-z0-9-]+", name) or item["scope"] not in SCOPES:
            raise ValueError(f"invalid collection: {name}")
        if not item["rights"].strip() or not FOLDER.fullmatch(item["path"]):
            raise ValueError(f"collection needs rights and a path in the data folder: {name}")
        types = item.get("types")
        if item["scope"] == SHARED and not (types and isinstance(types, list)):
            raise ValueError(f"a shared collection needs its allowed file types: {name}")
    known: dict[str, str] = {}
    unique: dict[str, dict] = {}
    for entry in book["versions"]:
        name = entry["collection"]
        if name not in book["collections"]:
            raise ValueError(f"unregistered collection: {name}")
        if any(known.get(parent) != name for parent in entry["parents"]):
            raise ValueError(f"unknown parent: {entry['version']}")
        if not re.fullmatch("[0-9a-f]{64}", entry["manifest_sha256"]) or not re.fullmatch(
            "[0-9a-f]{32}[.]dir", entry["dvc_md5"]
        ):
            raise ValueError(f"invalid digest: {entry['version']}")
        named = VERSION.fullmatch(entry["version"])
        if not named or named[1] != entry["manifest_sha256"][:12]:
            raise ValueError(f"invalid version name: {entry['version']!r}")
        same = unique.get(entry["version"])
        if same is None:
            unique[entry["version"]] = entry
        elif any(same[key] != entry[key] for key in ("collection", "manifest_sha256", "dvc_md5")):
            raise ValueError(f"two different versions share a name: {entry['version']}")
        else:
            # Two computers saved identical files on one day. It is one version. Its parents stay
            # versions listed before it, so opposite edits cannot make a circle.
            earlier = list(unique)[: list(unique).index(entry["version"])]
            parents = {*same["parents"], *entry["parents"]}
            same["parents"] = [version for version in earlier if version in parents]
        known[entry["version"]] = name
    book["versions"] = list(unique.values())
    return book


def heads(book: dict, name: str) -> list[dict]:
    """Versions nobody has built on. More than one means two computers diverged."""
    entries = [e for e in book["versions"] if e["collection"] == name]
    used = {parent for e in entries for parent in e["parents"]}
    return [e for e in entries if e["version"] not in used]


def fingerprint(files: dict[str, str]) -> str:
    return sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def difference(old: dict[str, str], new: dict[str, str]) -> dict[str, list[str]]:
    return {
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "changed": sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
    }


def words(text: str) -> list[str]:
    """accessToken.json has the words access, token and json."""
    return [word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", text)]


def secret_name(path: Path) -> bool:
    """Whether a name says it holds a secret. A folder of cookies is food, a cookie file is not."""
    found = words(str(path))
    return (
        any(map(SECRET.search, found))
        or bool(SECRET_PAIR.search(" ".join(found)))
        or bool({"cookie", "cookies"} & {*words(path.name)})
    )


def spelling(path: str) -> str:
    """Windows and macOS treat names that differ only in letter case or Unicode form as one."""
    return unicodedata.normalize("NFC", path).casefold()


def respell(files: Iterable[str], like: Iterable[str] = ()) -> dict[str, str]:
    """Map each name, written the way ``like`` writes it, to the name in ``files``.

    So ``IMG_1.JPG`` on one computer and ``img_1.jpg`` on another are the same file. If ``files``
    itself holds both, each keeps an entry of its own.
    """
    known: dict[str, str] = {}
    for path in like:
        for folder in [path, *(p.as_posix() for p in PurePosixPath(path).parents)]:
            known.setdefault(spelling(folder), folder)
    result: dict[str, str] = {}
    for path in files:
        name = ""
        for part in path.split("/"):
            name = f"{name}/{part}" if name else part
            name = known.setdefault(spelling(name), name)
        if name in result and path == name:
            result[result[name]] = result[name]
        result[path if name in result and path != name else name] = path
    return result


def twins(files: Iterable[str]) -> list[str]:
    """Pairs of file or folder names that Windows or macOS could not keep apart."""
    known: dict[str, str] = {}
    pairs = []
    for path in files:
        for entry in [*(p.as_posix() for p in PurePosixPath(path).parents), path]:
            first = known.setdefault(spelling(entry), entry)
            if first != entry and (pair := f"{first} and {entry}") not in pairs:
                pairs.append(pair)
    return pairs


def renamed(files: dict[str, str], like: Iterable[str]) -> dict[str, str]:
    return {new: files[old] for new, old in respell(files, like).items()}


def ancestry(book: dict, version: str) -> set[str]:
    """A version and every version it was built on."""
    parents = {e["version"]: e["parents"] for e in book["versions"]}
    found, waiting = set(), [version]
    while waiting:
        version = waiting.pop()
        if version not in found:
            found.add(version)
            waiting += parents[version]
    return found


def common_ancestor(book: dict, one: dict, two: dict) -> dict | None:
    """The newest version both came from. None when they never had one in common."""
    both = ancestry(book, one["version"]) & ancestry(book, two["version"])
    return next((e for e in reversed(book["versions"]) if e["version"] in both), None)


def refuse_unsafe(files: dict[str, str], types: list[str]) -> None:
    """Only listed file types enter a shared version. Databases, weights and secrets never do.

    Names that start with a dot are refused too: DVC skips some of them without a word. So are
    names that Windows could not keep apart.
    """
    if pairs := twins(files):
        raise ValueError(f"names differ only in letter case or Unicode form: {', '.join(pairs)}")
    for name in files:
        path = Path(name)
        endings = {ending.lower() for ending in path.suffixes}
        if (
            path.suffix.lower() not in types
            or endings & WEIGHTS
            or any(ending.startswith(tuple(DATABASE)) for ending in endings)
            or any(part.startswith(".") for part in path.parts)
            or (path.suffix.lower() not in MEDIA and secret_name(path))
        ):
            raise ValueError(f"not allowed in a shared version: {name}")
        if spelling(name) == spelling(MANIFEST):
            raise ValueError(f"reserved file name: {name}")


def dvc(project: Path, *args: str) -> None:
    """Run the pinned DVC in its own environment, outside the project's locked one."""
    version, date = DVC
    command = [*uv_command(), "tool", "run", "--python", "3.12", "--exclude-newer", date]
    environment = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONPATH")}
    result = subprocess.run(
        [*command, "--from", version, "dvc", *args, "--quiet"],
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdin=subprocess.DEVNULL,
        env={**environment, "DVC_NO_ANALYTICS": "1", "PYTHONUTF8": "1"},
    )
    if result.returncode:
        raise ValueError(f"dvc {args[0]} failed: {(result.stderr or result.stdout).strip()[-600:]}")


class Store:
    """The DVC project of this computer, inside its private data folder."""

    def __init__(self, data: Path = DATA, records: Path = RECORDS, run=dvc):
        self.data, self.records, self.run = data, records, run
        self.root = data / "dvc"
        self.cache = self.root / "cache"
        self.setting = self.root / "remote.json"
        self.bases = self.root / "bases.json"

    def remote(self) -> Path | None:
        """The store this computer uses. A missing or damaged setting means none is chosen."""
        try:
            return Path(json.loads(self.setting.read_text("utf-8"))["path"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def set_remote(self, path: Path) -> None:
        if not path.parent.is_dir():
            raise ValueError(f"the folder that should hold the store is missing: {path.parent}")
        if path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("keep the store outside the code checkout")
        path.mkdir(exist_ok=True)
        self.root.mkdir(parents=True, exist_ok=True)
        self.setting.write_text(json.dumps({"path": str(path)}, ensure_ascii=False), "utf-8")

    def project(self, folder: Path, cache: Path) -> Path:
        """Write the DVC settings of a project folder; no secrets are involved."""
        settings = folder / ".dvc"
        settings.mkdir(parents=True, exist_ok=True)
        lines = ["[core]", "no_scm = True", "analytics = false", "check_update = false"]
        remote = self.remote()
        if remote:
            lines.append("remote = drive")
        lines += ["[cache]", f"dir = {cache.as_posix()}"]
        if remote:
            lines += ["['remote \"drive\"']", f"url = {remote.as_posix()}"]
        (settings / "config").write_text("\n".join(lines) + "\n", "utf-8")
        return folder

    def source(self, book: dict, name: str) -> Path:
        folder = self.data / book["collections"][name]["path"]
        if not folder.resolve().is_relative_to(self.data.resolve()):
            raise ValueError(f"{name} leaves the data folder")
        return folder

    def shared(self, book: dict, name: str) -> dict:
        """The collection, if it may leave this computer."""
        if name not in book["collections"]:
            raise ValueError(f"unknown collection: {name}")
        item = book["collections"][name]
        if item["scope"] != SHARED:
            raise ValueError(f"{name} stays on this computer: {item['rights']}")
        return item

    @contextmanager
    def lock(self):
        """One action that changes the DVC cache at a time on this computer."""
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "publish.lock"
        try:
            path.touch(exist_ok=False)
        except FileExistsError:
            raise ValueError(f"another data action is running. If none is, remove {path}") from None
        try:
            yield
        finally:
            path.unlink()

    def place(self) -> str:
        return f"{node()}:{self.data.resolve().as_posix()}"

    def saved_bases(self) -> dict:
        try:
            saved = json.loads(self.bases.read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        return saved if isinstance(saved, dict) else {}

    def base(self, book: dict, name: str) -> tuple[str | None, dict[str, str]]:
        """The version this computer's folder was made from, and that version's files.

        A missing or damaged note, or one copied from another computer, counts as unknown.
        Unknown is safe: the next version then has no parent and waits for a merge.
        """
        saved = self.saved_bases().get(name)
        if not isinstance(saved, dict) or saved.get("place") != self.place():
            return None, {}
        if isinstance(files := saved.get("files"), dict):
            for entry in book["versions"]:
                if (entry["collection"], entry["version"]) == (name, saved.get("version")):
                    if fingerprint(files) == entry["manifest_sha256"]:
                        return entry["version"], files
        return None, {}

    def set_base(self, name: str, version: str, files: dict[str, str]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        scratch = self.bases.with_suffix(".tmp")
        note = {"place": self.place(), "version": version, "files": files}
        scratch.write_text(json.dumps({**self.saved_bases(), name: note}, indent=1), "utf-8")
        scratch.replace(self.bases)

    def position(self, book: dict, name: str) -> str:
        """How this computer's folder relates to the newest version."""
        version, before = self.base(book, name)
        files, tips = inventory(self.source(book, name)), heads(book, name)
        same = renamed(files, before)
        if not tips:
            return "new"
        if {fingerprint(files), fingerprint(same)} & {tip["manifest_sha256"] for tip in tips}:
            return "current"
        if version in {tip["version"] for tip in tips}:
            return "missing" if before.keys() - same.keys() else "changed"
        return "older" if self.untouched(book, name, files) else "separate"

    def untouched(self, book: dict, name: str, files: dict[str, str]) -> bool:
        """Whether the folder is exactly a recorded version, with no work of its own.

        It is not when the note says the folder was newer: then someone brought old files back.
        """
        version, before = self.base(book, name)
        digests = {fingerprint(files), fingerprint(renamed(files, before))}
        return any(
            version is None or version in ancestry(book, entry["version"])
            for entry in book["versions"]
            if entry["collection"] == name and entry["manifest_sha256"] in digests
        )

    def in_store(self, entry: dict) -> bool:
        """DVC writes the folder address last, so its presence means a complete upload."""
        remote = self.remote()
        return bool(remote) and address(remote, entry["dvc_md5"]).is_file()

    def in_cache(self, entry: dict) -> bool:
        """Whether this computer's cache holds every byte of a version, as recorded."""
        try:
            listing = json.loads(address(self.cache, entry["dvc_md5"]).read_text("utf-8"))
            held = {item["relpath"]: address(self.cache, item["md5"]) for item in listing}
            files = {path: checksum(found, "sha256") for path, found in held.items()}
            listed = json.loads(held[MANIFEST].read_text("utf-8"))
        except (OSError, ValueError, KeyError, TypeError):
            return False
        files.pop(MANIFEST)
        return files == listed and fingerprint(files) == entry["manifest_sha256"]

    def set_damaged_aside(self) -> int:
        """Move damaged objects out of the cache. DVC would use them again and never repair them."""
        aside = self.root / "damaged" / f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"
        damaged = [
            path
            for path in (self.cache / "files" / "md5").glob("??/*")
            if checksum(path, "md5") != (path.parent.name + path.name).removesuffix(".dir")
        ]
        for path in damaged:
            (aside / path.parent.name).mkdir(parents=True, exist_ok=True)
            path.rename(aside / path.parent.name / path.name)
        return len(damaged)

    def add(self, name: str, folder: Path, files: dict[str, str]) -> dict:
        """Copy these files, with a list of them, into the DVC cache."""
        project = self.project(self.root, self.cache)
        (project / "collections").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=project / "collections") as scratch:
            # A fresh copy each time: nothing in an earlier version can leak into this one.
            work = Path(scratch) / name
            for path in files:
                (work / path).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(folder / path, work / path)
            if inventory(work) != files:
                raise ValueError("files changed while they were being copied; run again")
            # The same line endings everywhere, so the same files get the same DVC address.
            (work / MANIFEST).write_text(
                json.dumps(files, indent=1, sort_keys=True), "utf-8", newline="\n"
            )
            size = sum(p.stat().st_size for p in work.rglob("*") if p.is_file())
            self.run(project, "add", work.relative_to(project).as_posix())
            text = work.with_name(name + ".dvc").read_text("utf-8")
        found = re.search(r"md5: ([0-9a-f]{32}[.]dir)", text)
        if not found:
            raise ValueError("DVC did not record a folder address")
        return {
            "files": len(files),
            "bytes": size,
            "manifest_sha256": fingerprint(files),
            "dvc_md5": found[1],
        }

    def save(self, name: str, folder: Path, files: dict[str, str]) -> dict:
        """Add these files and prove that the cache holds all of them."""
        saved = self.add(name, folder, files)
        if not self.in_cache(saved):
            self.set_damaged_aside()  # DVC keeps an old object, also a damaged one
            saved = self.add(name, folder, files)
            if not self.in_cache(saved):
                raise ValueError("DVC did not save every file; no version was recorded")
        return saved

    def refill(self, book: dict, entry: dict) -> bool:
        """Rebuild the cache of a version from a folder on this computer with exactly its files.

        The names may differ in letter case if the note still has the recorded ones.
        """
        name = entry["collection"]
        version, noted = self.base(book, name)
        copy = self.data / "versions" / name / entry["version"]
        for folder in (self.data / book["collections"][name]["path"], copy):
            try:
                files = inventory(folder)
            except (OSError, ValueError):
                continue
            files.pop(MANIFEST, None)
            if fingerprint(files) == entry["manifest_sha256"]:
                return self.save(name, folder, files)["dvc_md5"] == entry["dvc_md5"]
            if version == entry["version"] and renamed(files, noted) == noted:
                with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                    for recorded, here in respell(files, noted).items():
                        path = Path(scratch) / recorded
                        path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(folder / here, path)
                    return self.save(name, Path(scratch), noted)["dvc_md5"] == entry["dvc_md5"]
        return False

    def record(self, name: str, folder: Path, parents: list[str]) -> tuple[dict, dict]:
        """Save a folder and append its version record."""
        files = inventory(folder)
        if not files:
            raise ValueError(f"nothing to publish in {name}")
        refuse_unsafe(files, self.shared(load(self.records), name)["types"])
        saved = self.save(name, folder, files)
        now = datetime.now(UTC)
        entry = {
            "collection": name,
            "version": f"{now:%Y-%m-%d}-{saved['manifest_sha256'][:12]}",
            "parents": parents,
            "created": f"{now:%Y-%m-%dT%H:%M:%SZ}",
            **saved,
        }
        book = load(self.records)
        if any(e["version"] == entry["version"] for e in book["versions"]):
            # Same bytes as an older version on the same day: keep both points in history.
            entry["version"] += f"-{len(book['versions']) + 1}"
        book["versions"].append(entry)
        scratch_file = self.records.with_suffix(".tmp")
        scratch_file.write_text(json.dumps(book, indent=2, ensure_ascii=False) + "\n", "utf-8")
        load(scratch_file)
        scratch_file.replace(self.records)
        return entry, files

    def publish(self, name: str, allow_removals: bool = False) -> dict:
        """Save the collection's current files as a new version, if anything changed.

        The parent is the version this folder was really made from. Work on an older version, or
        work of another computer, therefore diverges and waits for a merge. It never replaces
        the newest version. Files that vanished from the folder stop the publish.
        """
        with self.lock():
            book = load(self.records)
            self.shared(book, name)
            tips = heads(book, name)
            if len(tips) > 1:
                raise ValueError(f"{name} has diverged; run merge first")
            source = self.source(book, name)
            if not source.is_dir():
                raise ValueError(f"{name} is not on this computer")
            position, files = self.position(book, name), inventory(source)
            if position == "current":
                if fingerprint(files) == tips[0]["manifest_sha256"]:
                    self.set_base(name, tips[0]["version"], files)
                return {**tips[0], "status": "unchanged"}
            if position == "older":
                raise ValueError(f"{name} here is an older version with no new files; run update")
            base, before = self.base(book, name)
            change = difference(before, renamed(files, before))
            if change["removed"] and not allow_removals:
                raise ValueError(
                    f"files of {base} are missing here. Run update to get them back, or publish "
                    f"with --allow-removals to leave them out: {', '.join(change['removed'])}"
                )
            entry, saved = self.record(name, source, [base] if base else [])
            self.set_base(name, entry["version"], saved)
            diverged = len(heads(load(self.records), name)) > 1
        return {
            **entry,
            "status": "published; merge needed" if diverged else "published",
            **{kind: len(paths) for kind, paths in change.items()},
        }

    def update(self, name: str) -> dict:
        """Bring this computer's folder up to the newest version and keep local work.

        A file nobody edited here follows the newest version; its old copy is set aside, never
        deleted. A file edited on both sides stops the update before anything changes.
        """
        with self.lock(), tempfile.TemporaryDirectory(dir=self.root) as scratch:
            book, entry = load(self.records), self.pick(name, None)
            self.shared(book, name)
            source, newest = self.source(book, name), Path(scratch) / "newest"
            theirs = self.fetch(entry, newest)
            mine = inventory(source) if source.is_dir() else {}
            names = respell(theirs, mine)  # name here: name in the newest version
            wanted = {here: theirs[there] for here, there in names.items()}
            before = renamed(self.base(book, name)[1], mine)
            if self.untouched(book, name, mine):
                before = mine
            change = difference(mine, wanted)
            clean = {path for path in mine if mine[path] == before.get(path)}
            clashes = [
                path
                for path in change["changed"]
                if path not in clean and wanted[path] != before.get(path)
            ]
            if clashes:
                raise ValueError(
                    "changed here and in the newest version, so nothing was touched. Rename your "
                    "copy and run update again, or publish and merge: " + ", ".join(clashes)
                )
            replaced = [path for path in change["changed"] if path in clean]
            withdrawn = [path for path in change["removed"] if path in clean]
            kept = mine.keys() - {*withdrawn}
            blocked = [
                path
                for path in change["added"]
                if os.path.lexists(source / path)
                or kept & {parent.as_posix() for parent in PurePosixPath(path).parents}
            ]
            if blocked:
                raise ValueError(
                    "something else has these names, so nothing was touched. Move it away: "
                    + ", ".join(blocked)
                )
            aside = self.data / "versions" / name / f"replaced-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"
            for path in [*replaced, *withdrawn]:
                (aside / path).parent.mkdir(parents=True, exist_ok=True)
                (source / path).rename(aside / path)
            for path in [*change["added"], *replaced]:
                (source / path).parent.mkdir(parents=True, exist_ok=True)
                # A rename on one disk is complete or absent, so no half-written file can stay.
                (newest / names[path]).rename(source / path)
            self.set_base(name, entry["version"], theirs)
        return {
            "collection": name,
            "version": entry["version"],
            "added": len(change["added"]),
            "replaced": len(replaced),
            "withdrawn": len(withdrawn),
            "set_aside_in": str(aside) if replaced or withdrawn else None,
            "own_work_kept": [p for p in change["changed"] + change["removed"] if p not in clean],
        }

    def fetch(self, entry: dict, into: Path) -> dict[str, str]:
        """Recreate one version in a new folder and check every file against its record."""
        if os.path.lexists(into):
            raise ValueError(f"restore needs a new folder: {into}")
        try:
            return self.recreate(entry, into, self.cache)
        except ValueError:
            if not self.set_damaged_aside():
                raise
        try:  # The cache of this computer was damaged. The store may have a good copy.
            return self.recreate(entry, into, self.cache)
        except ValueError:
            self.set_damaged_aside()
            raise

    def recreate(self, entry: dict, into: Path, cache: Path) -> dict[str, str]:
        name = entry["collection"]
        into.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=into.parent, prefix=".restore-") as scratch:
            project = self.pointer(Path(scratch), cache, entry)
            self.run(project, "pull" if self.remote() else "checkout", f"{name}.dvc")
            files = inventory(project / name)
            if MANIFEST not in files:
                raise Damaged(f"the file list is missing: {entry['version']}")
            listed = json.loads((project / name / MANIFEST).read_text("utf-8"))
            files.pop(MANIFEST)
            if files != listed or fingerprint(files) != entry["manifest_sha256"]:
                raise Damaged(f"restored files do not match the record: {entry['version']}")
            (project / name).rename(into)
        return files

    def pointer(self, folder: Path, cache: Path, entry: dict) -> Path:
        """A DVC project that names one recorded version."""
        project, name = self.project(folder, cache), entry["collection"]
        (project / f"{name}.dvc").write_text(
            f"outs:\n- md5: {entry['dvc_md5']}\n  hash: md5\n  path: {name}\n", "utf-8"
        )
        return project

    def pick(self, name: str, version: str | None) -> dict:
        book = load(self.records)
        if version:
            entries = [e for e in book["versions"] if e["collection"] == name]
            found = [e for e in entries if e["version"] == version] or [
                e for e in entries if e["version"].startswith(version)
            ]
        else:
            found = heads(book, name)
            if len(found) > 1:
                raise ValueError(f"{name} has diverged; run merge first, or name a version")
        if len(found) != 1:
            raise ValueError(f"{name}: {len(found)} matching versions; name one exactly")
        return found[0]

    def restore(self, name: str, version: str | None = None, into: Path | None = None) -> dict:
        entry = self.pick(name, version)
        if into and into.resolve().is_relative_to(ROOT.resolve()):
            if not into.resolve().is_relative_to((ROOT / ".local").resolve()):
                raise ValueError("private files stay out of the code checkout")
        target = into or self.data / "versions" / name / entry["version"]
        if into is None and target.is_dir():
            files = inventory(target)
            files.pop(MANIFEST, None)
            if fingerprint(files) != entry["manifest_sha256"]:
                raise Edited(f"local edits found, nothing was changed: {target}")
            status = "already restored"
        else:
            if os.path.lexists(target):
                raise ValueError(f"restore needs a new folder: {target}")
            try:
                files = self.recreate(entry, target, self.cache)
            except ValueError:
                with self.lock():  # A repair moves cache files that a running publish may use.
                    files = self.fetch(entry, target)
            status = "restored"
        return {
            "collection": name,
            "version": entry["version"],
            "status": status,
            "files": len(files),
            "into": str(target),
        }

    def push(self, names: list[str]) -> list[dict]:
        """Send every version the store lacks, then read back with an empty cache.

        The newest version is read back each time, also when it was sent before.
        """
        remote = self.remote()
        if remote is None:
            raise ValueError("choose the store first: data_versions remote FOLDER")
        if not remote.is_dir():
            raise ValueError(f"the store folder is missing or not connected: {remote}")
        book = load(self.records)
        rows = []
        for name in names:
            self.shared(book, name)
        shared = [n for n, item in book["collections"].items() if item["scope"] == SHARED]
        for name in names or shared:
            newest = heads(book, name)
            for entry in [e for e in book["versions"] if e["collection"] == name]:
                sent = self.in_store(entry)
                if sent and entry not in newest:
                    continue
                row = {"collection": name, "version": entry["version"]}
                # Only a complete and undamaged copy may leave this computer.
                held = self.in_cache(entry)
                if not sent and not held:
                    try:
                        with self.lock():
                            held = self.refill(book, entry)
                    except (OSError, ValueError) as error:
                        problem = f"could not rebuild the copy here: {str(error)[:300]}"
                        rows.append({**row, "problem": problem})
                        continue
                if not sent and not held:
                    missing = "not in the store, and no good copy here; push from another computer"
                    rows.append({**row, "problem": missing})
                    continue
                before = objects(remote)
                with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                    area = Path(scratch)
                    if held:
                        send = self.pointer(area / "send", self.cache, entry)
                        try:
                            self.run(send, "push", f"{name}.dvc")
                        except ValueError as error:
                            rows.append({**row, "problem": str(error)[:300]})
                            continue
                    after = objects(remote)
                    try:
                        files = self.recreate(entry, area / "readback", area / "empty-cache")
                    except ValueError as error:
                        rows.append({**row, "problem": f"the store is damaged: {str(error)[:300]}"})
                        continue
                new = after.keys() - before.keys()
                rows.append(
                    {
                        **row,
                        "files_verified": len(files),
                        "new_objects": len(new),
                        "new_bytes": sum(after[key] for key in new),
                    }
                )
        return rows

    def merge(self, name: str, keep_both: bool = False) -> dict:
        """Join two diverged versions. Files that differ are never silently overwritten.

        Compared with the version both came from, a change or removal made on one side is taken.
        A file that both sides changed needs a decision.
        """
        with self.lock(), tempfile.TemporaryDirectory(dir=self.root) as scratch:
            book = load(self.records)
            self.shared(book, name)
            tips = heads(book, name)
            if len(tips) < 2:
                raise ValueError(f"{name} has {len(tips)} newest version(s); merge needs two")
            area = Path(scratch)
            first = self.fetch(tips[0], area / "first")
            second = self.fetch(tips[1], area / "second")
            origin, before = common_ancestor(book, *tips[:2]), {}
            if origin:
                try:
                    before = self.fetch(origin, area / "origin")
                except ValueError:
                    if not keep_both:
                        raise ValueError(
                            f"{origin['version']}, which both came from, is not available, so "
                            "removed files cannot be recognised. Push it from the computer that "
                            "made it, or use --keep-both to keep every file"
                        ) from None
            # Both sides are compared under the names the first one uses.
            names = respell(second, first)
            other = {here: second[there] for here, there in names.items()}
            before = renamed(before, [*first, *other])
            plan = {path: (area / "first" / path, digest) for path, digest in first.items()}
            clashes = []
            for path in sorted(first.keys() | other.keys()):
                one, two, old = first.get(path), other.get(path), before.get(path)
                if one == two or two == old:
                    continue
                theirs = path in other and (area / "second" / names[path], two)
                if one != old:
                    clashes.append(path)
                    if path in first and theirs:
                        copy = PurePosixPath(path)
                        label = f"{copy.stem}.from-{tips[1]['version']}{copy.suffix}"
                        path = copy.with_name(label).as_posix()
                        if spelling(path) in map(spelling, {*first, *other}):
                            raise ValueError(f"cannot keep both copies: {path} exists")
                if theirs:
                    plan[path] = theirs
                elif one == old:
                    del plan[path]  # removed on purpose there, untouched here
            if clashes and not keep_both:
                raise ValueError(
                    "both computers changed these files, or one removed what the other changed; "
                    "use --keep-both to save every copy: " + ", ".join(clashes)
                )
            joined = area / "joined"
            for path, (found, _) in plan.items():
                (joined / path).parent.mkdir(parents=True, exist_ok=True)
                found.rename(joined / path)
            expected = {path: digest for path, (_, digest) in plan.items()}
            if inventory(joined) != expected:
                raise ValueError("the merged files do not match the plan; nothing was recorded")
            entry, files = self.record(name, joined, [tip["version"] for tip in tips[:2]])
        return {
            **entry,
            "kept_both": clashes,
            "removed": sorted(before.keys() - files.keys()),
            "still_diverged": len(tips) > 2,
        }

    def status(self) -> dict:
        """Compare this computer with the records. Reads only."""
        book = load(self.records)
        rows, known = [], {"dvc", "versions", "catalog", "scratch"}
        for name, item in book["collections"].items():
            source, tips = self.data / item["path"], heads(book, name)
            known.add(Path(item["path"]).parts[0])
            state, problem = (
                "not on this computer" if tips else "nothing here and no version yet",
                "",
            )
            copies = [self.data / "versions" / name / tip["version"] for tip in tips]
            try:
                if source.is_dir():
                    if item["scope"] != SHARED:
                        state = "local only"
                    else:
                        state = STATES[self.position(book, name)]
                elif tips and all(copy.is_dir() for copy in copies):
                    whole = all(
                        contents(copy) == tip["manifest_sha256"]
                        for copy, tip in zip(copies, tips, strict=True)
                    )
                    state = "newest version restored" if whole else "restored copy was changed"
            except (OSError, ValueError) as error:
                state, problem = "could not be read", str(error)[:300]
            entries = [e for e in book["versions"] if e["collection"] == name]
            rows.append(
                {
                    "collection": name,
                    "scope": item["scope"],
                    "state": "diverged: merge needed" if len(tips) > 1 and not problem else state,
                    "problem": problem,
                    "newest": [t["version"] for t in tips],
                    "not_in_store": [
                        e["version"]
                        for e in entries
                        if item["scope"] == SHARED and not self.in_store(e)
                    ],
                }
            )
        folders = (
            sorted(p.name for p in self.data.iterdir() if p.is_dir()) if self.data.is_dir() else []
        )
        remote = self.remote()
        return {
            "collections": rows,
            "undecided_folders": [f for f in folders if f not in known],
            "store": str(remote) if remote else None,
            "warnings": drive_warnings(remote),
        }


STATES = {
    "new": "no version yet",
    "current": "matches newest version",
    "changed": "changed since newest version",
    "missing": "files of newest version are missing",
    "older": "older than newest version",
    "separate": "own work, not based on newest version",
}


def contents(copy: Path) -> str:
    """Digest of a restored copy without its file list."""
    files = inventory(copy)
    files.pop(MANIFEST, None)
    return fingerprint(files)


def address(root: Path, digest: str) -> Path:
    """Where DVC keeps an object. The list of files of a version is an object too."""
    return root / "files" / "md5" / digest[:2] / digest[2:]


def checksum(path: Path, kind: str) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, kind).hexdigest()


def objects(remote: Path) -> dict[str, int]:
    return {
        path.relative_to(remote).as_posix(): path.stat().st_size
        for path in remote.rglob("*")
        if path.is_file()
    }


def drive_warnings(remote: Path | None) -> list[str]:
    """A copy on a mounted Drive is only uploaded once the Drive app has synced it."""
    if remote is None:
        return ["No store chosen on this computer. Run: data_versions remote FOLDER"]
    if not remote.is_dir():
        return [f"The store folder is missing or its drive is not connected: {remote}"]
    local = os.environ.get("LOCALAPPDATA")
    client = Path(local) / "Google" / "DriveFS" if local else None
    if client is None or not client.is_dir() or remote.drive.upper() in {"", "C:"}:
        return []
    notes = ["Copies on this drive count as uploaded only after Google Drive finishes syncing."]
    if (client / "user-paused").exists():
        notes.insert(0, "Google Drive syncing is paused on this computer: nothing is uploaded.")
    return notes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="compare this computer with the recorded versions")
    commands.add_parser("remote", help="choose the store folder").add_argument("path", type=Path)
    new = commands.add_parser("publish", help="save a new version")
    new.add_argument("collection")
    new.add_argument(
        "--allow-removals", action="store_true", help="leave out files that are gone here"
    )
    commands.add_parser("push", help="send versions and read them back").add_argument(
        "collection", nargs="*"
    )
    again = commands.add_parser("restore", help="recreate a version in a new folder")
    again.add_argument("collection")
    again.add_argument("--version")
    again.add_argument("--into", type=Path)
    commands.add_parser(
        "update", help="bring this computer's folder up to the newest version"
    ).add_argument("collection")
    join = commands.add_parser("merge", help="join two diverged versions")
    join.add_argument("collection")
    join.add_argument("--keep-both", action="store_true")
    args = parser.parse_args()
    store = Store()
    try:
        if args.command == "status":
            result = store.status()
        elif args.command == "remote":
            store.set_remote(args.path)
            result = {"store": str(args.path), "warnings": drive_warnings(args.path)}
        elif args.command == "publish":
            result = store.publish(args.collection, args.allow_removals)
        elif args.command == "push":
            result = {
                "pushed": store.push(args.collection),
                "warnings": drive_warnings(store.remote()),
            }
        elif args.command == "restore":
            result = store.restore(args.collection, args.version, args.into)
        elif args.command == "update":
            result = store.update(args.collection)
        else:
            result = store.merge(args.collection, args.keep_both)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"NOT OK: {error}\n")
    if args.json or args.command != "status":
        print(json.dumps(result, indent=2, ensure_ascii=False))
        rows = [*result.get("pushed", []), *result.get("collections", [])]
        raise SystemExit(int(any(row.get("problem") for row in rows)))
    for row in result["collections"]:
        print(f"{row['collection']:<20} {row['state']:<38} {', '.join(row['newest'])}")
        if row["problem"]:
            print(f"{'':<20} {row['problem']}")
        if row["not_in_store"]:
            print(f"{'':<20} not in the store: {', '.join(row['not_in_store'])}")
    print(f"Store: {result['store'] or 'not chosen'}")
    for folder in result["undecided_folders"]:
        print(f"Needs a decision: {folder}")
    for note in result["warnings"]:
        print(f"Note: {note}")
    raise SystemExit(int(any(row["problem"] for row in result["collections"])))


if __name__ == "__main__":
    sys.exit(main())
