"""SQLite connections, transactions and ordered, checksum-pinned SQL migrations."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path

MIGRATIONS = Path(__file__).with_name("migrations")
SCHEMA_VERSION = 3


def connect(path: Path, *, create: bool = False) -> sqlite3.Connection:
    if path.is_symlink() or path.is_junction():
        raise OSError("invalid database entry")
    target = path.absolute().as_uri() + ("?mode=rwc" if create else "?mode=rw")
    connection = sqlite3.connect(target, uri=True, isolation_level=None, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA synchronous = FULL")
    return connection


@contextmanager
def transaction(
    path: Path, *, write: bool = False, create: bool = False
) -> Iterator[sqlite3.Connection]:
    connection = connect(path, create=create)
    try:
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def statements(script: str) -> Iterator[str]:
    statement = ""
    for line in script.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            yield statement
            statement = ""
    if statement.strip():
        raise RuntimeError("migration contains an incomplete statement")


def migrate(path: Path, *, directory: Path = MIGRATIONS) -> int:
    migrations = [
        (int(file.name.split("_", 1)[0]), file.read_bytes())
        for file in sorted(directory.glob("[0-9][0-9][0-9]_*.sql"))
    ]
    if [version for version, _ in migrations] != list(range(1, SCHEMA_VERSION + 1)):
        raise RuntimeError("unexpected migration sequence")

    with transaction(path, write=True, create=True) as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, "
            "sha256 TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP) STRICT"
        )
        applied = connection.execute(
            "SELECT version, sha256 FROM schema_migrations ORDER BY version"
        ).fetchall()
        expected = [
            (version, sha256(script.replace(b"\r\n", b"\n")).hexdigest())
            for version, script in migrations
        ]
        if [tuple(row) for row in applied] != expected[: len(applied)]:
            raise RuntimeError("database migration history differs from the known prefix")

        for (version, script), (_, digest) in zip(
            migrations[len(applied) :], expected[len(applied) :], strict=True
        ):
            for statement in statements(script.decode("utf-8")):
                connection.execute(statement)
            connection.execute(
                "INSERT INTO schema_migrations(version, sha256) VALUES (?, ?)", (version, digest)
            )
    return SCHEMA_VERSION
