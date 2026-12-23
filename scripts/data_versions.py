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
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from scripts.data_catalog import classify
from scripts.sync_data import DATA, ROOT, inventory

RECORDS = ROOT / "configs" / "data-versions.json"
FORMAT = "menuar.data-versions.v1"
MANIFEST = "MANIFEST.json"
DVC = ("dvc==3.67.1", "2026-12-22")  # version, and the date that also fixes its dependencies
SHARED = "private-team"
SCOPES = {SHARED, "local-only"}
SECRET = re.compile(r"(^|[._-])(env|token|secret|credential|identity|password)s?([._-]|$)", re.I)


def load(path: Path = RECORDS) -> dict:
    """Read and validate the version records."""
    book = json.loads(path.read_text("utf-8"))
    if book["format"] != FORMAT:
        raise ValueError("unknown data version format")
    for name, item in book["collections"].items():
        if not re.fullmatch("[a-z0-9-]+", name) or item["scope"] not in SCOPES:
            raise ValueError(f"invalid collection: {name}")
        if not item["rights"].strip() or Path(item["path"]).is_absolute() or ".." in item["path"]:
            raise ValueError(f"collection needs rights and a path in the data folder: {name}")
    known: dict[str, str] = {}
    for entry in book["versions"]:
        name = entry["collection"]
        if entry["version"] in known or name not in book["collections"]:
            raise ValueError(f"duplicate or unregistered version: {entry['version']}")
        if any(known.get(parent) != name for parent in entry["parents"]):
            raise ValueError(f"unknown parent: {entry['version']}")
        if not re.fullmatch("[0-9a-f]{64}", entry["manifest_sha256"]) or not re.fullmatch(
            "[0-9a-f]{32}[.]dir", entry["dvc_md5"]
        ):
            raise ValueError(f"invalid digest: {entry['version']}")
        known[entry["version"]] = name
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


def refuse_unsafe(files: dict[str, str]) -> None:
    """Live databases, model weights and secrets never enter a shared version."""
    for name in files:
        path = Path(name)
        if classify(path) in {"runtime", "weights"} or SECRET.search(path.name):
            raise ValueError(f"not allowed in a shared version: {name}")
        if name == MANIFEST:
            raise ValueError(f"reserved file name: {name}")


def _uv() -> list[str]:
    if found := shutil.which("uv"):
        return [found]
    for python in ("python", "py"):
        if (found := shutil.which(python)) and not subprocess.run(
            [found, "-m", "uv", "--version"], capture_output=True
        ).returncode:
            return [found, "-m", "uv"]
    raise ValueError("uv is needed to run the pinned DVC tool")


def dvc(project: Path, *args: str) -> None:
    """Run the pinned DVC in its own environment, outside the project's locked one."""
    version, date = DVC
    command = [*_uv(), "tool", "run", "--python", "3.12", "--exclude-newer", date]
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

    def remote(self) -> Path | None:
        if not self.setting.is_file():
            return None
        return Path(json.loads(self.setting.read_text("utf-8"))["path"])

    def set_remote(self, path: Path) -> None:
        if not path.parent.is_dir():
            raise ValueError(f"the folder that should hold the store is missing: {path.parent}")
        if path.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError("keep the store outside the code checkout")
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
        return self.data / book["collections"][name]["path"]

    def record(self, name: str, folder: Path, parents: list[str]) -> dict:
        """Copy a folder into the DVC project and append its version record."""
        files = inventory(folder)
        if not files:
            raise ValueError(f"nothing to publish in {name}")
        refuse_unsafe(files)
        digest = fingerprint(files)
        project = self.project(self.root, self.cache)
        (project / "collections").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=project / "collections") as scratch:
            # A fresh copy each time: nothing in an earlier version can leak into this one.
            work = Path(scratch) / name
            shutil.copytree(folder, work)
            if inventory(work) != files:
                raise ValueError("files changed while they were being copied; run again")
            (work / MANIFEST).write_text(json.dumps(files, indent=1, sort_keys=True), "utf-8")
            size = sum(p.stat().st_size for p in work.rglob("*") if p.is_file())
            self.run(project, "add", work.relative_to(project).as_posix())
            text = work.with_name(name + ".dvc").read_text("utf-8")
        found = re.search(r"md5: ([0-9a-f]{32}[.]dir)", text)
        if not found:
            raise ValueError("DVC did not record a folder address")
        now = datetime.now(UTC)
        entry = {
            "collection": name,
            "version": f"{now:%Y-%m-%d}-{digest[:12]}",
            "parents": parents,
            "created": f"{now:%Y-%m-%dT%H:%M:%SZ}",
            "files": len(files),
            "bytes": size,
            "manifest_sha256": digest,
            "dvc_md5": found[1],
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
        return entry

    def publish(self, name: str) -> dict:
        """Save the collection's current files as a new version, if anything changed."""
        book = load(self.records)
        if name not in book["collections"]:
            raise ValueError(f"unknown collection: {name}")
        item = book["collections"][name]
        if item["scope"] != SHARED:
            raise ValueError(f"{name} stays on this computer: {item['rights']}")
        tips = heads(book, name)
        if len(tips) > 1:
            raise ValueError(f"{name} has diverged; run merge first")
        source = self.source(book, name)
        if not source.is_dir():
            raise ValueError(f"{name} is not on this computer")
        if tips and tips[0]["manifest_sha256"] == fingerprint(inventory(source)):
            return {**tips[0], "status": "unchanged"}
        entry = self.record(name, source, [tips[0]["version"]] if tips else [])
        return {**entry, "status": "published"}

    def fetch(self, entry: dict, into: Path, cache: Path | None = None) -> dict[str, str]:
        """Recreate one version in a new folder and check every file against its record."""
        name = entry["collection"]
        if os.path.lexists(into):
            raise ValueError(f"restore needs a new folder: {into}")
        into.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=into.parent, prefix=".restore-") as scratch:
            project = self.project(Path(scratch), cache or self.cache)
            (project / f"{name}.dvc").write_text(
                f"outs:\n- md5: {entry['dvc_md5']}\n  hash: md5\n  path: {name}\n", "utf-8"
            )
            self.run(project, "pull" if self.remote() else "checkout", f"{name}.dvc")
            files = inventory(project / name)
            listed = json.loads((project / name / MANIFEST).read_text("utf-8"))
            files.pop(MANIFEST)
            if files != listed or fingerprint(files) != entry["manifest_sha256"]:
                raise ValueError(f"restored files do not match the record: {entry['version']}")
            (project / name).rename(into)
        return files

    def pick(self, name: str, version: str | None) -> dict:
        book = load(self.records)
        if version:
            found = [
                e
                for e in book["versions"]
                if e["collection"] == name and e["version"].startswith(version)
            ]
        else:
            found = heads(book, name)
        if len(found) != 1:
            raise ValueError(f"{name}: {len(found)} matching versions; name one exactly")
        return found[0]

    def restore(self, name: str, version: str | None = None, into: Path | None = None) -> dict:
        entry = self.pick(name, version)
        target = into or self.data / "versions" / name / entry["version"]
        if into is None and target.is_dir():
            files = inventory(target)
            files.pop(MANIFEST, None)
            if fingerprint(files) != entry["manifest_sha256"]:
                raise ValueError(f"local edits found, nothing was changed: {target}")
            status = "already restored"
        else:
            files, status = self.fetch(entry, target), "restored"
        return {
            "collection": name,
            "version": entry["version"],
            "status": status,
            "files": len(files),
            "into": str(target),
        }

    def push(self, names: list[str]) -> list[dict]:
        """Send the newest versions to the store, then read them back with an empty cache."""
        remote = self.remote()
        if remote is None:
            raise ValueError("choose the store first: data_versions remote FOLDER")
        book = load(self.records)
        rows = []
        for name in names or list(book["collections"]):
            for entry in heads(book, name):
                before = objects(remote)
                with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                    area = Path(scratch)
                    project = self.project(area / "send", self.cache)
                    (project / f"{name}.dvc").write_text(
                        f"outs:\n- md5: {entry['dvc_md5']}\n  hash: md5\n  path: {name}\n", "utf-8"
                    )
                    self.run(project, "push", f"{name}.dvc")
                    after = objects(remote)
                    files = self.fetch(entry, area / "readback", area / "empty-cache")
                new = after.keys() - before.keys()
                rows.append(
                    {
                        "collection": name,
                        "version": entry["version"],
                        "files_verified": len(files),
                        "new_objects": len(new),
                        "new_bytes": sum(after[key] for key in new),
                    }
                )
        return rows

    def merge(self, name: str, keep_both: bool = False) -> dict:
        """Join two diverged versions. Files that differ are never silently overwritten."""
        tips = heads(load(self.records), name)
        if len(tips) != 2:
            raise ValueError(f"{name} has {len(tips)} newest version(s); merge needs two")
        self.root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.root) as scratch:
            area = Path(scratch)
            first = self.fetch(tips[0], area / "first")
            second = self.fetch(tips[1], area / "second")
            clashes = difference(first, second)["changed"]
            if clashes and not keep_both:
                raise ValueError(
                    "both computers changed these files; use --keep-both to save both copies: "
                    + ", ".join(clashes)
                )
            joined = area / "first"
            (joined / MANIFEST).unlink()
            for path in second:
                target = joined / path
                if path in clashes:
                    target = target.with_name(
                        f"{target.stem}.from-{tips[1]['version']}{target.suffix}"
                    )
                if path in clashes or path not in first:
                    if target.exists():
                        raise ValueError(f"cannot keep both copies: {target.name} exists")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(area / "second" / path, target)
            entry = self.record(name, joined, [tip["version"] for tip in tips])
        return {**entry, "kept_both": clashes}

    def status(self) -> dict:
        """Compare this computer with the records. Reads only."""
        book = load(self.records)
        rows, known = [], {"dvc", "versions", "catalog", "scratch"}
        for name, item in book["collections"].items():
            source, tips = self.source(book, name), heads(book, name)
            known.add(Path(item["path"]).parts[0])
            state = "not on this computer"
            if source.is_dir():
                if item["scope"] != SHARED:
                    state = "local only"
                elif not tips:
                    state = "no version yet"
                elif fingerprint(inventory(source)) in {t["manifest_sha256"] for t in tips}:
                    state = "matches newest version"
                else:
                    state = "changed since newest version"
            rows.append(
                {
                    "collection": name,
                    "scope": item["scope"],
                    "state": "diverged: merge needed" if len(tips) > 1 else state,
                    "newest": [t["version"] for t in tips],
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
            "store_available": bool(remote and remote.parent.is_dir()),
            "warnings": drive_warnings(remote),
        }


def objects(remote: Path) -> dict[str, int]:
    return {
        path.relative_to(remote).as_posix(): path.stat().st_size
        for path in remote.rglob("*")
        if path.is_file()
    }


def drive_warnings(remote: Path | None) -> list[str]:
    """A copy on a mounted Drive is only uploaded once the Drive app has synced it."""
    if remote is None:
        return ["No store chosen: versions exist on this computer only."]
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
    commands.add_parser("publish", help="save a new version").add_argument("collection")
    commands.add_parser("push", help="send versions and read them back").add_argument(
        "collection", nargs="*"
    )
    again = commands.add_parser("restore", help="recreate a version in a new folder")
    again.add_argument("collection")
    again.add_argument("--version")
    again.add_argument("--into", type=Path)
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
            result = store.publish(args.collection)
        elif args.command == "push":
            result = {
                "pushed": store.push(args.collection),
                "warnings": drive_warnings(store.remote()),
            }
        elif args.command == "restore":
            result = store.restore(args.collection, args.version, args.into)
        else:
            result = store.merge(args.collection, args.keep_both)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"NOT OK: {error}\n")
    if args.json or args.command != "status":
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    for row in result["collections"]:
        print(f"{row['collection']:<20} {row['state']:<30} {', '.join(row['newest'])}")
    print(f"Store: {result['store'] or 'not chosen'}")
    for folder in result["undecided_folders"]:
        print(f"Needs a decision: {folder}")
    for note in result["warnings"]:
        print(f"Note: {note}")


if __name__ == "__main__":
    sys.exit(main())
