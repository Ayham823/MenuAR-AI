"""Preview results and private release metadata."""

from uuid import uuid4

from ai.contracts.reconstruction import PreviewPhase
from backend import repository as db
from backend.errors import Fault
from backend.records.base import RecordBase, public_row
from backend.wire import decode_packet


class ResultRecords(RecordBase):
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
