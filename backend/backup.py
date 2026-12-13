"""Versioned, bounded backup and restore for disposable synthetic stores."""

import os
import sqlite3
import stat
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from shutil import disk_usage
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from backend.database import MIGRATIONS, SCHEMA_VERSION, transaction
from backend.errors import Fault
from backend.schemas import Command, Digest, IDField
from backend.settings import Settings
from backend.storage import SPATIAL_STUDY_MEDIA, ArtifactStore, sync_directory

MAX_BYTES = 64 * 1024**2
MAX_DATABASE_BYTES = 16 * 1024**2
MAX_ARTIFACTS = 128
MAX_MANIFEST_BYTES = 32 * 1024
SNAPSHOT_SECONDS = 15
MANIFEST = "manifest.json"


class BackupError(ValueError):
    """A rejected or incomplete synthetic backup or restore."""


class FilePin(Command):
    sha256: Digest
    size_bytes: Annotated[int, Field(ge=1, le=MAX_DATABASE_BYTES)]


class BlobPin(FilePin):
    id: IDField
    size_bytes: Annotated[int, Field(ge=1, le=8 * 1024**2)]


class Manifest(Command):
    schema_version: Literal[1] = 1
    purpose: Literal["synthetic_restore_drill"] = "synthetic_restore_drill"
    database: FilePin
    blobs: Annotated[tuple[BlobPin, ...], Field(max_length=MAX_ARTIFACTS)]

    @property
    def bytes(self) -> int:
        return self.database.size_bytes + sum(blob.size_bytes for blob in self.blobs)


def _read(path: Path, limit: int) -> bytes:
    try:
        mode = path.lstat().st_mode
        if not stat.S_ISREG(mode) or path.is_junction():
            raise BackupError("invalid_backup_file")
        with path.open("rb") as file:
            data = file.read(limit + 1)
    except OSError as error:
        raise BackupError("backup_file_unavailable") from error
    if not data or len(data) > limit:
        raise BackupError("backup_file_limit")
    return data


def _pin(data: bytes) -> FilePin:
    return FilePin(sha256=sha256(data).hexdigest(), size_bytes=len(data))


def _write(path: Path, data: bytes) -> None:
    with path.open("xb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def _inventory(connection: sqlite3.Connection) -> tuple[BlobPin, ...]:
    if (
        connection.execute(
            "SELECT 1 FROM idempotency WHERE operation = 'p02.triposr.claim.v1' LIMIT 1"
        ).fetchone()
        is not None
    ):
        raise BackupError("backup_comparator_custody_forbidden")
    if (
        connection.execute(
            "SELECT 1 FROM artifacts WHERE media_type = ? LIMIT 1", (SPATIAL_STUDY_MEDIA,)
        ).fetchone()
        is not None
    ):
        raise BackupError("backup_spatial_study_custody_forbidden")
    if connection.execute(
        """SELECT 1 FROM scopes WHERE
           (audience, purpose) NOT IN (('research','development'),('control','administration'))
           LIMIT 1"""
    ).fetchone():
        raise BackupError("backup_scope_forbidden")
    rows = connection.execute(
        "SELECT id,sha256,size_bytes FROM artifacts ORDER BY id LIMIT ?", (MAX_ARTIFACTS + 1,)
    ).fetchall()
    if len(rows) > MAX_ARTIFACTS or len({row[0] for row in rows}) != len(rows):
        raise BackupError("backup_inventory_limit")
    return tuple(BlobPin(id=row[0], sha256=row[1], size_bytes=row[2]) for row in rows)


def _database_inventory(path: Path) -> tuple[BlobPin, ...]:
    if any(os.path.lexists(f"{path}{suffix}") for suffix in ("-wal", "-shm", "-journal")):
        raise BackupError("unexpected_database_sidecar")
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("PRAGMA trusted_schema=OFF")
        if (
            connection.execute("PRAGMA quick_check(1)").fetchone() != ("ok",)
            or connection.execute("PRAGMA foreign_key_check").fetchone() is not None
        ):
            raise BackupError("database_integrity_failed")
        expected = [
            (index, sha256(file.read_bytes().replace(b"\r\n", b"\n")).hexdigest())
            for index, file in enumerate(sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql")), 1)
        ]
        applied = connection.execute(
            "SELECT version,sha256 FROM schema_migrations ORDER BY version"
        ).fetchall()
        if len(expected) != SCHEMA_VERSION or applied != expected:
            raise BackupError("database_migration_mismatch")
        return _inventory(connection)


def _space(target: Path, size: int) -> None:
    try:
        free = disk_usage(target).free
    except OSError as error:
        raise BackupError("backup_storage_unavailable") from error
    if not 0 < size <= MAX_BYTES or free < size:
        raise BackupError("backup_storage_budget_exceeded")


def _fresh(target: Path, source: Path) -> None:
    if target.resolve().is_relative_to(source.resolve()) or not target.parent.is_dir():
        raise BackupError("backup_destination_invalid")
    try:
        target.mkdir()
    except FileExistsError as error:
        raise BackupError("backup_destination_exists") from error


def create_backup(source: Settings, target: Path) -> tuple[Manifest, str]:
    """Capture a trusted disposable fixture. Only the synthetic drill supplies source settings."""
    deadline = monotonic() + SNAPSHOT_SECONDS

    def check_time() -> None:
        if monotonic() >= deadline:
            raise BackupError("backup_timeout")

    store = ArtifactStore(source.root, source.max_artifact_bytes)
    store.ready()
    check_time()
    _fresh(target, source.root)
    (target / "blobs").mkdir()
    database = target / "menuar.sqlite3"
    check_time()

    # Keep the canonical writer lock while a second, read-only connection
    # snapshots SQLite and the committed blob set. Never back up a write connection.
    with transaction(source.database, write=True) as guard:
        check_time()
        blobs = _inventory(guard)
        page_bytes = (
            guard.execute("PRAGMA page_count").fetchone()[0]
            * guard.execute("PRAGMA page_size").fetchone()[0]
        )
        if page_bytes > MAX_DATABASE_BYTES:
            raise BackupError("backup_database_budget_exceeded")
        _space(target, page_bytes + sum(pin.size_bytes for pin in blobs))
        check_time()
        with (
            closing(
                sqlite3.connect(source.database.absolute().as_uri() + "?mode=ro", uri=True)
            ) as read,
            closing(sqlite3.connect(database)) as write,
        ):
            read.backup(write, pages=64, progress=lambda *_: check_time(), sleep=0.01)
        check_time()
        for pin in blobs:
            try:
                data = store.read(pin.id, pin.sha256, pin.size_bytes)
            except Fault as error:
                raise BackupError("committed_artifact_unavailable") from error
            check_time()
            _write(target / "blobs" / pin.id, data)
            check_time()

    check_time()
    inventory = _database_inventory(database)
    check_time()
    if inventory != blobs:
        raise BackupError("backup_inventory_mismatch")
    manifest = Manifest(database=_pin(_read(database, MAX_DATABASE_BYTES)), blobs=blobs)
    check_time()
    packet = manifest.model_dump_json().encode("utf-8")
    digest = sha256(packet).hexdigest()
    sync_directory(target / "blobs")
    check_time()
    staged_manifest = target / f".{MANIFEST}.pending"
    _write(staged_manifest, packet)
    check_time()
    os.replace(staged_manifest, target / MANIFEST)
    sync_directory(target)
    return manifest, digest


def _load_manifest(archive: Path, expected_sha256: str) -> Manifest:
    if (
        archive.is_symlink()
        or archive.is_junction()
        or not archive.is_dir()
        or (archive / "blobs").is_symlink()
        or (archive / "blobs").is_junction()
        or not (archive / "blobs").is_dir()
    ):
        raise BackupError("invalid_backup_directory")
    packet = _read(archive / MANIFEST, MAX_MANIFEST_BYTES)
    if sha256(packet).hexdigest() != expected_sha256:
        raise BackupError("manifest_digest_mismatch")
    try:
        manifest = Manifest.model_validate_json(packet)
    except ValidationError as error:
        raise BackupError("invalid_backup_manifest") from error
    keys = [pin.id for pin in manifest.blobs]
    if manifest.model_dump_json().encode("utf-8") != packet or keys != sorted(set(keys)):
        raise BackupError("invalid_backup_manifest")
    if manifest.bytes > MAX_BYTES:
        raise BackupError("backup_storage_budget_exceeded")
    return manifest


def _verified_file(path: Path, pin: FilePin) -> bytes:
    data = _read(path, pin.size_bytes)
    if sha256(data).hexdigest() != pin.sha256 or len(data) != pin.size_bytes:
        raise BackupError("backup_digest_mismatch")
    return data


def restore_backup(archive: Path, target: Path, expected_sha256: str) -> Manifest:
    manifest = _load_manifest(archive, expected_sha256)
    database = _verified_file(archive / "menuar.sqlite3", manifest.database)
    if _database_inventory(archive / "menuar.sqlite3") != manifest.blobs:
        raise BackupError("backup_inventory_mismatch")
    # Fail before creating the destination if a committed backup file is absent or corrupt.
    for pin in manifest.blobs:
        _verified_file(archive / "blobs" / pin.id, pin)
    _space(target.parent, manifest.bytes)
    _fresh(target, archive)
    store = ArtifactStore(target, 8 * 1024**2)
    store.prepare()
    _write(target / "menuar.sqlite3", database)
    for pin in manifest.blobs:
        store.publish(pin.id, _verified_file(archive / "blobs" / pin.id, pin), pin.sha256)
    if _database_inventory(target / "menuar.sqlite3") != manifest.blobs:
        raise BackupError("restore_inventory_mismatch")
    _verified_file(target / "menuar.sqlite3", manifest.database)
    for pin in manifest.blobs:
        store.read(pin.id, pin.sha256, pin.size_bytes)
    sync_directory(target)
    return manifest
