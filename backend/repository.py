"""Scope-qualified SQLite reads and immutable artifact reference checks."""

import sqlite3

from backend.errors import Fault
from backend.wire import artifact_refs

SCOPED_TABLES = frozenset(
    (
        "artifacts",
        "sessions",
        "model_registrations",
        "config_versions",
        "jobs",
        "evidence",
        "results",
        "releases",
    )
)


def required(row: sqlite3.Row | None) -> sqlite3.Row:
    if row is None:
        raise Fault(404, "not_found")
    return row


def find(connection: sqlite3.Connection, table: str, scope: str, identifier: str) -> sqlite3.Row:
    if table not in SCOPED_TABLES:
        raise ValueError("unsupported repository table")
    return required(
        connection.execute(
            f"SELECT * FROM {table} WHERE scope_id = ? AND id = ?", (scope, identifier)
        ).fetchone()
    )


def image(connection, scope, session, identifier):
    return required(
        connection.execute(
            "SELECT * FROM images WHERE scope_id = ? AND session_id = ? AND id = ?",
            (scope, session, identifier),
        ).fetchone()
    )


def revision(connection, scope, session, number):
    return required(
        connection.execute(
            "SELECT * FROM revisions WHERE scope_id = ? AND session_id = ? AND revision = ?",
            (scope, session, number),
        ).fetchone()
    )


def attempt(connection, scope, job, number):
    return required(
        connection.execute(
            "SELECT * FROM job_attempts WHERE scope_id = ? AND job_id = ? AND attempt = ?",
            (scope, job, number),
        ).fetchone()
    )


def verify_refs(connection, scope, record, store, verified: set | None = None) -> None:
    """Check references by digest. ``verified`` keeps those already checked in this transaction."""
    verified = set() if verified is None else verified
    for reference in dict.fromkeys(artifact_refs(record)):
        if reference in verified:
            continue
        row = find(connection, "artifacts", scope, reference.identifier)
        if row["sha256"] != reference.sha256:
            raise Fault(422, "artifact_digest_mismatch")
        store.read(reference.identifier, row["sha256"], row["size_bytes"])
        verified.add(reference)
