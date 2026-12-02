"""Stage 05 artifact and authorization adapter for Stage 06 research records."""

from base64 import b64encode
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend.errors import Fault
from backend.services import Records, Service
from training.records import MAX_RECORD_BYTES, ResearchError, require

OPERATION = "stage06-synthetic-record"
REGISTRY = "stage06-synthetic-registry"


class ScopedArchive:
    def __init__(self, service: Service, token: str, scope: str):
        self._service = service
        self._token = token
        self.scope = scope
        self._read(lambda records: None)

    def _authorize(self, records) -> None:
        principal = records.principal
        if principal.audience != "research" or principal.purpose != "development":
            raise Fault(403, "research_purpose_required")

    def _read(self, action):
        def guarded(records):
            self._authorize(records)
            return action(records)

        try:
            return self._service.read(self._token, self.scope, guarded, private=True)
        except Fault as error:
            raise ResearchError(error.code) from error

    def put(self, data: bytes, *, key: str | None = None) -> ArtifactRef:
        return self._put(OPERATION, key, data)

    def bind(self, key: str, data: bytes) -> ArtifactRef:
        """Publish a canonical binding through the trusted in-process registry port."""
        return self._put(REGISTRY, key, data)

    def resolve(self, key: str) -> ArtifactRef | None:
        return self._read(lambda records: ResearchReader(records).resolve(key))

    def _put(self, operation: str, key: str | None, data: bytes) -> ArtifactRef:
        require(type(data) is bytes and 0 < len(data) <= MAX_RECORD_BYTES, "record_too_large")
        digest = sha256(data).hexdigest()
        binding = key if key is not None else digest
        command = {
            "kind": "manifest",
            "media_type": "application/json",
            "sha256": digest,
            "content_b64": b64encode(data).decode("ascii"),
        }

        def replay(records, row):
            self._authorize(records)
            require(row["sha256"] == digest, "research_revision_conflict")
            existing, _ = records.download(row["id"])
            require(existing == data, "artifact_digest_mismatch")
            return row

        def write(records):
            self._authorize(records)
            # The underlying request key is per identity. Also bind a research
            # revision across all operators in this scope under the write lock.
            row = _bound_row(records, operation, binding)
            if row is not None:
                return replay(records, row)
            return records.upload(command)

        try:
            row = self._service.write(
                self._token,
                self.scope,
                operation,
                binding,
                command,
                write,
                private=True,
                replay=replay,
            )
        except Fault as error:
            raise ResearchError(error.code) from error
        return ArtifactRef(row["id"], row["sha256"])

    def get(self, reference: ArtifactRef) -> bytes:
        return self._read(lambda records: ResearchReader(records).get(reference))


def _bound_row(records: Records, operation: str, key: str):
    rows = records.connection.execute(
        """SELECT DISTINCT json_extract(response_json, '$.id') FROM idempotency
           WHERE scope_id = ? AND operation = ? AND key = ? LIMIT 2""",
        (records.scope, operation, key),
    ).fetchall()
    require(len(rows) <= 1, "research_revision_conflict")
    return records.read("artifacts", rows[0][0]) if rows else None


class ResearchReader:
    """Read-only research archive over an already authenticated canonical transaction."""

    def __init__(self, records: Records):
        principal = records.principal
        if (principal.audience, principal.purpose) != ("research", "development"):
            raise Fault(403, "research_purpose_required")
        principal.permit(private=True)
        self._records = records
        self.scope = records.scope

    def resolve(self, key: str) -> ArtifactRef | None:
        row = _bound_row(self._records, REGISTRY, key)
        return None if row is None else ArtifactRef(row["id"], row["sha256"])

    def get(self, reference: ArtifactRef) -> bytes:
        records = self._records
        marker = records.connection.execute(
            """SELECT 1 FROM idempotency WHERE scope_id = ? AND operation IN (?, ?)
               AND json_extract(response_json, '$.id') = ? LIMIT 1""",
            (records.scope, OPERATION, REGISTRY, reference.identifier),
        ).fetchone()
        if marker is None:
            raise Fault(404, "research_record_not_found")
        value, media_type = records.download(reference.identifier)
        require(
            media_type == "application/json" and sha256(value).hexdigest() == reference.sha256,
            "artifact_digest_mismatch",
        )
        return value

    def put(self, data: bytes, *, key: str | None = None) -> ArtifactRef:
        raise ResearchError("read_only_archive")

    def bind(self, key: str, data: bytes) -> ArtifactRef:
        raise ResearchError("read_only_archive")
