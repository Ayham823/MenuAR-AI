"""Transactional Stage 05 use cases and observable state transitions."""

import json
import sqlite3
from hashlib import sha256

from backend.access import authenticate
from backend.database import SCHEMA_VERSION, transaction
from backend.errors import Fault
from backend.records import Records, public_row
from backend.wire import canonical

__all__ = ["Records", "Service", "public_row"]


class Service:
    def __init__(self, settings, store):
        self.settings = settings
        self.store = store

    def require_ready(self) -> None:
        try:
            self.store.ready()
            with transaction(self.settings.database) as connection:
                version = connection.execute(
                    "SELECT max(version) FROM schema_migrations"
                ).fetchone()[0]
                if version != SCHEMA_VERSION:
                    raise sqlite3.DatabaseError("unexpected version")
        except (OSError, sqlite3.Error) as error:
            raise Fault(503, "not_ready") from error

    def read(self, token, scope, action, *, private=False):
        with transaction(self.settings.database) as connection:
            principal = authenticate(connection, token, scope)
            principal.permit(private=private)
            return action(
                Records(connection, principal, self.store, self.settings.max_committed_bytes)
            )

    def write(self, token, scope, operation, key, command, action, *, private=False, replay=None):
        fingerprint = sha256(canonical(command).encode("ascii")).hexdigest()
        with transaction(self.settings.database, write=True) as connection:
            principal = authenticate(connection, token, scope)
            principal.permit(write=True, private=private)
            records = Records(connection, principal, self.store, self.settings.max_committed_bytes)
            identity = (scope, principal.identity, operation, key)
            previous = connection.execute(
                """SELECT fingerprint, response_json FROM idempotency
                   WHERE scope_id = ? AND identity_id = ? AND operation = ? AND key = ?""",
                identity,
            ).fetchone()
            if previous is not None:
                if previous["fingerprint"] != fingerprint:
                    raise Fault(409, "idempotency_conflict")
                saved = json.loads(previous["response_json"])
                return replay(records, saved) if replay is not None else saved
            response = action(records)
            connection.execute(
                "INSERT INTO idempotency VALUES (?, ?, ?, ?, ?, ?)",
                (*identity, fingerprint, canonical(response)),
            )
            return response
