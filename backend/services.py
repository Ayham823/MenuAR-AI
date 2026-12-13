"""Transactional Stage 05 use cases and observable state transitions."""

import base64
import binascii
import json
import sqlite3
from hashlib import sha256
from uuid import uuid4

from ai.contracts.core import V1
from ai.contracts.evidence import DatasetPartition, ImageOutcome
from ai.contracts.reconstruction import PreviewPhase
from backend import repository as db
from backend.access import ID, authenticate
from backend.database import SCHEMA_VERSION, transaction
from backend.errors import Fault
from backend.evidence_policy import check_spatial, structurally_complete, successful
from backend.storage import COMPARATOR_MEDIA, SPATIAL_STUDY_MEDIA
from backend.wire import canonical, decode_packet, record_packet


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


def public_row(row):
    data = dict(row)
    for key in tuple(data):
        if key.endswith("_json"):
            value = data.pop(key)
            data[key.removesuffix("_json")] = json.loads(value) if value is not None else None
    return data


class Records:
    def __init__(self, connection, principal, store, max_committed_bytes):
        self.connection = connection
        self.principal = principal
        self.scope = principal.scope
        self.identity = principal.identity
        self.store = store
        self.max_committed_bytes = max_committed_bytes

    def read(self, table, identifier):
        if table == "results":
            return self.result(identifier)
        if table == "releases":
            return self.release(identifier)
        return public_row(db.find(self.connection, table, self.scope, identifier))

    def session(self, identifier, *, for_write=False, capture_open=False):
        row = db.find(self.connection, "sessions", self.scope, identifier)
        if for_write:
            self.principal.own(row["created_by"])
        if capture_open and row["status"] != "open":
            raise Fault(409, "session_closed")
        return row

    def read_session(self, identifier):
        session = public_row(self.session(identifier))
        if self.principal.audience == "restaurant":
            session["processing_status"] = "capture_only"
        else:
            total, complete, _ = self._coverage(identifier)
            session["processing_status"] = (
                "incomplete"
                if total != complete
                else "complete"
                if session["status"] == "closed"
                else "awaiting_capture"
            )
        return session

    def _refs(self, record):
        db.verify_refs(self.connection, self.scope, record, self.store)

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

    def create_session(self, command):
        identifier = uuid4().hex
        self.connection.execute(
            "INSERT INTO sessions(scope_id, id, label, created_by) VALUES (?, ?, ?, ?)",
            (self.scope, identifier, command["label"], self.identity),
        )
        return self.read_session(identifier)

    def close_session(self, identifier):
        self.session(identifier, for_write=True, capture_open=True)
        if self.connection.execute(
            "SELECT 1 FROM images WHERE scope_id = ? AND session_id = ? AND status = 'pending'",
            (self.scope, identifier),
        ).fetchone():
            raise Fault(409, "pending_images")
        self.connection.execute(
            "UPDATE sessions SET status = 'closed' WHERE scope_id = ? AND id = ?",
            (self.scope, identifier),
        )
        return self.read_session(identifier)

    def read_image(self, session, identifier):
        return public_row(db.image(self.connection, self.scope, session, identifier))

    def submit_image(self, session, packet):
        self.session(session, for_write=True, capture_open=True)
        event = decode_packet("e01.input", packet)
        if event.session_id != session or not ID.fullmatch(event.image_id):
            raise Fault(422, "invalid_capture_identity")
        self._refs(event)
        original = db.find(self.connection, "artifacts", self.scope, event.original.identifier)
        if original["kind"] != "image" or original["media_type"] not in ("image/png", "image/jpeg"):
            raise Fault(422, "invalid_image_artifact")
        current = self.connection.execute(
            "SELECT coalesce(max(sequence), 0) FROM images WHERE scope_id = ? AND session_id = ?",
            (self.scope, session),
        ).fetchone()[0]
        if event.sequence != current + 1:
            raise Fault(409, "image_sequence_conflict")
        self.connection.execute(
            """INSERT INTO images(scope_id, session_id, id, sequence, original_id, event_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                self.scope,
                session,
                event.image_id,
                event.sequence,
                event.original.identifier,
                canonical(record_packet("e01.input", event)),
            ),
        )
        return self.read_image(session, event.image_id)

    def assess_image(self, session, image, packet):
        self.session(session, for_write=True, capture_open=True)
        row = db.image(self.connection, self.scope, session, image)
        assessment = decode_packet("capture.assessment", packet)
        if assessment.event != decode_packet("e01.input", json.loads(row["event_json"])):
            raise Fault(422, "foreign_capture_event")
        if (
            assessment.disposition.value == "accepted"
            and not assessment.accepted_for_reconstruction
        ):
            raise Fault(422, "spatial_acceptance_required")
        pending_earlier = self.connection.execute(
            """SELECT 1 FROM images WHERE scope_id = ? AND session_id = ?
               AND status = 'pending' AND sequence < ?""",
            (self.scope, session, row["sequence"]),
        ).fetchone()
        if row["status"] != "pending" or pending_earlier:
            raise Fault(409, "capture_assessment_conflict")
        self.connection.execute(
            """UPDATE images SET status = ?, assessment_json = ?, assessed_by = ?
               WHERE scope_id = ? AND session_id = ? AND id = ?""",
            (
                assessment.disposition.value,
                canonical(record_packet("capture.assessment", assessment)),
                self.identity,
                self.scope,
                session,
                image,
            ),
        )
        return self.read_image(session, image)

    def read_revision(self, session, number):
        row = public_row(db.revision(self.connection, self.scope, session, number))
        row["spatial"] = self._spatial_snapshot(session, number)
        return row

    def _spatial_snapshot(self, session, number):
        row = self.connection.execute(
            """SELECT record_json FROM revision_spatial
               WHERE scope_id = ? AND session_id = ? AND revision = ?""",
            (self.scope, session, number),
        ).fetchone()
        return json.loads(row["record_json"]) if row is not None else None

    def add_revision(self, session, command):
        self.session(session, for_write=True)
        update = decode_packet("e03.output", command["update"])
        if update.after.session_id != session:
            raise Fault(422, "foreign_reconstruction_session")
        spatial = decode_packet("e02.output", command["spatial"])
        check_spatial(update, spatial)
        self._refs(update)
        self._refs(spatial)
        geometry = update.after.geometry.value
        if geometry is not None:
            artifact = db.find(self.connection, "artifacts", self.scope, geometry.identifier)
            if artifact["kind"] != "reconstruction":
                raise Fault(422, "invalid_revision_geometry")
        image = db.image(self.connection, self.scope, session, update.assessment.event.image_id)
        if image["status"] != "accepted" or update.assessment != decode_packet(
            "capture.assessment", json.loads(image["assessment_json"])
        ):
            raise Fault(409, "accepted_image_required")
        before, after = update.before, update.after
        before_json = canonical(record_packet("reconstruction.state", before))
        after_json = canonical(record_packet("reconstruction.state", after))
        historical = self.connection.execute(
            """SELECT state_json, image_id FROM revisions
               WHERE scope_id = ? AND session_id = ? AND revision = ?""",
            (self.scope, session, after.revision),
        ).fetchone()
        if historical is not None:
            parent = db.revision(self.connection, self.scope, session, before.revision)
            if (
                self._spatial_snapshot(session, after.revision) is not None
                or historical["image_id"] != image["id"]
                or historical["state_json"] != after_json
                or parent["state_json"] != before_json
            ):
                raise Fault(409, "revision_conflict")
            return self._save_spatial(session, after.revision, spatial)

        latest = self.connection.execute(
            """SELECT revision, state_json FROM revisions WHERE scope_id = ? AND session_id = ?
               ORDER BY revision DESC LIMIT 1""",
            (self.scope, session),
        ).fetchone()
        if (latest is None and before.revision != 0) or (
            latest is not None
            and (latest["revision"] != before.revision or latest["state_json"] != before_json)
        ):
            raise Fault(409, "revision_conflict")
        expected = tuple(
            row[0]
            for row in self.connection.execute(
                """SELECT id FROM images WHERE scope_id = ? AND session_id = ? AND status = 'accepted'
               ORDER BY sequence LIMIT ?""",
                (self.scope, session, after.revision),
            )
        )
        if expected != after.accepted_image_ids:
            raise Fault(409, "accepted_image_order_conflict")
        if latest is None:
            self.connection.execute(
                "INSERT INTO revisions(scope_id, session_id, revision, state_json) VALUES (?, ?, 0, ?)",
                (self.scope, session, before_json),
            )
        self.connection.execute(
            """INSERT INTO revisions(scope_id, session_id, revision, predecessor, image_id,
               checkpoint_id, geometry_id, state_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                self.scope,
                session,
                after.revision,
                before.revision,
                image["id"],
                after.checkpoint.identifier,
                after.geometry.value.identifier if after.geometry.value is not None else None,
                after_json,
            ),
        )
        return self._save_spatial(session, after.revision, spatial)

    def _save_spatial(self, session, number, spatial):
        self.connection.execute(
            """INSERT INTO revision_spatial(scope_id, session_id, revision, record_json, created_by)
               VALUES (?, ?, ?, ?, ?)""",
            (
                self.scope,
                session,
                number,
                canonical(record_packet("e02.output", spatial)),
                self.identity,
            ),
        )
        return self.read_revision(session, number)

    def register_model(self, packet):
        record = decode_packet("model.registration", packet)
        if record.contract_version != V1:
            raise Fault(422, "incompatible_model_contract")
        self._refs(record)
        identifier = uuid4().hex
        self.connection.execute(
            """INSERT INTO model_registrations(scope_id, id, model_key, model_revision,
               implementation_id, record_json) VALUES (?, ?, ?, ?, ?, ?)""",
            (
                self.scope,
                identifier,
                record.key.identifier,
                record.key.revision,
                record.implementation.identifier,
                canonical(record_packet("model.registration", record)),
            ),
        )
        return self.read("model_registrations", identifier)

    def add_config(self, packet):
        record = decode_packet("config.pin", packet)
        self._refs(record)
        current = self.connection.execute(
            "SELECT coalesce(max(revision),0) FROM config_versions WHERE scope_id = ? AND profile_id = ?",
            (self.scope, record.profile_id),
        ).fetchone()[0]
        if record.revision != current + 1:
            raise Fault(409, "config_revision_conflict")
        identifier = uuid4().hex
        self.connection.execute(
            "INSERT INTO config_versions VALUES (?, ?, ?, ?, ?, ?)",
            (
                self.scope,
                identifier,
                record.profile_id,
                record.revision,
                record.manifest.identifier,
                canonical(record_packet("config.pin", record)),
            ),
        )
        return self.read("config_versions", identifier)

    def create_job(self, command):
        self.session(command["session_id"], for_write=True)
        db.find(self.connection, "model_registrations", self.scope, command["model_id"])
        db.find(self.connection, "config_versions", self.scope, command["config_id"])
        identifier = uuid4().hex
        self.connection.execute(
            """INSERT INTO jobs(scope_id, id, session_id, model_id, config_id, created_by)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                self.scope,
                identifier,
                command["session_id"],
                command["model_id"],
                command["config_id"],
                self.identity,
            ),
        )
        return self.read("jobs", identifier)

    def add_attempt(self, job_id, command):
        job = db.find(self.connection, "jobs", self.scope, job_id)
        self.session(job["session_id"], for_write=True)
        last = self.connection.execute(
            """SELECT attempt, status FROM job_attempts WHERE scope_id = ? AND job_id = ?
               ORDER BY attempt DESC LIMIT 1""",
            (self.scope, job_id),
        ).fetchone()
        if (last is not None and last["status"] == "succeeded") or command["attempt"] != (
            last["attempt"] + 1 if last is not None else 1
        ):
            raise Fault(409, "job_attempt_conflict")
        self.connection.execute(
            "INSERT INTO job_attempts(scope_id, job_id, attempt, status, created_by) VALUES (?, ?, ?, ?, ?)",
            (self.scope, job_id, command["attempt"], command["status"], self.identity),
        )
        return public_row(db.attempt(self.connection, self.scope, job_id, command["attempt"]))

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
        complete = 0
        submitted = False
        for image in images:
            receipts = self.connection.execute(
                """SELECT completeness, after_revision, record_json FROM evidence
                   WHERE scope_id = ? AND session_id = ? AND image_id = ?""",
                (self.scope, session, image["id"]),
            ).fetchall()
            submitted = submitted or bool(receipts)
            if image["spatial_json"] is None:
                continue
            spatial = decode_packet("e02.output", json.loads(image["spatial_json"]))
            if not self._available_refs(spatial):
                continue
            for receipt in receipts:
                if (
                    receipt["completeness"] == "complete"
                    and receipt["after_revision"] == image["revision"]
                ):
                    record = decode_packet(
                        "capture.image_evidence", json.loads(receipt["record_json"])
                    )
                    if self._available_refs(record):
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

    def _preview_geometry(self, session, number, artifact_id):
        row = self.read_revision(session, number)
        state = decode_packet("reconstruction.state", row["state"])
        if state.phase is not PreviewPhase.PREVIEW:
            raise Fault(422, "preview_required")
        geometry = state.geometry.value
        if artifact_id != row["geometry_id"] or artifact_id != geometry.identifier:
            raise Fault(409, "result_geometry_mismatch")
        artifact = db.find(self.connection, "artifacts", self.scope, artifact_id)
        if artifact["kind"] != "reconstruction" or artifact["sha256"] != geometry.sha256:
            raise Fault(409, "result_geometry_mismatch")
        return geometry

    def add_result(self, command):
        self.principal.own(self.session(command["session_id"])["created_by"])
        geometry = self._preview_geometry(
            command["session_id"], command["revision"], command["artifact_id"]
        )
        self._refs(geometry)
        identifier = uuid4().hex
        self.connection.execute(
            "INSERT INTO results VALUES (?, ?, ?, ?, ?, ?)",
            (
                self.scope,
                identifier,
                command["session_id"],
                command["revision"],
                geometry.identifier,
                self.identity,
            ),
        )
        return self.result(identifier)

    def result(self, identifier):
        row = public_row(db.find(self.connection, "results", self.scope, identifier))
        geometry = self._preview_geometry(row["session_id"], row["revision"], row["artifact_id"])
        total, complete, submitted = self._coverage(row["session_id"], row["revision"])
        available = self._available_refs(geometry)
        if available and total == complete == row["revision"]:
            status = "evidence_complete"
        elif submitted or not available:
            status = "incomplete"
        else:
            status = "staged"
        return {**row, "artifact_sha256": geometry.sha256, "evidence_status": status}

    def add_release(self, command):
        result = self.result(command["result_id"])
        self.principal.own(result["created_by"])
        self._require_complete(result["evidence_status"])
        identifier = uuid4().hex
        self.connection.execute(
            "INSERT INTO releases(scope_id,id,result_id,label,created_by) VALUES (?, ?, ?, ?, ?)",
            (self.scope, identifier, result["id"], command["label"], self.identity),
        )
        return {
            **public_row(db.find(self.connection, "releases", self.scope, identifier)),
            "evidence_status": result["evidence_status"],
        }

    def release(self, identifier, *, require_complete=False):
        row = public_row(db.find(self.connection, "releases", self.scope, identifier))
        status = self.result(row["result_id"])["evidence_status"]
        if require_complete:
            self._require_complete(status)
        return {**row, "evidence_status": status}

    def _require_complete(self, status):
        if status != "evidence_complete":
            raise Fault(409, "result_evidence_incomplete")
