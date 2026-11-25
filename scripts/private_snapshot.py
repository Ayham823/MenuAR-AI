"""Back up and restore one local MenuAR run store and selected frozen resources."""
import argparse
from contextlib import closing, contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import tempfile


DATABASE = "jobs.sqlite3"
DATABASE_FILES = {DATABASE, *(DATABASE + suffix for suffix in ("-wal", "-shm", "-journal"))}
FORMAT = "menuar-private-snapshot-v1"


def directory(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Expected a real directory.")
    return path.resolve()


@contextmanager
def new_directory(destination, sources):
    if os.name != "posix":
        raise ValueError("Run this command on a private POSIX filesystem, such as the WSL home directory.")
    destination = Path(destination)
    parent = directory(destination.parent)
    destination = parent / destination.name
    if any(destination == source or source in destination.parents for source in sources):
        raise ValueError("Choose an output outside the source directories.")
    if destination.exists() or destination.is_symlink():
        raise ValueError("The destination must be new.")
    stage = Path(tempfile.mkdtemp(prefix=".menuar-stage-", dir=parent))
    try:
        if stat.S_IMODE(stage.stat().st_mode) != 0o700:
            raise ValueError("The destination filesystem must enforce owner-only permissions.")
        yield stage
        stage.rename(destination)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def inventory(root, *, target=None, exclude=()):
    """Mirror real files/directories and hash their bytes in a single pass."""
    entries = {}
    if target is not None:
        target.mkdir(mode=0o700)

    def visit(folder):
        for path in sorted(folder.iterdir()):
            name = path.relative_to(root).as_posix()
            if name in exclude:
                continue
            mode = path.lstat().st_mode
            copy = target / name if target is not None else None
            if stat.S_ISDIR(mode):
                entries[name] = None
                if copy is not None:
                    copy.mkdir(mode=0o700)
                visit(path)
            elif stat.S_ISREG(mode):
                digest = hashlib.sha256()
                with path.open("rb") as source, (copy.open("xb") if copy else nullcontext()) as out:
                    if copy is not None:
                        os.chmod(copy, 0o600)
                    for block in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(block)
                        if out is not None:
                            out.write(block)
                entries[name] = digest.hexdigest()
            else:
                raise ValueError("Snapshots require regular files and directories. Resolve links or special files first.")

    visit(root)
    return entries


def open_db(root):
    db = root / DATABASE
    if db.is_symlink() or not db.is_file():
        raise ValueError("The run store must contain a regular jobs.sqlite3.")
    return sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=5)


def check_db(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed.")
    if db.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]:
        raise ValueError("Wait for queued and running jobs to finish before taking a snapshot.")
    return db.execute("SELECT count(*) FROM jobs").fetchone()[0]


def backup(store, destination, resources=()):
    store = directory(store)
    selected = {}
    for name, path in resources:
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", name) or name in selected:
            raise ValueError("Resource labels must be unique and contain only letters, digits, underscores or dashes.")
        selected[name] = directory(path)
    sources = [store, *selected.values()]
    if any(a == b or a in b.parents or b in a.parents for i, a in enumerate(sources) for b in sources[i + 1:]):
        raise ValueError("Specify separate, non-overlapping source directories.")
    with new_directory(destination, sources) as stage, closing(open_db(store)) as live:
        version = live.execute("PRAGMA data_version").fetchone()
        jobs = check_db(live)
        payload = stage / "payload"
        payload.mkdir(mode=0o700)
        saved_store = payload / "store"
        original = inventory(store, target=saved_store, exclude=DATABASE_FILES)
        saved_db = saved_store / DATABASE
        with closing(sqlite3.connect(saved_db)) as snapshot:
            os.chmod(saved_db, 0o600)
            live.backup(snapshot)
            snapshot.execute("PRAGMA journal_mode=DELETE")
            check_db(snapshot)
        if original != inventory(store, exclude=DATABASE_FILES) or version != live.execute("PRAGMA data_version").fetchone():
            raise ValueError("The run store changed during the snapshot. Retry when it is idle.")
        if selected:
            (payload / "resources").mkdir(mode=0o700)
        expected = {"store/" + key: value for key, value in original.items()}
        for name, path in selected.items():
            copied = inventory(path, target=payload / "resources" / name)
            if copied != inventory(path):
                raise ValueError("A frozen resource changed during the copy. Retry with a stable directory.")
            expected.update({"resources/" + name + "/" + key: value for key, value in copied.items()})
        entries = inventory(payload)
        # Compare the staged files with the originating hashes before publishing the archive.
        if any(entries[key] != value for key, value in expected.items()):
            raise ValueError("A staged artifact failed verification.")
        manifest = stage / "manifest.json"
        manifest.write_text(json.dumps({"format": FORMAT, "jobs": jobs, "entries": entries}, sort_keys=True), encoding="utf-8")
        os.chmod(manifest, 0o600)
        return jobs


def restore(archive, destination):
    archive = directory(archive)
    manifest = archive / "manifest.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("The archive must contain a regular manifest.")
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict) or metadata.get("format") != FORMAT:
        raise ValueError("Unrecognized snapshot format.")
    with new_directory(destination, [archive]) as stage:
        payload = directory(archive / "payload")
        # Enumerate actual paths rather than trusting names read from the manifest.
        restored = stage / "payload"
        copied = inventory(payload, target=restored)
        if metadata.get("entries") != copied or inventory(restored) != copied:
            raise ValueError("Snapshot verification failed. The restore was discarded.")
        with closing(open_db(directory(restored / "store"))) as db:
            jobs = check_db(db)
        if jobs != metadata.get("jobs"):
            raise ValueError("Snapshot job count does not match the restored store.")
        for item in restored.iterdir():
            item.rename(stage / item.name)
        restored.rmdir()
        return jobs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    save = commands.add_parser("backup")
    save.add_argument("store", type=Path)
    save.add_argument("destination", type=Path)
    save.add_argument("--resource", action="append", nargs=2, default=[], metavar=("LABEL", "DIRECTORY"))
    load = commands.add_parser("restore")
    load.add_argument("archive", type=Path)
    load.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        jobs = backup(args.store, args.destination, args.resource) if args.action == "backup" else restore(args.archive, args.destination)
    except (OSError, sqlite3.Error, ValueError) as exc:
        message = exc.strerror if isinstance(exc, OSError) else str(exc)
        parser.exit(1, f"Snapshot operation failed: {message}\n")
    print(f"{args.action.capitalize()} complete. Jobs: {jobs}.")


if __name__ == "__main__":
    main()
