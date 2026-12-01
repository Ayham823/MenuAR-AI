"""Stage 05 artifact and authorization adapter for Stage 06 research records."""

from base64 import b64encode
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend.errors import Fault
from backend.services import Service
from training.records import MAX_RECORD_BYTES, ResearchError, require

OPERATION = "stage06-synthetic-record"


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
            row = records.connection.execute(
                """SELECT json_extract(response_json, '$.id') FROM idempotency
                   WHERE scope_id = ? AND operation = ? AND key = ? LIMIT 1""",
                (records.scope, OPERATION, binding),
            ).fetchone()
            if row is not None:
                return replay(records, records.read("artifacts", row[0]))
            return records.upload(command)

        try:
            row = self._service.write(
                self._token,
                self.scope,
                OPERATION,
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
        def read(records):
            marker = records.connection.execute(
                """SELECT 1 FROM idempotency WHERE scope_id = ? AND operation = ?
                   AND json_extract(response_json, '$.id') = ? LIMIT 1""",
                (records.scope, OPERATION, reference.identifier),
            ).fetchone()
            if marker is None:
                raise Fault(404, "research_record_not_found")
            value, media_type = records.download(reference.identifier)
            require(
                media_type == "application/json" and sha256(value).hexdigest() == reference.sha256,
                "artifact_digest_mismatch",
            )
            return value

        return self._read(read)
