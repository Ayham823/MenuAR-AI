"""Capture sessions, submitted images and their terminal assessments."""

import json
from uuid import uuid4

from backend import repository as db
from backend.access import ID
from backend.errors import Fault
from backend.records.base import RecordBase, public_row
from backend.wire import canonical, decode_packet, record_packet


class CaptureRecords(RecordBase):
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
