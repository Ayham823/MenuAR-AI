"""Prepare and verify a portable copy of the authored recovery fixture."""

import argparse
import json
import os
import re
import sqlite3
import stat
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from pathlib import Path
from shutil import copyfileobj, disk_usage
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Annotated, Literal
from zipfile import ZIP_STORED, BadZipFile, ZipFile

from pydantic import Field

from backend.backup import (
    MANIFEST,
    MAX_ARTIFACTS,
    MAX_BYTES,
    MAX_MANIFEST_BYTES,
    BackupError,
    Manifest,
    _load_manifest,
    _read,
    restore_backup,
)
from backend.errors import Fault
from backend.schemas import Command, Digest

CATALOG = "DRIVE-CATALOG.json"
PROFILE = "menuar.drive-authored.v1"
DATABASE = "menuar.sqlite3"
MAX_ARCHIVE_BYTES = MAX_BYTES + 1024**2
GIT_ID = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
DIGEST = re.compile(r"[a-f0-9]{64}")


class Catalog(Command):
    profile: Literal["menuar.drive-authored.v1"] = PROFILE
    created_at: Annotated[str, Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")]
    source_commit: GIT_ID
    source_tree: GIT_ID
    archive: Annotated[str, Field(pattern=r"^menuar-authored-[a-f0-9]{64}\.zip$")]
    archive_sha256: Digest
    archive_bytes: Annotated[int, Field(ge=1, le=MAX_ARCHIVE_BYTES)]
    snapshot_manifest_sha256: Digest
    artifacts: Annotated[int, Field(ge=0, le=MAX_ARTIFACTS)]


def _archive_name(digest: str) -> str:
    return f"menuar-authored-{digest}.zip"


def _members(manifest: Manifest) -> dict[str, int]:
    return {DATABASE: manifest.database.size_bytes} | {
        f"blobs/{pin.id}": pin.size_bytes for pin in manifest.blobs
    }


def _write_archive(backup: Path, archive: Path, manifest: Manifest) -> None:
    with ZipFile(archive, "x", compression=ZIP_STORED, allowZip64=False) as bundle:
        for name in (MANIFEST, *_members(manifest)):
            bundle.write(backup / name, name)


def _stage(bundle: ZipFile, stage: Path, catalog: Catalog) -> None:
    entries = bundle.infolist()
    names = {entry.filename for entry in entries}
    if (
        len(entries) != len(names)
        or len(entries) != catalog.artifacts + 2
        or MANIFEST not in names
        or any(
            entry.filename != entry.orig_filename
            or entry.compress_type != ZIP_STORED
            or entry.compress_size != entry.file_size
            or entry.flag_bits & 1
            or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)
            or entry.is_dir()
            for entry in entries
        )
    ):
        raise BackupError("drive_archive_members_invalid")
    source_manifest = bundle.getinfo(MANIFEST)
    if not 0 < source_manifest.file_size <= MAX_MANIFEST_BYTES:
        raise BackupError("drive_manifest_size_invalid")
    (stage / "blobs").mkdir()
    (stage / MANIFEST).write_bytes(bundle.read(source_manifest))
    manifest = _load_manifest(stage, catalog.snapshot_manifest_sha256)
    members = _members(manifest)
    if names != {MANIFEST, *members} or any(
        bundle.getinfo(name).file_size != size for name, size in members.items()
    ):
        raise BackupError("drive_archive_inventory_mismatch")
    if disk_usage(stage).free < manifest.bytes:
        raise BackupError("drive_scratch_space_insufficient")
    for name in members:
        with bundle.open(name) as source, (stage / name).open("xb") as target:
            copyfileobj(source, target, length=64 * 1024)


def verify(
    catalog_path: Path, archive: Path, expected: str, destination: Path | None = None
) -> dict:
    """Verify both immutable layers and restore to a fresh directory."""
    started = monotonic()
    raw_catalog = _read(catalog_path, MAX_MANIFEST_BYTES)
    if not DIGEST.fullmatch(expected) or sha256(raw_catalog).hexdigest() != expected:
        raise BackupError("drive_catalog_digest_mismatch")
    catalog = Catalog.model_validate_json(raw_catalog)
    if (
        raw_catalog != catalog.model_dump_json().encode("utf-8") + b"\n"
        or catalog.archive != _archive_name(catalog.archive_sha256)
        or archive.name != catalog.archive
        or not stat.S_ISREG(archive.lstat().st_mode)
        or archive.is_junction()
    ):
        raise BackupError("drive_catalog_or_archive_invalid")
    with archive.open("rb") as file, TemporaryDirectory(prefix="menuar-drive-verify-") as tmp:
        if (
            os.fstat(file.fileno()).st_size != catalog.archive_bytes
            or file_digest(file, "sha256").hexdigest() != catalog.archive_sha256
        ):
            raise BackupError("drive_archive_digest_mismatch")
        file.seek(0)
        work = Path(tmp)
        stage = work / "incoming"
        stage.mkdir()
        with ZipFile(file) as bundle:
            _stage(bundle, stage, catalog)
        target = destination if destination is not None else work / "verified"
        manifest = restore_backup(stage, target, catalog.snapshot_manifest_sha256)
    return {
        "status": "restored" if destination is not None else "verified",
        "archive": catalog.archive,
        "catalog_sha256": expected,
        "archive_sha256": catalog.archive_sha256,
        "archive_bytes": catalog.archive_bytes,
        "snapshot_manifest_sha256": catalog.snapshot_manifest_sha256,
        "database_sha256": manifest.database.sha256,
        "artifacts_verified": len(manifest.blobs),
        "elapsed_seconds": round(monotonic() - started, 6),
    }


def _publish(snapshot: Path, receipt: dict, root: Path, tree: str) -> dict:
    """Publish a catalog only after the candidate ZIP passes a clean restore."""
    digest = receipt["manifest_sha256"]
    manifest = _load_manifest(snapshot, digest)
    root.mkdir()
    pending = root / ".snapshot.pending"
    _write_archive(snapshot, pending, manifest)
    with pending.open("rb") as file:
        archive_sha = file_digest(file, "sha256").hexdigest()
    archive = root / _archive_name(archive_sha)
    pending.rename(archive)
    catalog = Catalog(
        created_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        source_commit=receipt["code_revision"],
        source_tree=tree,
        archive=archive.name,
        archive_sha256=archive_sha,
        archive_bytes=archive.stat().st_size,
        snapshot_manifest_sha256=digest,
        artifacts=len(manifest.blobs),
    )
    raw_catalog = catalog.model_dump_json().encode("utf-8") + b"\n"
    expected = sha256(raw_catalog).hexdigest()
    with TemporaryDirectory(prefix="menuar-drive-publish-") as tmp:
        candidate = Path(tmp) / CATALOG
        candidate.write_bytes(raw_catalog)
        verified = verify(candidate, archive, expected)
    with (root / CATALOG).open("xb") as stream:
        stream.write(raw_catalog)
    return verified


def build(root: Path) -> dict:
    from backend.stage08_demo import drill

    root = root.absolute()
    if os.path.lexists(root) or not root.parent.is_dir():
        raise BackupError("drive_destination_requires_new_directory")
    with TemporaryDirectory(prefix="menuar-drive-build-") as tmp:
        fixture = Path(tmp) / "fixture"
        receipt = drill(fixture)
        tree = check_output(
            ["git", "rev-parse", f"{receipt['code_revision']}^{{tree}}"], text=True
        ).strip()
        return _publish(fixture / "backup", receipt, root, tree)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    commands.add_parser("build").add_argument("directory", type=Path)
    for operation in ("verify", "restore"):
        command = commands.add_parser(operation)
        command.add_argument("catalog", type=Path)
        command.add_argument("archive", type=Path)
        command.add_argument("--catalog-sha256", required=True)
        if operation == "restore":
            command.add_argument("--into", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.operation == "build":
            result = build(args.directory)
        else:
            result = verify(
                args.catalog, args.archive, args.catalog_sha256, getattr(args, "into", None)
            )
    except (OSError, ValueError, sqlite3.Error, BadZipFile, Fault) as error:
        parser.exit(
            1, (str(error) if isinstance(error, BackupError) else "drive_handoff_failed") + "\n"
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
