"""State and reads shared by all record groups inside one transaction."""

import json

from backend import repository as db


def public_row(row):
    data = dict(row)
    for key in tuple(data):
        if key.endswith("_json"):
            value = data.pop(key)
            data[key.removesuffix("_json")] = json.loads(value) if value is not None else None
    return data


class RecordBase:
    def __init__(self, connection, principal, store, max_committed_bytes):
        self.connection = connection
        self.principal = principal
        self.scope = principal.scope
        self.identity = principal.identity
        self.store = store
        self.max_committed_bytes = max_committed_bytes
        self._verified = set()

    def read(self, table, identifier):
        if table == "results":
            return self.result(identifier)
        if table == "releases":
            return self.release(identifier)
        return public_row(db.find(self.connection, table, self.scope, identifier))

    def _refs(self, record):
        """Check every referenced artifact. A file is read and hashed once per transaction."""
        db.verify_refs(self.connection, self.scope, record, self.store, self._verified)
