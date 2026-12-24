"""Upload, publication, custody and download of immutable artifacts."""

import base64
import binascii
from hashlib import sha256
from uuid import uuid4

from backend import repository as db
from backend.errors import Fault
from backend.records.base import RecordBase
from backend.storage import COMPARATOR_MEDIA, SPATIAL_STUDY_MEDIA


class ArtifactRecords(RecordBase):
    def upload(self, command):
        if command["media_type"] == COMPARATOR_MEDIA:
            raise Fault(403, "comparator_custody_required")
        if command["media_type"] == SPATIAL_STUDY_MEDIA:
            raise Fault(403, "spatial_study_custody_required")
        try:
            data = base64.b64decode(command["content_b64"], validate=True)
        except (binascii.Error, ValueError) as error:
            raise Fault(422, "invalid_artifact_content") from error
        return self._publish(data, command["kind"], command["media_type"], command["sha256"])

    def publish_comparator(self, data: bytes, digest: str, limit: int):
        principal = self.principal
        if (principal.audience, principal.purpose, principal.role) != (
            "research",
            "development",
            "operator",
        ):
            raise Fault(403, "comparator_scope_forbidden")
        return self._publish(
            data, "reconstruction", COMPARATOR_MEDIA, digest, comparator_limit=limit
        )

    def publish_spatial_study(self, data: bytes):
        principal = self.principal
        if (principal.audience, principal.purpose, principal.role) != (
            "research",
            "development",
            "operator",
        ):
            raise Fault(403, "spatial_study_scope_forbidden")
        return self._publish(data, "evidence", SPATIAL_STUDY_MEDIA, sha256(data).hexdigest())

    def _publish(self, data, kind, media, digest, *, comparator_limit=None):
        if (
            not 0
            < len(data)
            <= (comparator_limit if comparator_limit is not None else self.store.limit)
        ):
            raise Fault(422, "invalid_artifact_size")
        committed = self.connection.execute(
            "SELECT coalesce(sum(size_bytes),0) FROM artifacts"
        ).fetchone()[0]
        if committed + len(data) > self.max_committed_bytes:
            raise Fault(507, "storage_budget_exceeded")
        identifier = uuid4().hex
        self.store.publish(identifier, data, digest, comparator_limit=comparator_limit)
        self.connection.execute(
            """INSERT INTO artifacts(scope_id, id, kind, media_type, sha256, size_bytes, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                self.scope,
                identifier,
                kind,
                media,
                digest,
                len(data),
                self.identity,
            ),
        )
        return self.read("artifacts", identifier)

    def download(self, identifier, *, external_custody=False):
        row = db.find(self.connection, "artifacts", self.scope, identifier)
        if row["media_type"] == COMPARATOR_MEDIA:
            raise Fault(403, "comparator_custody_required")
        if row["media_type"] == SPATIAL_STUDY_MEDIA:
            raise Fault(403, "spatial_study_custody_required")
        if row["media_type"] == "application/vnd.menuar.external-media" and not external_custody:
            raise Fault(403, "external_custody_required")
        return self.store.read(identifier, row["sha256"], row["size_bytes"]), row["media_type"]
