"""Bounded synchronous worker for the authored Stage 09 capture protocol."""

import json
import re
from base64 import b64encode
from collections.abc import Callable
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

from ai import stage09_fixture as fixture
from ai.contracts.capture import CaptureDisposition
from ai.contracts.core import (
    V1,
    ArtifactRef,
    Availability,
    Evidence,
    Knowledge,
    Observation,
)
from ai.contracts.decision import DecisionInput
from ai.contracts.evidence import (
    EngineExecution,
    ExecutionTrace,
    ImageEvidence,
    ImageOutcome,
    ModelUse,
    RunLineage,
    RuntimeTrace,
)
from ai.contracts.reconstruction import (
    MetricInput,
    PreviewPhase,
    QualityInput,
    ReconstructionInput,
    ReconstructionState,
)
from ai.contracts.spatial import Frame, FrameKind, LengthUnit, SpatialInput
from ai.engine import (
    CAPTURE,
    DECISION,
    METRIC,
    QUALITY,
    RECONSTRUCTION,
    SPATIAL,
    AdapterFault,
    EngineContext,
    EngineExecutionError,
    EngineRun,
)
from ai.registry import ComputeDevice, ConfigPin, EngineId, ModelRegistry
from backend import capture_decision, repository
from backend.engine_artifacts import pinned_bytes, verify_outputs
from backend.errors import Fault
from backend.operations import CostRequest, log_event, require_local_cpu
from backend.services import Records, Service
from backend.wire import canonical, decode_packet, record_packet
from training.resources import peak_rss_bytes
from training.stage06_demo import provenance

CONTRACTS = (CAPTURE, SPATIAL, RECONSTRUCTION, METRIC, QUALITY, DECISION)
ENGINE_IDS = tuple(contract.engine for contract in CONTRACTS)
FIXTURE_PROFILES = {
    "stage09-prism": (0.4, fixture.reconstruct),
    "stage09-wide-prism": (0.5, fixture.reconstruct_wide),
}
PREPARE = "stage09.prepare.v1"
ATTEMPT = "stage09.attempt.v1"
MAX_ATTEMPTS = 3
WORK_SECONDS = 10
MAX_PEAK_RSS = 256 * 1024**2
FIXTURE_CARD = {"purpose": "authored_synthetic", "weights": [], "quality_claim": None}
FIXTURE_TERMS = {"rights": "project-authored fixture", "physical_ground_truth": False}


def upload_command(data: bytes, *, kind: str = "manifest", mime: str = "application/json") -> dict:
    return {
        "kind": kind,
        "media_type": mime,
        "sha256": sha256(data).hexdigest(),
        "content_b64": b64encode(data).decode("ascii"),
    }


def pin(row: dict) -> ArtifactRef:
    return ArtifactRef(row["id"], row["sha256"])


def implementation_document() -> dict:
    root = Path(__file__).resolve().parents[1]
    return {
        path.name: sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        for path in (
            Path(__file__),
            Path(fixture.__file__),
            Path(capture_decision.__file__),
            root / "ai/engine.py",
            root / "backend/engine_artifacts.py",
            root / "backend/artifact_formats.py",
        )
    }


def environment_document(runtime: tuple[str, str, str, str]) -> dict:
    code, training, lock, environment = runtime
    return {
        "code": code,
        "training_code": training,
        "lock": lock,
        "runtime": environment,
        "compute": "cpu",
        "worker": implementation_document(),
    }


def config_document(model_ids: dict[str, str], profile: str) -> dict:
    return {
        "schema": "menuar.synthetic-worker",
        "version": 1,
        "profile": profile,
        "models": model_ids,
        "compute": "cpu",
        "preview": "authored_fixture_two_views",
    }


def adapter_name(engine: EngineId, profile: str) -> str:
    return profile if engine is EngineId.RECONSTRUCTION else f"stage09-{engine.lower()}"


def _put(records: Records, value: dict, *, kind: str = "manifest") -> ArtifactRef:
    return pin(records.upload(upload_command(canonical(value).encode("ascii"), kind=kind)))


def _validate_scope(records: Records) -> None:
    principal = records.principal
    if (principal.audience, principal.purpose, principal.role) not in {
        ("research", "development", "operator"),
        ("control", "administration", "operator"),
    }:
        raise Fault(403, "fixture_worker_scope_forbidden")


def _job(records: Records, job_id: str, session: str) -> dict:
    records.session(session, for_write=True)
    job = records.read("jobs", job_id)
    if job["session_id"] != session or job["created_by"] != records.identity:
        raise Fault(404, "not_found")
    return job


def _pins(records: Records, job_id: str, session: str):
    _validate_scope(records)
    job = _job(records, job_id, session)
    plan = _load_plan(records, job["config_id"])
    _check_job_plan(job, plan)
    return plan


def _check_job_plan(job: dict, plan) -> None:
    if plan[3][EngineId.RECONSTRUCTION] != job["model_id"]:
        raise Fault(422, "fixture_config_mismatch")


def _load_plan(records: Records, config_id: str):
    raw = records.read("config_versions", config_id)
    config = decode_packet("config.pin", raw["record"])
    data = pinned_bytes(records, config.manifest, kind="manifest", media="application/json")
    try:
        payload = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise Fault(422, "fixture_config_mismatch") from error
    if type(payload) is not dict or type(payload.get("models")) is not dict:
        raise Fault(422, "fixture_config_mismatch")
    models, profile = payload["models"], payload.get("profile")
    if (
        type(profile) is not str
        or profile not in FIXTURE_PROFILES
        or config.profile_id != profile
        or config.revision != 1
        or models.keys() != set(ENGINE_IDS)
        or not all(isinstance(identifier, str) for identifier in models.values())
        or data != canonical(config_document(models, profile)).encode("ascii")
    ):
        raise Fault(422, "fixture_config_mismatch")
    entries = {}
    implementation_digest = sha256(canonical(implementation_document()).encode("ascii")).hexdigest()
    for engine in ENGINE_IDS:
        row = records.read("model_registrations", models[engine])
        entry = decode_packet("model.registration", row["record"])
        if (
            entry.engine is not engine
            or entry.key.identifier != adapter_name(engine, profile)
            or entry.key.revision != "fixture-v1"
            or entry.adapter_id != adapter_name(engine, profile)
            or entry.contract_version != V1
            or entry.devices != (ComputeDevice.CPU,)
            or entry.weights
            or entry.implementation.sha256 != implementation_digest
        ):
            raise Fault(422, "fixture_model_mismatch")
        if any(
            pinned_bytes(records, ref, kind="manifest", media="application/json")
            != canonical(expected).encode("ascii")
            for ref, expected in ((entry.card, FIXTURE_CARD), (entry.usage_terms, FIXTURE_TERMS))
        ):
            raise Fault(422, "fixture_model_provenance_mismatch")
        entries[engine] = entry
    repository.verify_refs(
        records.connection, records.scope, tuple(entries.values()), records.store
    )
    return raw["id"], config, entries, models


def _execution(config_id, entries, registrations, executed):
    return ExecutionTrace(
        config_id,
        tuple(
            EngineExecution(
                engine,
                registrations[engine],
                entries[engine].adapter_id,
                entries[engine].contract_version,
            )
            for engine in executed
        ),
    ), tuple(
        ModelUse(
            entries[engine].key,
            entries[engine].implementation,
            Evidence.available(entries[engine].weights),
        )
        for engine in executed
    )


def _check_execution(record: ImageEvidence, config_id, config, entries, registrations) -> None:
    lineage = record.lineage
    expected = (
        (EngineId.CAPTURE, EngineId.DECISION)
        if record.outcome is ImageOutcome.REJECTED
        else ENGINE_IDS
    )
    execution, uses = _execution(config_id, entries, registrations, expected)
    if lineage.configuration != config or lineage.execution != execution or lineage.models != uses:
        raise Fault(422, "fixture_engine_lineage_mismatch")


def verify_executions(records: Records, images: tuple[ImageEvidence, ...]) -> None:
    """Verify exact pins, sharing the registry read only within this transaction."""
    plans = {}
    for evidence in images:
        job = _job(records, evidence.lineage.job_id, evidence.assessment.event.session_id)
        config_id = job["config_id"]
        if config_id not in plans:
            plans[config_id] = _load_plan(records, config_id)
        plan = plans[config_id]
        _check_job_plan(job, plan)
        _check_execution(evidence, *plan)
    repository.verify_refs(records.connection, records.scope, images, records.store)


def _capture(records: Records, command: dict):
    session, identifier = command["session"], command["image"]
    records.session(session, for_write=True, capture_open=True)
    image = records.read_image(session, identifier)
    if image["status"] != "pending":
        raise Fault(409, "capture_assessment_conflict")
    event = decode_packet("e01.input", image["event"])
    content, media = records.download(event.original.identifier)
    if (
        event.grid != fixture.GRID
        or event.sequence > fixture.FIXTURE_VIEWS
        or media != "image/png"
        or content != fixture.fixture_png(event.sequence)
    ):
        raise Fault(422, "unsupported_fixture_input")
    rows = records.connection.execute(
        """SELECT revision FROM revisions WHERE scope_id = ? AND session_id = ?
           ORDER BY revision DESC LIMIT 1""",
        (records.scope, session),
    ).fetchone()
    number = rows[0] if rows else 0
    if number != command["revision"]:
        raise Fault(409, "revision_conflict")
    history = tuple(records.read_revision(session, index) for index in range(1, number + 1))
    if any(row["spatial"] is None for row in history):
        raise Fault(409, "spatial_evidence_not_committed")
    prior = tuple(decode_packet("e02.output", row["spatial"]) for row in history)
    state = (
        decode_packet("reconstruction.state", history[-1]["state"])
        if history
        else ReconstructionState(
            session,
            0,
            (),
            Frame(session, FrameKind.SESSION, LengthUnit.SCENE),
            PreviewPhase.COLLECTING,
            fixture.UNKNOWN,
        )
    )
    repository.verify_refs(records.connection, records.scope, (event, state, prior), records.store)
    return event, state, prior


def _checks_document(event):
    return {
        "schema": "menuar.synthetic-capture-checks.v1",
        "input": event.original.sha256,
        "grid": [fixture.GRID.width_px, fixture.GRID.height_px],
        "authored_admission": event.sequence != fixture.FIXTURE_VIEWS,
    }


def _checkpoint_document(event, state):
    return {
        "schema": "menuar.synthetic-revision.v1",
        "session": event.session_id,
        "revision": state.revision + 1,
        "parent": state.checkpoint.identifier if state.checkpoint else None,
        "image": event.original.sha256,
    }


def _geometry_document(event, state, profile):
    return {
        "schema": "menuar.synthetic-geometry.v1",
        "unit": "authored_unit",
        "primitive": "prism",
        "edge": FIXTURE_PROFILES[profile][0],
        "views": [*state.accepted_image_ids, event.image_id],
    }


def _prepared(records: Records, command: dict, config: ConfigPin) -> dict:
    event, state, _ = _capture(records, command)
    refs = {"checks": _put(records, _checks_document(event), kind="evidence")}
    if event.sequence != fixture.FIXTURE_VIEWS:
        refs["mask"] = pin(
            records.upload(
                upload_command(
                    fixture.fixture_png(event.sequence, mask=True), mime="image/png", kind="image"
                )
            )
        )
        refs["checkpoint"] = _put(records, _checkpoint_document(event, state))
        if state.revision >= 1:
            refs["geometry"] = _put(
                records, _geometry_document(event, state, config.profile_id), kind="reconstruction"
            )
    return {role: {"id": ref.identifier, "sha256": ref.sha256} for role, ref in refs.items()}


def _match_fixture(records, ref, kind, expected, media="application/json"):
    try:
        data = pinned_bytes(records, ref, kind=kind, media=media)
    except Fault as error:
        if error.status not in {403, 404, 409, 422}:
            raise
        raise AdapterFault("engine_artifact_unverified") from error
    if data != expected:
        raise AdapterFault("fixture_artifact_content_mismatch")


def _engine_receipt(run, registrations, *, skipped, failed):
    steps = []
    for engine in EngineId:
        if engine in run.steps:
            step = run.steps[engine]
            entry = step.entry
            assert entry is not None
            detail = {
                "engine": engine.value,
                "status": "failed" if step.error_code else "succeeded",
                "registration_id": registrations[engine],
                "adapter_id": entry.adapter_id,
                "contract_version": asdict(entry.contract_version),
                "model": asdict(entry.key),
                "implementation": asdict(entry.implementation),
                "card": asdict(entry.card),
                "usage_terms": asdict(entry.usage_terms),
                "weights": [asdict(ref) for ref in entry.weights],
            }
            if step.error_code:
                detail["reason"] = (
                    step.error_code
                    if re.fullmatch("[a-z][a-z0-9_]{0,63}", step.error_code)
                    else "adapter_error"
                )
                detail["retryable"] = step.retryable
        else:
            detail = {
                "engine": engine.value,
                "status": "not_run",
                "reason": (
                    "fixture_provider_unavailable"
                    if engine not in ENGINE_IDS
                    else "upstream_failure"
                    if failed
                    else skipped
                ),
            }
        steps.append(detail)
    return steps


def read_attempt(records: Records, job: str, attempt: int) -> dict:
    row = dict(repository.attempt(records.connection, records.scope, job, attempt))
    if row["created_by"] != records.identity:
        return row
    stored = records.connection.execute(
        """SELECT response_json FROM idempotency
           WHERE scope_id = ? AND identity_id = ? AND operation = ? AND key = ?""",
        (records.scope, records.identity, ATTEMPT, f"{job}.{attempt}"),
    ).fetchone()
    if stored is not None:
        receipt = json.loads(stored[0])
        if "engine_steps" in receipt:
            row["execution_receipt"] = receipt
    return row


def _refs(records: Records, prepared: dict) -> dict[str, ArtifactRef]:
    refs = {role: ArtifactRef(row["id"], row["sha256"]) for role, row in prepared.items()}
    repository.verify_refs(records.connection, records.scope, tuple(refs.values()), records.store)
    return refs


def _budget(started: float) -> None:
    if monotonic() - started >= WORK_SECONDS:
        raise Fault(408, "fixture_worker_timeout")
    peak = _peak()
    if peak is not None and peak > MAX_PEAK_RSS:
        raise Fault(507, "fixture_worker_memory_budget")


def _peak() -> int | None:
    try:
        return peak_rss_bytes()
    except (ImportError, OSError):
        return None


class LocalWorker:
    def __init__(
        self,
        service: Service,
        *,
        reconstruct: Callable | None = None,
    ):
        self.service = service
        self.reconstruct = reconstruct
        self.runtime = provenance()

    def run(
        self,
        token: str,
        scope: str,
        *,
        session: str,
        image: str,
        job: str,
        revision: int,
        attempt: int,
        environment: ArtifactRef,
        code_revision: str,
    ) -> dict:
        require_local_cpu(CostRequest(compute="local_cpu"))
        if code_revision != self.runtime[0]:
            raise Fault(422, "fixture_code_revision_mismatch")
        if type(attempt) is not int or not 1 <= attempt <= MAX_ATTEMPTS:
            raise Fault(422, "fixture_attempt_limit")
        if type(revision) is not int or not 0 <= revision < fixture.FIXTURE_VIEWS:
            raise Fault(422, "fixture_revision_limit")
        command = {
            "session": session,
            "image": image,
            "job": job,
            "revision": revision,
            "environment": {"id": environment.identifier, "sha256": environment.sha256},
            "code_revision": code_revision,
        }
        started = monotonic()

        def check_environment(records: Records) -> None:
            repository.verify_refs(records.connection, records.scope, environment, records.store)
            data, _ = records.download(environment.identifier)
            if data != canonical(environment_document(self.runtime)).encode("ascii"):
                raise Fault(422, "fixture_environment_mismatch")

        def prepare(records):
            _, config, _, _ = _pins(records, job, session)
            check_environment(records)
            _budget(started)
            result = _prepared(records, command, config)
            _budget(started)
            return result

        def replay_prepare(records, saved):
            _pins(records, job, session)
            check_environment(records)
            _refs(records, saved)
            return saved

        prepared = self.service.write(
            token,
            scope,
            PREPARE,
            job,
            command,
            prepare,
            private=True,
            replay=replay_prepare,
        )

        def process(records):
            config_id, config, entries, registrations = _pins(records, job, session)
            check_environment(records)
            event, before, prior = _capture(records, command)
            pins = _refs(records, prepared)
            run = EngineRun(ModelRegistry(tuple(entries.values())))

            def verify(output):
                verify_outputs(records, output)

            def verify_capture(output):
                verify(output)
                masks = tuple(mask.raster for mask in output.masks.value or ())
                expected_masks = (pins["mask"],) if "mask" in pins else ()
                if (
                    output.admission_checks.value != pins["checks"]
                    or masks != expected_masks
                    or output.preprocessed.value is not None
                    or (output.assessment.disposition is CaptureDisposition.ACCEPTED)
                    != bool(expected_masks)
                ):
                    raise AdapterFault("fixture_capture_artifact_mismatch")
                _match_fixture(
                    records,
                    pins["checks"],
                    "evidence",
                    canonical(_checks_document(event)).encode("ascii"),
                )
                if "mask" in pins:
                    _match_fixture(
                        records,
                        pins["mask"],
                        "image",
                        fixture.fixture_png(event.sequence, mask=True),
                        media="image/png",
                    )

            def verify_reconstruction(output):
                verify(output)
                if self.reconstruct is not None:
                    raise AdapterFault("fixture_fault_hook_returned")
                if (
                    output.after.checkpoint != pins["checkpoint"]
                    or output.after.geometry.value != pins.get("geometry")
                    or output.after.preview_criteria_evidence
                    != (pins["checks"] if "geometry" in pins else None)
                ):
                    raise AdapterFault("fixture_revision_artifact_mismatch")
                _match_fixture(
                    records,
                    pins["checkpoint"],
                    "manifest",
                    canonical(_checkpoint_document(event, before)).encode("ascii"),
                )
                if "geometry" in pins:
                    _match_fixture(
                        records,
                        pins["geometry"],
                        "reconstruction",
                        canonical(_geometry_document(event, before, config.profile_id)).encode(
                            "ascii"
                        ),
                    )

            def invoke[I, O](contract, payload: I, apply: Callable[[I], O], validate=verify) -> O:
                _budget(started)
                entry = entries[contract.engine]
                adapter = fixture.FixtureAdapter(
                    contract.engine, entry.adapter_id, entry.implementation, apply
                )
                context = EngineContext(job, entry.key, config, ComputeDevice.CPU)
                result = run.invoke(contract, payload, adapter, context, verify_output=validate)
                _budget(started)
                return result

            def receipt(status: str, number: int, *, failed=False, skipped=None) -> dict:
                return {
                    "job_id": job,
                    "attempt": attempt,
                    "image_id": image,
                    "status": status,
                    "revision": number,
                    "evidence_class": "authored_synthetic",
                    "code_revision": code_revision,
                    "environment": asdict(environment),
                    "configuration_id": config_id,
                    "configuration": asdict(config),
                    "device": ComputeDevice.CPU.value,
                    "engine_steps": _engine_receipt(
                        run, registrations, skipped=skipped, failed=failed
                    ),
                }

            try:
                screen = invoke(
                    CAPTURE,
                    event,
                    lambda item: fixture.screen(item, pins["checks"], pins.get("mask")),
                    verify_capture,
                )
                rejected = screen.assessment.disposition is CaptureDisposition.REJECTED
                spatial = update = metric = quality = None
                assessment = screen.assessment
                if not rejected:
                    spatial = invoke(
                        SPATIAL,
                        SpatialInput(screen, before.frame, prior),
                        lambda item: fixture.spatial(item, config.manifest),
                    )
                    assessment = spatial.assessment
                    selected = self.reconstruct or FIXTURE_PROFILES[config.profile_id][1]
                    update = invoke(
                        RECONSTRUCTION,
                        ReconstructionInput(spatial, before),
                        lambda item: selected(
                            item, pins["checkpoint"], pins.get("geometry"), pins["checks"]
                        ),
                        verify_reconstruction,
                    )
                    metric = invoke(METRIC, MetricInput(update, ()), fixture.metric)
                    quality = invoke(
                        QUALITY,
                        QualityInput(update, metric),
                        lambda item: fixture.quality(item, pins["checks"]),
                    )
                decision = invoke(
                    DECISION,
                    DecisionInput(assessment, metric, quality, ()),
                    lambda item: capture_decision.decide(
                        item, capture_decision.MockDecision(pins["checks"], config.manifest)
                    ),
                )
            except EngineExecutionError as error:
                records.add_attempt(job, {"attempt": attempt, "status": "failed"})
                reason = "interrupted" if error.retryable else "adapter_failure"
                return receipt(reason, revision, failed=True) | {
                    "fault_injected": self.reconstruct is not None,
                }

            check_environment(records)
            records.assess_image(session, image, record_packet("capture.assessment", assessment))
            if update is not None:
                records.add_revision(
                    session,
                    {
                        "update": record_packet("e03.output", update),
                        "spatial": record_packet("e02.output", spatial),
                    },
                )
            records.add_attempt(job, {"attempt": attempt, "status": "succeeded"})
            elapsed, rss = monotonic() - started, _peak()
            runtime = _put(
                records, {"elapsed_s": elapsed, "process_peak_rss_bytes": rss}, kind="evidence"
            )
            trace = RuntimeTrace(
                Observation(Knowledge.MEASURED, elapsed, "Monotonic worker wall time", (runtime,)),
                Observation(Knowledge.MEASURED, rss, "Native process peak RSS", (runtime,))
                if rss is not None
                else fixture.UNKNOWN,
                fixture.UNKNOWN,
            )
            execution, models = _execution(config_id, entries, registrations, tuple(run.steps))
            lineage = RunLineage(
                job,
                attempt,
                code_revision,
                environment,
                config,
                models,
                Evidence.unavailable("Capture precedes governed dataset registration"),
                Evidence.unavailable("Capture precedes governed experiment registration"),
                execution,
            )
            unavailable = Evidence.unavailable("Capability unavailable in the synthetic workflow")
            evidence = ImageEvidence(
                assessment,
                lineage,
                ImageOutcome.REJECTED
                if rejected
                else ImageOutcome.COLLECTED
                if update.after.phase is PreviewPhase.COLLECTING
                else ImageOutcome.UNCHANGED,
                "Authored rejection"
                if rejected
                else "Synthetic structural evidence with no performance inference",
                Evidence.available(pins["checks"]),
                Evidence(Availability.NOT_APPLICABLE, None, "Original fixture grid retained"),
                Evidence.available(screen.masks.value) if screen.masks.value else unavailable,
                Evidence.available(spatial.observation.value) if spatial else unavailable,
                fixture.UNKNOWN,
                Evidence.available(before) if update else unavailable,
                Evidence.available(update.after) if update else unavailable,
                Evidence.available(metric) if metric else unavailable,
                Evidence.available(quality) if quality else unavailable,
                unavailable,
                Evidence.available(decision),
                Evidence.available(trace),
            )
            _check_execution(evidence, config_id, config, entries, registrations)
            row = records.add_evidence(
                session, record_packet("capture.image_evidence", evidence), trusted_execution=True
            )
            _budget(started)
            return receipt(
                "rejected" if rejected else "applied",
                update.after.revision if update else revision,
                skipped="capture_rejected" if rejected else None,
            ) | {"evidence_id": row["id"]}

        def replay(records, saved):
            current = _pins(records, job, session)
            check_environment(records)
            persisted = repository.attempt(records.connection, records.scope, job, attempt)
            if (persisted["status"] == "succeeded") != ("evidence_id" in saved):
                raise Fault(409, "engine_receipt_status_mismatch")
            if "evidence_id" in saved:
                row = records.read("evidence", saved["evidence_id"])
                record = decode_packet("capture.image_evidence", row["record"])
                _check_execution(record, *current)
                repository.verify_refs(records.connection, records.scope, record, records.store)
            return saved

        result = self.service.write(
            token,
            scope,
            ATTEMPT,
            f"{job}.{attempt}",
            {**command, "attempt": attempt},
            process,
            private=True,
            replay=replay,
        )
        log_event("stage09_worker_receipt", job_id=job, attempt=attempt, status=result["status"])
        return result
