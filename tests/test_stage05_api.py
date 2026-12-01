"""Synthetic HTTP, authorization, transaction and Stage 04 round-trip tests."""

import sqlite3
import unittest
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4
from zlib import compress, crc32

from fastapi.testclient import TestClient

from ai.contracts.capture import (
    CaptureAssessment,
    CaptureDisposition,
    CaptureEvent,
    CaptureGate,
    ImageGrid,
    MaskKind,
    MaskRef,
)
from ai.contracts.core import (
    V1,
    ArtifactRef,
    Availability,
    ContractVersion,
    Evidence,
    Knowledge,
    Observation,
)
from ai.contracts.decision import Action, ActionOption, DecisionOutput
from ai.contracts.evidence import (
    DatasetPartition,
    DatasetPin,
    HumanCorrection,
    ImageEvidence,
    ImageOutcome,
    ModelUse,
    RunLineage,
    RuntimeTrace,
)
from ai.contracts.reconstruction import (
    ConfidenceDimensions,
    MetricAssessment,
    MetricStatus,
    PreviewPhase,
    QualityReport,
    ReconstructionState,
    ReconstructionUpdate,
)
from ai.contracts.spatial import (
    CameraPose,
    Frame,
    FrameKind,
    LengthUnit,
    PinholeIntrinsics,
    SpatialObservation,
    SpatialResult,
)
from ai.registry import ComputeDevice, ConfigPin, EngineId, ModelKey, RegistryEntry
from backend.access import Principal, provision
from backend.app import create_app
from backend.database import transaction
from backend.errors import Fault
from backend.settings import Settings
from backend.wire import CONTRACTS, canonical, decode_packet, record_packet

UNKNOWN = Observation.unknown("synthetic field unavailable")
MISSING = Evidence.unavailable("synthetic field unavailable")


def synthetic_png(red):
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", compress(bytes((0, red, 0, 0))))
        + chunk(b"IEND", b"")
    )


class APITests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            Path(self.enterContext(TemporaryDirectory())), max_artifact_bytes=1024
        )
        self.app = create_app(self.settings)
        self.client = self.enterContext(TestClient(self.app, raise_server_exceptions=False))
        self.actor = self.grant()
        self.scope = self.actor[0].scope

    def grant(
        self,
        *,
        audience="research",
        purpose="development",
        role="operator",
        scope=None,
        identity=None,
    ):
        principal = Principal(
            identity or uuid4().hex, scope or uuid4().hex, audience, purpose, role
        )
        token = uuid4().hex + uuid4().hex
        with transaction(self.settings.database, write=True) as connection:
            provision(connection, principal, token)
        return principal, token

    def request(self, method, path, *, actor=None, scope=None, body=None, key=None):
        principal, token = self.actor if actor is None else actor
        headers = {"Authorization": f"Bearer {token}", "Idempotency-Key": key or uuid4().hex}
        return self.client.request(
            method, f"/api/v1/scopes/{scope or principal.scope}{path}", json=body, headers=headers
        )

    def success(self, response, status=201):
        self.assertEqual(response.status_code, status, response.text)
        return response.json()

    def error(self, response, code, status):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.json()["error"]["code"], code)
        self.assertEqual(response.json()["error"]["request_id"], response.headers["x-request-id"])

    def upload(
        self,
        content=b"synthetic manifest",
        *,
        kind="manifest",
        media="application/json",
        actor=None,
    ):
        command = {
            "kind": kind,
            "media_type": media,
            "sha256": sha256(content).hexdigest(),
            "content_b64": b64encode(content).decode("ascii"),
        }
        row = self.success(self.request("POST", "/artifacts", body=command, actor=actor))
        return ArtifactRef(row["id"], row["sha256"])

    def start_session(self):
        return self.success(self.request("POST", "/sessions", body={"label": "synthetic"}))["id"]

    def make_image(self, session, ordinal=1, *, original=None):
        if original is None:
            original = self.upload(synthetic_png(ordinal), kind="image", media="image/png")
        return CaptureEvent(
            session,
            uuid4().hex,
            ordinal,
            datetime(2026, 12, 1, tzinfo=UTC),
            original,
            ImageGrid(1, 1),
        )

    def submit(self, image):
        return self.request(
            "POST", f"/sessions/{image.session_id}/images", body=record_packet("e01.input", image)
        )

    def assess(self, image, *, accepted=True):
        result = CaptureAssessment(
            image,
            CaptureGate.SPATIAL,
            CaptureDisposition.ACCEPTED if accepted else CaptureDisposition.REJECTED,
            "synthetic decision",
        )
        response = self.request(
            "PATCH",
            f"/sessions/{image.session_id}/images/{image.image_id}",
            body=record_packet("capture.assessment", result),
        )
        self.success(response, 200)
        return result

    def capture(self, session, ordinal=1, *, accepted=True):
        image = self.make_image(session, ordinal)
        self.success(self.submit(image))
        return self.assess(image, accepted=accepted)

    def initial(self, session):
        frame = Frame("synthetic-session", FrameKind.SESSION, LengthUnit.SCENE)
        return ReconstructionState(session, 0, (), frame, PreviewPhase.COLLECTING, UNKNOWN)

    def transition(self, assessment, before, *, preview=False):
        checkpoint = self.upload()
        geometry = (
            self.upload(b"synthetic mesh", kind="reconstruction", media="model/gltf-binary")
            if preview
            else None
        )
        after = ReconstructionState(
            before.session_id,
            before.revision + 1,
            (*before.accepted_image_ids, assessment.event.image_id),
            before.frame,
            PreviewPhase.PREVIEW if preview else PreviewPhase.COLLECTING,
            Observation(Knowledge.ESTIMATED, geometry, "fixture", (checkpoint,))
            if preview
            else UNKNOWN,
            checkpoint if preview else None,
            checkpoint,
        )
        return ReconstructionUpdate(assessment, before, after)

    def spatial(self, update):
        event = update.assessment.event
        frame = update.after.frame
        source = update.after.checkpoint
        camera = Frame(f"camera-{event.image_id}", FrameKind.CAMERA, frame.unit)
        pose = CameraPose(camera, frame, ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (event.sequence, 0, 1))
        intrinsics = PinholeIntrinsics(event.grid, 1, 1, 0, 0, source)
        observation = SpatialObservation(
            event.original,
            Observation(Knowledge.ESTIMATED, intrinsics, "synthetic calibration", (source,)),
            Observation(Knowledge.ESTIMATED, pose, "synthetic pose", (source,)),
            UNKNOWN,
            UNKNOWN,
            UNKNOWN,
        )
        return SpatialResult(
            update.assessment,
            Observation(
                Knowledge.ESTIMATED,
                observation,
                "synthetic E02 snapshot",
                (source,),
            ),
        )

    def save_revision(self, update, *, key=None, spatial=None):
        return self.request(
            "POST",
            f"/sessions/{update.after.session_id}/revisions",
            body={
                "update": record_packet("e03.output", update),
                "spatial": record_packet("e02.output", spatial or self.spatial(update)),
            },
            key=key,
        )

    def pinned_job(self, session):
        artifact = self.upload()
        model = RegistryEntry(
            ModelKey(f"synthetic-{uuid4().hex}", "1"),
            EngineId.CAPTURE,
            "synthetic-adapter",
            V1,
            artifact,
            artifact,
            artifact,
            (ComputeDevice.CPU,),
        )
        pin = ConfigPin(f"synthetic-profile-{uuid4().hex}", 1, artifact)
        incompatible = replace(model, contract_version=ContractVersion(2, 0))
        self.error(
            self.request("POST", "/models", body=record_packet("model.registration", incompatible)),
            "incompatible_model_contract",
            422,
        )
        model_id = self.success(
            self.request("POST", "/models", body=record_packet("model.registration", model))
        )["id"]
        config_id = self.success(
            self.request("POST", "/configurations", body=record_packet("config.pin", pin))
        )["id"]
        job = self.success(
            self.request(
                "POST",
                "/jobs",
                body={"session_id": session, "model_id": model_id, "config_id": config_id},
            )
        )["id"]
        return model, pin, job

    def evidence_record(self, update, *, complete=True, binding=None, attempt=1):
        if binding is None:
            binding = self.pinned_job(update.after.session_id)
            self.success(
                self.request(
                    "POST",
                    f"/jobs/{binding[2]}/attempts",
                    body={"attempt": attempt, "status": "succeeded"},
                )
            )
        model, pin, job = binding
        lineage = RunLineage(
            job,
            attempt,
            "synthetic",
            pin.manifest,
            pin,
            (ModelUse(model.key, model.implementation, MISSING),),
            Evidence.available(DatasetPin(pin.manifest, DatasetPartition.SYNTHETIC_FIXTURE)),
            MISSING,
        )
        record = ImageEvidence(
            assessment=update.assessment,
            lineage=lineage,
            outcome=ImageOutcome.COLLECTED
            if update.after.phase is PreviewPhase.COLLECTING
            else ImageOutcome.IMPROVED,
            outcome_reason="synthetic",
            screening_checks=MISSING,
            preprocessed=MISSING,
            masks=MISSING,
            spatial=Evidence.available(self.spatial(update).observation.value),
            angle_deg=UNKNOWN,
            before=Evidence.available(update.before),
            after=Evidence.available(update.after),
            metric=MISSING,
            quality=MISSING,
            material=MISSING,
            decision=MISSING,
            resources=MISSING,
        )
        if not complete:
            return record

        source = self.upload(b'{"fixture":"evidence"}', kind="evidence")
        mask = self.upload(synthetic_png(255), kind="image", media="image/png")
        event = update.assessment.event
        action = ActionOption(Action.CALIBRATE, "fixture", UNKNOWN, (source,))
        metric, quality = MISSING, MISSING
        if update.after.phase is PreviewPhase.PREVIEW:
            metric = Evidence.available(
                MetricAssessment(
                    update.after,
                    MetricStatus.NEEDS_CALIBRATION,
                    (),
                    UNKNOWN,
                    UNKNOWN,
                    UNKNOWN,
                    UNKNOWN,
                    UNKNOWN,
                )
            )
            quality = Evidence.available(
                QualityReport(
                    update.after,
                    ConfidenceDimensions(*(UNKNOWN for _ in range(7))),
                    UNKNOWN,
                    (),
                    UNKNOWN,
                    UNKNOWN,
                    UNKNOWN,
                )
            )
        return replace(
            record,
            screening_checks=Evidence.available(source),
            preprocessed=Evidence(Availability.NOT_APPLICABLE, None, "original image registered"),
            masks=Evidence.available(
                (MaskRef(mask, event.original, event.grid, MaskKind.FOREGROUND),)
            ),
            decision=Evidence.available(DecisionOutput(update.assessment, source, action, (), ())),
            resources=Evidence.available(
                RuntimeTrace(
                    Observation(Knowledge.MEASURED, 0.01, "fixture timer", (source,)),
                    Observation(Knowledge.MEASURED, 32, "fixture memory", (source,)),
                    UNKNOWN,
                )
            ),
            metric=metric,
            quality=quality,
        )

    def save_evidence(self, record, *, key=None):
        return self.request(
            "POST",
            f"/sessions/{record.assessment.event.session_id}/evidence",
            body=record_packet("capture.image_evidence", record),
            key=key,
        )

    def test_health_and_openapi_have_no_local_paths(self):
        self.assertEqual(self.client.get("/health/live").json(), {"status": "live"})
        self.assertEqual(self.client.get("/health/ready").json(), {"status": "ready"})
        document = self.client.get("/openapi.json").json()
        self.assertIn("HTTPBearer", document["components"]["securitySchemes"])
        path = "/api/v1/scopes/{scope_id}/sessions/{session_id}/images"
        error_schema = document["paths"][path]["post"]["responses"]["422"]["content"]
        self.assertEqual(
            error_schema["application/json"]["schema"]["$ref"], "#/components/schemas/ErrorResponse"
        )
        self.assertEqual(
            document["paths"][path]["post"]["externalDocs"]["url"], "/api/v1/contracts/e01.input"
        )
        for name in CONTRACTS:
            schema = self.success(self.client.get(f"/api/v1/contracts/{name}"), 200)
            self.assertFalse(schema["additionalProperties"])
            self.assertEqual(schema["properties"]["schema"]["const"], name)

    def test_capture_assignment_and_wire_round_trip(self):
        session = self.start_session()
        image = self.make_image(session)
        saved = self.success(self.submit(image))
        self.assertEqual(decode_packet("e01.input", saved["event"]), image)
        accepted = self.assess(image)
        returned = self.success(
            self.request("GET", f"/sessions/{session}/images/{image.image_id}"), 200
        )
        self.assertEqual(decode_packet("capture.assessment", returned["assessment"]), accepted)
        self.error(
            self.request(
                "PATCH",
                f"/sessions/{session}/images/{image.image_id}",
                body=record_packet("capture.assessment", accepted),
            ),
            "capture_assessment_conflict",
            409,
        )

    def test_invalid_contract_versions_nested_fields_and_scalar_types(self):
        session = self.start_session()
        image = self.make_image(session)
        for field, value in (
            ("version", {"major": 1, "minor": 1}),
            ("payload", {**record_packet("e01.input", image)["payload"], "extra": 1}),
        ):
            record = record_packet("e01.input", image)
            record[field] = value
            self.error(
                self.request("POST", f"/sessions/{session}/images", body=record),
                "incompatible_contract" if field == "version" else "invalid_contract",
                422,
            )
        bad = record_packet("e01.input", image)
        bad["payload"]["grid"]["width_px"] = True
        self.error(
            self.request("POST", f"/sessions/{session}/images", body=bad), "invalid_contract", 422
        )
        bad = record_packet("e01.input", image)
        bad["payload"]["sequence"] = "1"
        self.error(
            self.request("POST", f"/sessions/{session}/images", body=bad), "invalid_contract", 422
        )
        self.success(self.submit(image))

    def test_request_boundary_rejects_duplicate_json_fields_nonfinite_and_oversize(self):
        prefix = f"/api/v1/scopes/{self.scope}/sessions"
        headers = {
            "Authorization": f"Bearer {self.actor[1]}",
            "Idempotency-Key": "size-check",
            "Content-Type": "application/json",
        }
        for body in (
            '{"label":"a","label":"b"}',
            '{"label":1e500}',
            '{"label":NaN}',
            '{"label":9223372036854775808}',
            r'{"label":"\ud800"}',
            "{",
        ):
            self.error(self.client.post(prefix, content=body, headers=headers), "invalid_json", 422)
        self.error(
            self.client.post(
                prefix, content=b"x" * (self.settings.max_request_bytes + 1), headers=headers
            ),
            "request_too_large",
            413,
        )
        self.error(self.client.post(prefix, content="plain"), "json_required", 415)

    def test_idempotent_session_write_and_conflicting_reuse(self):
        first = self.success(self.request("POST", "/sessions", body={"label": "one"}, key="same"))
        replay = self.success(self.request("POST", "/sessions", body={"label": "one"}, key="same"))
        self.assertEqual(first, replay)
        self.error(
            self.request("POST", "/sessions", body={"label": "two"}, key="same"),
            "idempotency_conflict",
            409,
        )
        with transaction(self.settings.database) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM sessions").fetchone()[0], 1)

    def test_concurrent_duplicate_request_has_one_committed_result(self):
        def create(_):
            return self.success(
                self.request("POST", "/sessions", body={"label": "parallel"}, key="race")
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            first, second = executor.map(create, range(2))
        self.assertEqual(first, second)
        with transaction(self.settings.database) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM sessions").fetchone()[0], 1)

    def test_route_and_body_identity_mismatch_cannot_change_assessment(self):
        session = self.start_session()
        image = self.make_image(session)
        self.success(self.submit(image))
        foreign = replace(image, session_id=uuid4().hex)
        for record, code in (
            (
                CaptureAssessment(
                    foreign, CaptureGate.SPATIAL, CaptureDisposition.ACCEPTED, "fixture"
                ),
                "foreign_capture_event",
            ),
            (
                CaptureAssessment(
                    image, CaptureGate.SCREENING, CaptureDisposition.ACCEPTED, "fixture"
                ),
                "spatial_acceptance_required",
            ),
        ):
            self.error(
                self.request(
                    "PATCH",
                    f"/sessions/{session}/images/{image.image_id}",
                    body=record_packet("capture.assessment", record),
                ),
                code,
                422,
            )
        self.assess(image)

    def test_close_requires_terminal_images_and_prevents_later_submissions(self):
        session = self.start_session()
        image = self.make_image(session)
        self.success(self.submit(image))
        self.error(
            self.request("PATCH", f"/sessions/{session}", body={"status": "closed"}),
            "pending_images",
            409,
        )
        self.assess(image, accepted=False)
        closed = self.success(
            self.request("PATCH", f"/sessions/{session}", body={"status": "closed"}), 200
        )
        self.assertEqual(closed["status"], "closed")
        self.error(self.submit(self.make_image(session, 2)), "session_closed", 409)

    def test_revision_history_cas_and_release_binding(self):
        session = self.start_session()
        first = self.transition(self.capture(session), self.initial(session))
        self.success(self.save_revision(first, key="first"))
        self.success(self.save_revision(first, key="first"))
        self.error(self.save_revision(first), "revision_conflict", 409)
        second = self.transition(self.capture(session, 2), first.after, preview=True)
        self.success(self.save_revision(second))
        for state in (first.before, first.after, second.after):
            got = self.success(
                self.request("GET", f"/sessions/{session}/revisions/{state.revision}"), 200
            )
            self.assertEqual(decode_packet("reconstruction.state", got["state"]), state)
        body = {
            "session_id": session,
            "revision": 2,
            "artifact_id": second.after.geometry.value.identifier,
        }
        result = self.success(self.request("POST", "/results", body=body))
        self.assertEqual(result["evidence_status"], "staged")
        for update in (first, second):
            self.assertEqual(
                self.success(self.save_evidence(self.evidence_record(update)))["completeness"],
                "complete",
            )
        release = self.success(
            self.request(
                "POST", "/releases", body={"result_id": result["id"], "label": "candidate"}
            )
        )
        self.assertEqual(
            self.success(self.request("GET", f"/releases/{release['id']}"), 200), release
        )
        self.error(
            self.request("POST", "/results", body={**body, "revision": 1}), "preview_required", 422
        )

    def test_revision_requires_prior_accepted_images_and_rolls_back(self):
        session = self.start_session()
        self.capture(session)
        second = self.capture(session, 2)
        skip = self.transition(second, self.initial(session))
        self.error(self.save_revision(skip), "accepted_image_order_conflict", 409)
        self.assertEqual(self.request("GET", f"/sessions/{session}/revisions/0").status_code, 404)

    def test_foreign_artifact_and_digest_mismatch_rejected_before_image_write(self):
        session = self.start_session()
        other = self.grant()
        foreign = self.upload(synthetic_png(42), kind="image", media="image/png", actor=other)
        self.error(self.submit(self.make_image(session, original=foreign)), "not_found", 404)
        image = self.make_image(session)
        bad = replace(image.original, sha256=sha256(b"changed").hexdigest())
        self.error(self.submit(replace(image, original=bad)), "artifact_digest_mismatch", 422)
        self.success(self.submit(image))

    def test_scope_owner_read_only_and_revocation(self):
        session = self.start_session()
        other_operator = self.grant(scope=self.scope)
        reader = self.grant(scope=self.scope, role="reader")
        self.success(self.request("GET", f"/sessions/{session}", actor=reader), 200)
        self.error(
            self.request(
                "PATCH", f"/sessions/{session}", body={"status": "closed"}, actor=other_operator
            ),
            "not_found",
            404,
        )
        self.error(
            self.request("POST", "/sessions", body={"label": "denied"}, actor=reader),
            "forbidden",
            403,
        )
        with transaction(self.settings.database, write=True) as connection:
            connection.execute(
                "UPDATE grants SET active = 0 WHERE identity_id = ?", (reader[0].identity,)
            )
        self.error(
            self.request("GET", f"/sessions/{session}", actor=reader),
            "authentication_required",
            401,
        )

    def test_platform_and_locked_test_scope_access(self):
        restaurant = self.grant(audience="restaurant", purpose="restaurant")
        second_restaurant = self.grant(audience="restaurant", purpose="restaurant")
        control = self.grant(audience="control", purpose="administration", role="administrator")
        locked = self.grant(audience="control", purpose="locked_test", role="custodian")
        scope_session = self.success(
            self.request(
                "POST", "/sessions", body={"label": "restaurant synthetic"}, actor=restaurant
            )
        )
        self.error(
            self.request("GET", f"/sessions/{scope_session['id']}", actor=second_restaurant),
            "not_found",
            404,
        )
        restricted = self.upload(b"synthetic custody probe", actor=locked)
        for actor in (self.actor, restaurant, control):
            self.error(
                self.request(
                    "GET",
                    f"/artifacts/{restricted.identifier}/content",
                    actor=actor,
                    scope=locked[0].scope,
                ),
                "not_found",
                404,
            )
        self.success(self.request("GET", f"/artifacts/{restricted.identifier}", actor=locked), 200)
        self.error(
            self.request("GET", f"/models/{uuid4().hex}", actor=restaurant), "forbidden", 403
        )
        with self.assertRaises(Fault):
            with transaction(self.settings.database, write=True) as connection:
                provision(connection, replace(locked[0], role="operator"), uuid4().hex)

    def test_job_attempt_sequence_and_provenance_evidence_round_trip(self):
        session = self.start_session()
        transition = self.transition(self.capture(session), self.initial(session))
        self.success(self.save_revision(transition))
        model, pin, job = self.pinned_job(session)
        path = f"/jobs/{job}/attempts"
        self.error(
            self.request("POST", path, body={"attempt": 2, "status": "succeeded"}),
            "job_attempt_conflict",
            409,
        )
        self.success(self.request("POST", path, body={"attempt": 1, "status": "failed"}))
        self.success(self.request("POST", path, body={"attempt": 2, "status": "succeeded"}))
        self.error(
            self.request("POST", path, body={"attempt": 3, "status": "succeeded"}),
            "job_attempt_conflict",
            409,
        )
        record = self.evidence_record(transition, binding=(model, pin, job), attempt=2)
        lineage = record.lineage
        write_path = f"/sessions/{session}/evidence"
        forbidden = replace(
            record,
            lineage=replace(
                lineage,
                dataset=Evidence.available(DatasetPin(pin.manifest, DatasetPartition.LOCKED_TEST)),
            ),
        )
        self.error(
            self.request(
                "POST", write_path, body=record_packet("capture.image_evidence", forbidden)
            ),
            "dataset_purpose_forbidden",
            403,
        )
        wrong_pin = replace(
            record, lineage=replace(lineage, configuration=replace(pin, revision=2))
        )
        self.error(
            self.request(
                "POST", write_path, body=record_packet("capture.image_evidence", wrong_pin)
            ),
            "provenance_pin_mismatch",
            422,
        )
        foreign_correction = replace(
            record,
            corrections=(
                HumanCorrection(uuid4().hex, "fixture", pin.manifest, self.upload(b"correction")),
            ),
        )
        self.error(
            self.request(
                "POST", write_path, body=record_packet("capture.image_evidence", foreign_correction)
            ),
            "correction_actor_forbidden",
            403,
        )
        result = self.success(
            self.request("POST", write_path, body=record_packet("capture.image_evidence", record))
        )
        saved = self.success(self.request("GET", f"/evidence/{result['id']}"), 200)
        self.assertEqual(decode_packet("capture.image_evidence", saved["record"]), record)

    def test_result_rejects_different_artifact_ids_even_for_same_digest(self):
        session = self.start_session()
        first = self.transition(self.capture(session), self.initial(session))
        self.success(self.save_revision(first))
        preview = self.transition(self.capture(session, 2), first.after, preview=True)
        manifest_geometry = replace(preview.after.geometry, value=preview.after.checkpoint)
        self.error(
            self.save_revision(
                replace(preview, after=replace(preview.after, geometry=manifest_geometry))
            ),
            "invalid_revision_geometry",
            422,
        )
        self.success(self.save_revision(preview))
        geometry = preview.after.geometry.value
        for data in (b"synthetic mesh", b"unrelated synthetic mesh"):
            substitute = self.upload(data, kind="reconstruction", media="model/gltf-binary")
            wrong = {"session_id": session, "revision": 2, "artifact_id": substitute.identifier}
            self.error(
                self.request("POST", "/results", body=wrong), "result_geometry_mismatch", 409
            )
            with (
                self.assertRaises(sqlite3.IntegrityError),
                transaction(self.settings.database, write=True) as connection,
            ):
                connection.execute(
                    "INSERT INTO results VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        self.scope,
                        uuid4().hex,
                        session,
                        2,
                        substitute.identifier,
                        self.actor[0].identity,
                    ),
                )
        row = self.success(
            self.request(
                "POST",
                "/results",
                body={"session_id": session, "revision": 2, "artifact_id": geometry.identifier},
            )
        )
        self.assertEqual(row["artifact_sha256"], geometry.sha256)

    def test_capture_can_close_before_processing_and_evidence_finishes(self):
        session = self.start_session()
        path = f"/sessions/{session}"
        update = self.transition(self.capture(session), self.initial(session))
        close = self.success(
            self.request("PATCH", path, body={"status": "closed"}, key="close"), 200
        )
        self.assertEqual((close["status"], close["processing_status"]), ("closed", "incomplete"))
        self.error(self.submit(self.make_image(session, 2)), "session_closed", 409)
        self.success(self.save_revision(update))
        self.assertEqual(
            self.success(self.request("GET", path), 200)["processing_status"], "incomplete"
        )
        self.success(self.save_evidence(self.evidence_record(update)))
        finished = self.success(
            self.request("PATCH", path, body={"status": "closed"}, key="close"), 200
        )
        self.assertEqual(
            (finished["status"], finished["processing_status"]), ("closed", "complete")
        )

    def test_restaurant_capture_can_close_without_reconstruction_or_evidence(self):
        self.actor = self.grant(audience="restaurant", purpose="restaurant")
        self.scope = self.actor[0].scope
        session = self.start_session()
        update = self.transition(self.capture(session), self.initial(session))
        self.error(self.save_revision(update), "forbidden", 403)
        status = self.success(
            self.request("PATCH", f"/sessions/{session}", body={"status": "closed"}), 200
        )
        self.assertEqual(
            (status["status"], status["processing_status"]), ("closed", "capture_only")
        )

    def test_revision_spatial_and_successful_evidence_must_match_exact_snapshot(self):
        session = self.start_session()
        update = self.transition(self.capture(session), self.initial(session))
        snapshot = self.spatial(update)
        observed = snapshot.observation.value
        pose, intrinsics = observed.pose.value, observed.intrinsics.value
        wrong_frame = replace(
            observed.pose, value=replace(pose, session=replace(pose.session, identifier="foreign"))
        )
        wrong_grid = replace(observed.intrinsics, value=replace(intrinsics, grid=ImageGrid(2, 2)))
        for mismatch in (
            replace(observed, pose=wrong_frame),
            replace(observed, intrinsics=wrong_grid),
        ):
            changed = replace(snapshot, observation=replace(snapshot.observation, value=mismatch))
            self.error(
                self.save_revision(update, spatial=changed), "spatial_revision_mismatch", 422
            )
        self.assertEqual(self.request("GET", f"/sessions/{session}/revisions/0").status_code, 404)
        self.success(self.save_revision(update))
        record = self.evidence_record(update)
        wrong_pose = replace(observed.pose, value=replace(pose, translation=(5, 0, 1)))
        wrong_focal = replace(observed.intrinsics, value=replace(intrinsics, fx_px=2))
        for mismatch in (
            replace(observed, pose=UNKNOWN),
            replace(observed, intrinsics=UNKNOWN),
            replace(observed, pose=wrong_pose),
            replace(observed, intrinsics=wrong_focal),
        ):
            wrong = replace(record, spatial=Evidence.available(mismatch))
            self.error(self.save_evidence(wrong, key="regain"), "spatial_evidence_mismatch", 422)
        saved = self.success(self.save_evidence(record, key="regain"))
        self.assertEqual(saved["completeness"], "complete")
        self.assertEqual(self.success(self.save_evidence(record, key="regain")), saved)

    def test_release_waits_for_each_complete_record_and_rechecks_after_storage_failure(self):
        session = self.start_session()
        first = self.transition(self.capture(session), self.initial(session))
        self.success(self.save_revision(first))
        preview = self.transition(self.capture(session, 2), first.after, preview=True)
        self.success(self.save_revision(preview))
        body = {
            "session_id": session,
            "revision": 2,
            "artifact_id": preview.after.geometry.value.identifier,
        }
        result = self.success(self.request("POST", "/results", body=body, key="result"))
        self.assertEqual(result["evidence_status"], "staged")
        release_body = {"result_id": result["id"], "label": "preview candidate"}

        def release():
            return self.request("POST", "/releases", body=release_body, key="release")

        self.error(release(), "result_evidence_incomplete", 409)
        partial = self.evidence_record(first, complete=False)
        self.assertEqual(self.success(self.save_evidence(partial))["completeness"], "incomplete")
        for update in (first, preview):
            row = self.success(self.request("POST", "/results", body=body, key="result"))
            self.assertEqual((row["id"], row["evidence_status"]), (result["id"], "incomplete"))
            self.error(release(), "result_evidence_incomplete", 409)
            if update.after.phase is PreviewPhase.PREVIEW:
                missing_quality = replace(self.evidence_record(update), quality=MISSING)
                incomplete = self.success(self.save_evidence(missing_quality))
                self.assertEqual(incomplete["completeness"], "incomplete")
                self.error(release(), "result_evidence_incomplete", 409)
            record = self.evidence_record(update)
            self.success(self.save_evidence(record))
        finished = self.success(release())
        self.assertEqual(finished["evidence_status"], "evidence_complete")
        evidence_path = self.settings.root / "blobs" / record.screening_checks.value.identifier
        original = evidence_path.read_bytes()
        evidence_path.write_bytes(b"x" * len(original))
        url = f"/releases/{finished['id']}"
        self.assertEqual(
            self.success(self.request("GET", url), 200)["evidence_status"], "incomplete"
        )
        self.error(release(), "result_evidence_incomplete", 409)
        evidence_path.write_bytes(original)
        self.assertEqual(self.success(release()), finished)

    def test_spatial_insert_failure_rolls_back_revision_then_same_key_recovers(self):
        session = self.start_session()
        update = self.transition(self.capture(session), self.initial(session))
        with transaction(self.settings.database, write=True) as connection:
            connection.execute(
                "CREATE TRIGGER fixture_spatial_failure BEFORE INSERT ON revision_spatial "
                "BEGIN SELECT RAISE(ABORT, 'fixture write failure'); END"
            )
        self.error(self.save_revision(update, key="retry"), "constraint_conflict", 409)
        self.assertEqual(self.request("GET", f"/sessions/{session}/revisions/0").status_code, 404)
        with transaction(self.settings.database, write=True) as connection:
            connection.execute("DROP TRIGGER fixture_spatial_failure")
        saved = self.success(self.save_revision(update, key="retry"))
        self.assertEqual(decode_packet("e02.output", saved["spatial"]), self.spatial(update))
        self.assertEqual(self.success(self.save_revision(update, key="retry")), saved)

    def test_recover_existing_revision_without_overwriting_its_history(self):
        session = self.start_session()
        update = self.transition(self.capture(session), self.initial(session))
        before, after = update.before, update.after
        with transaction(self.settings.database, write=True) as connection:
            connection.execute(
                "INSERT INTO revisions(scope_id, session_id, revision, state_json) VALUES (?, ?, 0, ?)",
                (self.scope, session, canonical(record_packet("reconstruction.state", before))),
            )
            connection.execute(
                """INSERT INTO revisions(scope_id, session_id, revision, predecessor, image_id,
                   checkpoint_id, state_json) VALUES (?, ?, 1, 0, ?, ?, ?)""",
                (
                    self.scope,
                    session,
                    after.accepted_image_ids[-1],
                    after.checkpoint.identifier,
                    canonical(record_packet("reconstruction.state", after)),
                ),
            )
        endpoint = f"/sessions/{session}/revisions/1"
        historical = self.success(self.request("GET", endpoint), 200)
        self.assertIsNone(historical["spatial"])
        record = self.evidence_record(update)
        self.error(self.save_evidence(record, key="receipt"), "spatial_evidence_not_committed", 409)
        changed = replace(update, after=replace(after, checkpoint=self.upload()))
        self.error(self.save_revision(changed, key="anchor"), "revision_conflict", 409)
        recovered = self.success(self.save_revision(update, key="anchor"))
        self.assertEqual(recovered["state"], historical["state"])
        self.assertEqual(recovered["created_at"], historical["created_at"])
        self.assertEqual(decode_packet("e02.output", recovered["spatial"]), self.spatial(update))
        self.assertEqual(
            self.success(self.save_evidence(record, key="receipt"))["completeness"], "complete"
        )
        self.assertEqual(self.success(self.save_revision(update, key="anchor")), recovered)

    def test_historical_release_metadata_does_not_override_evidence_gate(self):
        session = self.start_session()
        first = self.transition(self.capture(session), self.initial(session))
        self.success(self.save_revision(first))
        preview = self.transition(self.capture(session, 2), first.after, preview=True)
        self.success(self.save_revision(preview))
        result = self.success(
            self.request(
                "POST",
                "/results",
                body={
                    "session_id": session,
                    "revision": 2,
                    "artifact_id": preview.after.geometry.value.identifier,
                },
            )
        )
        identifier = uuid4().hex
        endpoint = f"/api/v1/scopes/{self.scope}/releases"
        command = {"result_id": result["id"], "label": "old candidate"}
        with transaction(self.settings.database, write=True) as connection:
            connection.execute(
                "INSERT INTO releases(scope_id, id, result_id, label, created_by) VALUES (?, ?, ?, ?, ?)",
                (self.scope, identifier, result["id"], command["label"], self.actor[0].identity),
            )
            connection.execute(
                "INSERT INTO idempotency VALUES (?, ?, ?, ?, ?, ?)",
                (
                    self.scope,
                    self.actor[0].identity,
                    f"POST {endpoint}",
                    "old-key",
                    sha256(canonical(command).encode("ascii")).hexdigest(),
                    canonical({"id": identifier}),
                ),
            )
        historical = self.success(self.request("GET", f"/releases/{identifier}"), 200)
        self.assertEqual(historical["evidence_status"], "staged")
        self.error(
            self.request("POST", "/releases", body=command, key="old-key"),
            "result_evidence_incomplete",
            409,
        )

    def test_upload_retry_hash_and_file_integrity(self):
        data = b"synthetic bytes"
        command = {
            "kind": "manifest",
            "media_type": "application/octet-stream",
            "sha256": sha256(data).hexdigest(),
            "content_b64": b64encode(data).decode("ascii"),
        }
        self.error(
            self.request("POST", "/artifacts", body={**command, "sha256": "0" * 64}),
            "artifact_digest_mismatch",
            422,
        )
        first = self.success(self.request("POST", "/artifacts", body=command, key="asset"))
        self.assertEqual(
            first, self.success(self.request("POST", "/artifacts", body=command, key="asset"))
        )
        self.assertEqual(first["version"], 1)
        url = f"/artifacts/{first['id']}/content"
        self.assertEqual(self.request("GET", url).content, data)
        blob = self.settings.root / "blobs" / first["id"]
        blob.write_bytes(b"x" * len(data))
        self.error(self.request("GET", url), "artifact_unavailable", 409)
        blob.rename(blob.with_suffix(".fixture"))
        self.error(self.request("GET", url), "artifact_unavailable", 409)
        self.assertNotIn(str(self.settings.root), self.request("GET", url).text)
        with transaction(self.settings.database, write=True) as connection:
            report = self.app.state.service.store.recover(connection)
            self.assertEqual(report, {"quarantined": 0, "unavailable": 1, "skipped": 1})
            self.assertEqual(connection.execute("SELECT count(*) FROM artifacts").fetchone()[0], 1)

    def test_artifact_foreign_and_pathlike_lookup_never_serves_bytes(self):
        artifact = self.upload()
        other = self.grant()
        self.error(
            self.request("GET", f"/artifacts/{artifact.identifier}/content", actor=other),
            "not_found",
            404,
        )
        self.assertEqual(self.request("GET", "/artifacts/not-an-id/content").status_code, 422)
        direct = self.client.get(
            f"/api/v1/scopes/{self.scope}/artifacts/{artifact.identifier}/content"
        )
        self.error(direct, "authentication_required", 401)

    def test_filesystem_failure_keeps_staged_bytes_private(self):
        command = {
            "kind": "manifest",
            "media_type": "application/json",
            "sha256": sha256(b"x").hexdigest(),
            "content_b64": "eA==",
        }
        with patch("backend.storage.os.replace", side_effect=OSError("synthetic private path")):
            response = self.request("POST", "/artifacts", body=command)
        self.error(response, "internal_error", 500)
        self.assertNotIn("synthetic private path", response.text)
        self.assertEqual(len(list((self.settings.root / "staging").iterdir())), 1)
        with transaction(self.settings.database, write=True) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM artifacts").fetchone()[0], 0)
            self.assertEqual(self.app.state.service.store.recover(connection)["quarantined"], 1)

    def test_after_publish_database_rollback_quarantines_orphan_not_committed_asset(self):
        committed = self.upload()
        with transaction(self.settings.database, write=True) as connection:
            connection.execute(
                "CREATE TRIGGER inject_failure BEFORE INSERT ON idempotency "
                "BEGIN SELECT RAISE(ABORT, 'fixture rollback'); END"
            )
        command = {
            "kind": "manifest",
            "media_type": "application/json",
            "sha256": sha256(b"x").hexdigest(),
            "content_b64": "eA==",
        }
        self.error(self.request("POST", "/artifacts", body=command), "constraint_conflict", 409)
        self.assertEqual(len(list((self.settings.root / "blobs").iterdir())), 2)
        with transaction(self.settings.database, write=True) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM artifacts").fetchone()[0], 1)
            result = self.app.state.service.store.recover(connection)
            self.assertEqual(result, {"quarantined": 1, "unavailable": 0, "skipped": 0})
            with self.assertRaises(sqlite3.IntegrityError):
                connection.execute("DELETE FROM artifacts WHERE id = ?", (committed.identifier,))
        self.assertEqual(
            self.request("GET", f"/artifacts/{committed.identifier}/content").content,
            b"synthetic manifest",
        )
