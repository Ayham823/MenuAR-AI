"""Stage 05 artifact and authorization adapter for Stage 06 research records."""

from base64 import b64encode
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend.errors import Fault
from backend.services import Records, Service
from backend.wire import canonical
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
        command = _upload_command(data, digest=digest)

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
        return self.bound_artifact(REGISTRY, key)

    def bound_artifact(self, operation: str, key: str) -> ArtifactRef | None:
        row = _bound_row(self._records, operation, key)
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


def _upload_command(
    data: bytes, *, digest: str, kind: str = "manifest", media_type: str = "application/json"
):
    return {
        "kind": kind,
        "media_type": media_type,
        "sha256": digest,
        "content_b64": b64encode(data).decode("ascii"),
    }


class ResearchWriter(ResearchReader):
    """Research archive writes that participate in the caller's one transaction."""

    def __init__(self, records: Records):
        super().__init__(records)
        records.principal.permit(write=True, private=True)

    def put(self, data: bytes, *, key: str | None = None) -> ArtifactRef:
        return self._record(OPERATION, key, data)

    def bind(self, key: str, data: bytes) -> ArtifactRef:
        return self._record(REGISTRY, key, data)

    def _record(self, operation: str, key: str | None, data: bytes) -> ArtifactRef:
        require(type(data) is bytes and 0 < len(data) <= MAX_RECORD_BYTES, "record_too_large")
        return self.publish(operation, key, data, "manifest", "application/json")

    def publish(
        self, operation: str, key: str | None, data: bytes, kind: str, media_type: str
    ) -> ArtifactRef:
        records = self._records
        digest = sha256(data).hexdigest()
        binding = digest if key is None else key
        row = _bound_row(records, operation, binding)
        if row is None:
            command = _upload_command(data, digest=digest, kind=kind, media_type=media_type)
            row = records.upload(command)
            fingerprint = sha256(canonical(command).encode("ascii")).hexdigest()
            records.connection.execute(
                "INSERT INTO idempotency VALUES (?, ?, ?, ?, ?, ?)",
                (records.scope, records.identity, operation, binding, fingerprint, canonical(row)),
            )
        else:
            require(
                (row["sha256"], row["kind"], row["media_type"]) == (digest, kind, media_type),
                "research_revision_conflict",
            )
            stored, _ = records.download(
                row["id"], external_custody=operation == "stage14-external-media"
            )
            require(stored == data, "artifact_digest_mismatch")
        return ArtifactRef(row["id"], row["sha256"])
