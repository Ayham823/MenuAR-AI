"""Image evidence and how much of a session it covers."""

import json
from uuid import uuid4

from ai.contracts.evidence import DatasetPartition, ImageOutcome
from backend import repository as db
from backend.errors import Fault
from backend.evidence_policy import structurally_complete, successful
from backend.records.base import RecordBase
from backend.wire import canonical, decode_packet, record_packet, saved_refs


class EvidenceRecords(RecordBase):
    def add_evidence(self, session, packet, *, trusted_execution=False):
        self.session(session, for_write=True)
        record = decode_packet("capture.image_evidence", packet)
        lineage = record.lineage
        if lineage.execution is not None and not trusted_execution:
            raise Fault(403, "worker_execution_evidence_required")
        if any(correction.actor_id != self.identity for correction in record.corrections):
            raise Fault(403, "correction_actor_forbidden")
        if (
            lineage.dataset.value is not None
            and lineage.dataset.value.partition is not DatasetPartition.SYNTHETIC_FIXTURE
        ):
            raise Fault(403, "dataset_purpose_forbidden")
        image = db.image(self.connection, self.scope, session, record.assessment.event.image_id)
        if image["status"] == "pending" or record.assessment != decode_packet(
            "capture.assessment", json.loads(image["assessment_json"])
        ):
            raise Fault(422, "foreign_capture_event")
        job = db.find(self.connection, "jobs", self.scope, lineage.job_id)
        if job["session_id"] != session:
            raise Fault(404, "not_found")
        attempt = db.attempt(self.connection, self.scope, lineage.job_id, lineage.attempt)
        if (attempt["status"] == "failed") != (record.outcome is ImageOutcome.FAILED):
            raise Fault(422, "evidence_attempt_mismatch")
        config = db.find(self.connection, "config_versions", self.scope, job["config_id"])
        model = db.find(self.connection, "model_registrations", self.scope, job["model_id"])
        pinned = decode_packet("model.registration", json.loads(model["record_json"]))
        if lineage.configuration != decode_packet("config.pin", json.loads(config["record_json"])):
            raise Fault(422, "provenance_pin_mismatch")
        if lineage.execution is None:
            if (
                len(lineage.models) != 1
                or lineage.models[0].model != pinned.key
                or lineage.models[0].implementation != pinned.implementation
                or (lineage.models[0].weights.value or ()) != pinned.weights
            ):
                raise Fault(422, "provenance_pin_mismatch")
        elif lineage.execution.configuration_id != job["config_id"]:
            raise Fault(422, "provenance_pin_mismatch")
        states = (record.before.value, record.after.value)
        for state in states:
            if state is not None:
                saved = self.read_revision(session, state.revision)
                if saved["state"] != record_packet("reconstruction.state", state):
                    raise Fault(422, "evidence_state_mismatch")
        if successful(record):
            snapshot = self._spatial_snapshot(session, record.after.value.revision)
            if snapshot is None:
                raise Fault(409, "spatial_evidence_not_committed")
            anchored = decode_packet("e02.output", snapshot)
            if (
                anchored.assessment != record.assessment
                or anchored.observation.value != record.spatial.value
            ):
                raise Fault(422, "spatial_evidence_mismatch")
            self._refs(anchored)
        self._refs(record)
        identifier = uuid4().hex
        self.connection.execute(
            """INSERT INTO evidence(scope_id, id, session_id, image_id, job_id, attempt,
               before_revision, after_revision, record_json, created_by, completeness)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                self.scope,
                identifier,
                session,
                image["id"],
                job["id"],
                lineage.attempt,
                *(state.revision if state else None for state in states),
                canonical(record_packet("capture.image_evidence", record)),
                self.identity,
                "complete" if structurally_complete(record) else "incomplete",
            ),
        )
        return self.read("evidence", identifier)

    def _coverage(self, session, revision=None):
        images = self.connection.execute(
            """SELECT i.id, r.revision, s.record_json AS spatial_json
               FROM images AS i LEFT JOIN revisions AS r ON
                   r.scope_id = i.scope_id AND r.session_id = i.session_id AND r.image_id = i.id
               LEFT JOIN revision_spatial AS s ON s.scope_id = r.scope_id
                   AND s.session_id = r.session_id AND s.revision = r.revision
               WHERE i.scope_id = ? AND i.session_id = ? AND i.status = 'accepted'
                   AND (? IS NULL OR r.revision <= ?)""",
            (self.scope, session, revision, revision),
        ).fetchall()
        by_image = {}
        for row in self.connection.execute(
            """SELECT image_id, completeness, after_revision,
                      CASE completeness WHEN 'complete' THEN record_json END AS record_json
               FROM evidence WHERE scope_id = ? AND session_id = ?""",
            (self.scope, session),
        ):
            by_image.setdefault(row["image_id"], []).append(row)
        complete = 0
        submitted = False
        for image in images:
            receipts = by_image.get(image["id"], ())
            submitted = submitted or bool(receipts)
            if image["spatial_json"] is None:
                continue
            if not self._available_refs(saved_refs("e02.output", image["spatial_json"])):
                continue
            for receipt in receipts:
                if (
                    receipt["completeness"] == "complete"
                    and receipt["after_revision"] == image["revision"]
                ):
                    refs = saved_refs("capture.image_evidence", receipt["record_json"])
                    if self._available_refs(refs):
                        complete += 1
                        break
        return len(images), complete, submitted

    def _available_refs(self, record):
        try:
            self._refs(record)
        except Fault as error:
            if error.code not in ("artifact_unavailable", "artifact_digest_mismatch", "not_found"):
                raise
            return False
        return True
