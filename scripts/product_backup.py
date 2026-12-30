"""Back up, verify or restore the product database and its models. The server may keep running.

  python -m scripts.product_backup create
  python -m scripts.product_backup verify FOLDER
  python -m scripts.product_backup restore FOLDER NEW_FOLDER

A backup holds accounts, photos and models, so it stays private and out of Git. Certificates and
build folders are left out. Restore writes only into a new folder and never over existing data.
"""

import argparse
import json
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from hashlib import file_digest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / ".local" / "product"
BACKUPS = ROOT.parent / "product-backups"
FORMAT = "menuar.product-backup.v1"
NAME = "product.sqlite"


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def rows(database):
    """Tables with their row counts, after SQLite has checked the whole file."""
    with closing(sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True)) as db:
        problem = db.execute("PRAGMA integrity_check").fetchone()[0]
        if problem != "ok":
            raise ValueError(f"The database is damaged: {problem}")
        tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        counts = {
            name: db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            for (name,) in tables.fetchall()
        }
        models = [row[0] for row in db.execute("SELECT id FROM assets ORDER BY id")]
    return counts, models


def create(root=ROOT, backups=BACKUPS):
    source = root / NAME
    if not source.is_file():
        raise ValueError("There is no product database yet")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target, work = backups / stamp, backups / f".{stamp}.part"
    (work / "assets").mkdir(parents=True)
    try:
        # SQLite copies a consistent state while the server goes on writing.
        with (
            closing(sqlite3.connect(source)) as live,
            closing(sqlite3.connect(work / NAME)) as copy,
        ):
            live.backup(copy)
            copy.execute("PRAGMA journal_mode=DELETE")
        counts, models = rows(work / NAME)
        missing = []
        for name in (model + ext for model in models for ext in (".glb", ".usdz")):
            try:
                shutil.copyfile(root / "assets" / name, work / "assets" / name)
            except FileNotFoundError:
                missing.append(name)
        for name in (f"{model}-m.{ext}" for model in models for ext in ("glb", "usdz")):
            # Only a model with a verified size has these.
            if (root / "assets" / name).is_file():
                shutil.copyfile(root / "assets" / name, work / "assets" / name)
        files = {p.relative_to(work).as_posix(): p for p in sorted(work.rglob("*")) if p.is_file()}
        manifest = dict(
            format=FORMAT,
            created=stamp,
            rows=counts,
            missing=missing,
            files={
                name: dict(bytes=path.stat().st_size, sha256=digest(path))
                for name, path in files.items()
            },
        )
        (work / "manifest.json").write_text(json.dumps(manifest, indent=1), "utf-8")
        os.replace(work, target)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return target, manifest


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    if manifest.get("format") != FORMAT:
        raise ValueError("This is not a product backup")
    found = {
        p.relative_to(folder).as_posix()
        for p in folder.rglob("*")
        if not p.is_dir() and p != folder / "manifest.json"
    }
    if found != set(manifest["files"]) or any(p.is_symlink() for p in folder.rglob("*")):
        raise ValueError("Files are missing or were added")
    for name, expected in manifest["files"].items():
        if digest(folder / name) != expected["sha256"]:
            raise ValueError(f"{name} was changed")
    if rows(folder / NAME)[0] != manifest["rows"]:
        raise ValueError("The database rows differ from the backup record")
    return manifest


def restore(folder, target):
    manifest = verify(folder)
    if target.exists():
        raise ValueError("Choose a folder that does not exist yet")
    work = target.with_name(f".{target.name}.part")
    shutil.copytree(folder, work, ignore=shutil.ignore_patterns("manifest.json"))
    for name, expected in manifest["files"].items():
        if digest(work / name) != expected["sha256"]:
            shutil.rmtree(work)
            raise ValueError(f"{name} was damaged during the copy")
    with closing(sqlite3.connect(work / NAME)) as db, db:
        # Old sign-ins must not come back to life with an old copy.
        db.execute("DELETE FROM sessions")
    os.replace(work, target)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("create")
    actions.add_parser("verify").add_argument("folder", type=Path)
    again = actions.add_parser("restore")
    again.add_argument("folder", type=Path)
    again.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "create":
            path, manifest = create()
            print(f"Saved {len(manifest['files'])} files in {path}")
            for name in manifest["missing"]:
                print(f"  missing in the product folder: {name}")
        elif args.action == "verify":
            manifest = verify(args.folder)
            print(f"OK: {len(manifest['files'])} files, created {manifest['created']}")
        else:
            restore(args.folder, args.target)
            print(f"Restored into {args.target}")
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
