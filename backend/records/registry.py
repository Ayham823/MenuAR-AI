"""Model registrations, configuration pins, jobs and their attempts."""

from uuid import uuid4

from ai.contracts.core import V1
from backend import repository as db
from backend.errors import Fault
from backend.records.base import RecordBase, public_row
from backend.wire import canonical, decode_packet, record_packet


class RegistryRecords(RecordBase):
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
