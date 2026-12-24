"""Reconstruction revisions and the spatial snapshot saved with each one."""

import json

from backend import repository as db
from backend.errors import Fault
from backend.evidence_policy import check_spatial
from backend.records.base import RecordBase, public_row
from backend.wire import canonical, decode_packet, record_packet


class ReconstructionRecords(RecordBase):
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
