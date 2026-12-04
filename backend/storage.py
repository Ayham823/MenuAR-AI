"""Private, bounded file storage. The database transaction owns publication visibility."""

import os
import sqlite3
import stat
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from backend.access import ID
from backend.errors import Fault


def sync_directory(path: Path) -> None:
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


class ArtifactStore:
    def __init__(self, root: Path, limit: int) -> None:
        self.root = root
        self.limit = limit

    def _directory(self, name: str) -> Path:
        path = self.root / name
        if any(p.is_symlink() or p.is_junction() or not p.is_dir() for p in (self.root, path)):
            raise OSError("invalid storage directory")
        return path

    def prepare(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink() or self.root.is_junction():
            raise OSError("invalid storage root")
        for name in ("blobs", "staging", "quarantine"):
            (self.root / name).mkdir(exist_ok=True)
            self._directory(name)

    def ready(self) -> None:
        for name in ("blobs", "staging", "quarantine"):
            self._directory(name)

    def _blob(self, identifier: str) -> Path:
        if ID.fullmatch(identifier) is None:
            raise Fault(422, "invalid_artifact_id")
        return self._directory("blobs") / identifier

    def publish(self, identifier: str, data: bytes, expected: str) -> None:
        if not 0 < len(data) <= self.limit:
            raise Fault(422, "invalid_artifact_size")
        if sha256(data).hexdigest() != expected:
            raise Fault(422, "artifact_digest_mismatch")
        stage = self._directory("staging") / uuid4().hex
        final = self._blob(identifier)
        if os.path.lexists(final):
            raise OSError("artifact destination collision")
        with stage.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        self._verified(stage, expected, len(data))
        os.replace(stage, final)
        sync_directory(final.parent)
        sync_directory(stage.parent)

    def read(self, identifier: str, expected: str, size: int) -> bytes:
        try:
            return self._verified(self._blob(identifier), expected, size)
        except OSError as error:
            raise Fault(409, "artifact_unavailable") from error

    def _verified(self, path: Path, expected: str, size: int) -> bytes:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.is_junction() or info.st_size != size:
            raise OSError("invalid artifact entry")
        with path.open("rb") as handle:
            data = handle.read(self.limit + 1)
        if len(data) != size or len(data) > self.limit or sha256(data).hexdigest() != expected:
            raise OSError("invalid artifact contents")
        return data

    def quarantine_notice(self, data: bytes) -> None:
        """Preserve a small rejection receipt without importing the rejected input."""
        if not 0 < len(data) <= 4096:
            raise ValueError("invalid quarantine notice size")
        staging = self._directory("staging")
        quarantine = self._directory("quarantine")
        identifier = uuid4().hex
        stage = staging / identifier
        with stage.open("xb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(stage, quarantine / f"notice-{identifier}.json")
        sync_directory(quarantine)
        sync_directory(staging)

    def recover(self, connection: sqlite3.Connection) -> dict[str, int]:
        """Call under the same SQLite write lock used by publication."""
        expected = {
            row["id"]: (row["sha256"], row["size_bytes"])
            for row in connection.execute("SELECT id, sha256, size_bytes FROM artifacts")
        }
        counters = {"quarantined": 0, "unavailable": 0, "skipped": 0}
        quarantine = self._directory("quarantine")
        for name in ("staging", "blobs"):
            directory = self._directory(name)
            for entry in directory.iterdir():
                if name == "blobs" and entry.name in expected:
                    continue
                if ID.fullmatch(entry.name) is None or not stat.S_ISREG(entry.lstat().st_mode):
                    counters["skipped"] += 1
                    continue
                os.replace(entry, quarantine / f"{uuid4().hex}-{entry.name}")
                counters["quarantined"] += 1
            sync_directory(directory)
        sync_directory(quarantine)
        for identifier, (digest, size) in expected.items():
            try:
                self.read(identifier, digest, size)
            except Fault:
                counters["unavailable"] += 1
        return counters
