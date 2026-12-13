"""Run one released comparator through the existing scoped job and artifact store."""

import argparse
import json
import os
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from pydantic import Field

from ai.contracts.capture import CaptureEvent
from ai.contracts.comparator import COMPARATOR, ComparatorOutput
from ai.contracts.core import V1, ArtifactRef
from ai.engine import AdapterFault, EngineContext, EngineExecutionError, EngineRun
from ai.registry import ComputeDevice, ConfigPin, EngineId, ModelKey, ModelRegistry, RegistryEntry
from backend.artifact_formats import comparator_mesh
from backend.errors import Fault
from backend.schemas import Command, Digest
from backend.services import Service
from backend.settings import Settings
from backend.stage09_worker import pin, upload_command
from backend.storage import COMPARATOR_MEDIA, ArtifactStore
from backend.triposr_runtime import (
    MAX_AXIS,
    MAX_IMAGE_BYTES,
    MAX_MESH_BYTES,
    MAX_SECONDS,
    MAX_WORKER_BYTES,
    SOURCE,
    WEIGHT_PINS,
    OfflineRuntime,
    Release,
    read_release,
    read_runtime_approval,
)
from backend.wire import canonical, decode_packet, record_packet

CLAIM = "p02.triposr.claim.v1"
ATTEMPT = "p02.triposr.attempt.v1"
MEDIA = COMPARATOR_MEDIA
ADAPTER = "triposr-comparator-v1"
RECOVERY_GRACE = timedelta(seconds=MAX_SECONDS + 120)


def _now():
    return datetime.now(UTC)


class Metrics(Command):
    input_sha256: Digest
    mesh_sha256: Digest
    vertices: int = Field(ge=3, le=100_000)
    triangles: int = Field(ge=1, le=200_000)
    elapsed_s: float = Field(gt=0, le=MAX_SECONDS)
    cpu_s: float = Field(ge=0, le=MAX_SECONDS * 4)
    peak_rss_bytes: int = Field(gt=0, le=MAX_WORKER_BYTES)


def _document(records, value):
    return pin(records.upload(upload_command(canonical(value).encode("ascii"))))


def _input(records, release: Release) -> tuple[CaptureEvent, bytes, str]:
    principal = records.principal
    if (
        (principal.audience, principal.purpose, principal.role)
        != ("research", "development", "operator")
        or records.scope != release.scope
        or records.identity != release.operator
    ):
        raise Fault(403, "comparator_scope_forbidden")
    records.session(release.session, for_write=True)
    row = records.read_image(release.session, release.image)
    event = decode_packet("e01.input", row["event"])
    if (
        row["status"] == "rejected"
        or event.session_id != release.session
        or event.image_id != release.image
        or event.original.sha256 != release.input_sha256
        or max(event.grid.width_px, event.grid.height_px) > MAX_AXIS
    ):
        raise Fault(422, "comparator_released_capture_mismatch")
    item = records.read("artifacts", event.original.identifier)
    if (
        item["kind"] != "image"
        or item["media_type"] not in {"image/png", "image/jpeg"}
        or item["sha256"] != event.original.sha256
        or not 0 < item["size_bytes"] <= MAX_IMAGE_BYTES
    ):
        raise Fault(422, "comparator_released_image_mismatch")
    contents, media = records.download(event.original.identifier)
    return event, contents, media


def _register(records, release, digest):
    event, _, input_media = _input(records, release)
    release.current()
    impl = _document(
        records,
        {
            "schema": "menuar.comparator-implementation.v1",
            "source": SOURCE,
            "runtime_sha256": release.runtime_sha256,
            "runner_sha256": release.runner_sha256,
            "external_weight_pins": WEIGHT_PINS,
        },
    )
    card = _document(
        records,
        {
            "model": "TripoSR",
            "category": "pretrained_single_view_comparator",
            "weight_custody": "sealed_optional_runtime",
            "resolution": 48,
        },
    )
    rights = _document(
        records,
        {
            "release_sha256": digest,
            "model_rights_sha256": release.model_rights_sha256,
            "source_rights_sha256": release.source_rights_sha256,
        },
    )
    entry = RegistryEntry(
        ModelKey(ADAPTER, digest),
        EngineId.RECONSTRUCTION,
        ADAPTER,
        V1,
        impl,
        card,
        rights,
        (ComputeDevice.CPU,),
    )
    model = records.register_model(record_packet("model.registration", entry))["id"]
    config = ConfigPin(
        ADAPTER + "-" + digest,
        1,
        _document(
            records,
            {
                "release_sha256": digest,
                "host_sha256": release.host_sha256,
                "session": event.session_id,
                "image": event.image_id,
                "input": asdict(event.original),
                "resource_profile": {
                    "threads": 4,
                    "worker_bytes": MAX_WORKER_BYTES,
                    "seconds": MAX_SECONDS,
                    "max_output_bytes": release.max_output_bytes,
                },
                "retained_until": release.retain_until.isoformat(),
            },
        ),
    )
    config_id = records.add_config(record_packet("config.pin", config))["id"]
    job = records.create_job(
        {"session_id": event.session_id, "model_id": model, "config_id": config_id}
    )
    claimed = _now()
    return {
        "job_id": job["id"],
        "model_id": model,
        "config_id": config_id,
        "scope": release.scope,
        "release_sha256": digest,
        "session_id": event.session_id,
        "capture_id": event.image_id,
        "input": asdict(event.original),
        "input_media": input_media,
        "provider": "TripoSR",
        "classification": "pretrained_single_view_comparator",
        "physical_scale": "unavailable",
        "multiview": "unavailable",
        "claimed_at": claimed.isoformat(),
        "recover_after": (claimed + RECOVERY_GRACE).isoformat(),
        "retained_until": release.retain_until.isoformat(),
        "max_output_bytes": release.max_output_bytes,
        "runtime_sha256": release.runtime_sha256,
        "runner_sha256": release.runner_sha256,
        "source_commit": SOURCE,
        "external_weight_pins": WEIGHT_PINS,
    }


class TripoSRAdapter:
    engine = EngineId.RECONSTRUCTION
    adapter_id = ADAPTER
    contract_version = V1

    def __init__(self, implementation, runtime, image):
        self.implementation = implementation
        self.runtime = runtime
        self.image = image
        self.metrics: Metrics | None = None

    def process(self, capture: CaptureEvent, context: EngineContext) -> ComparatorOutput:
        grid = capture.grid.width_px, capture.grid.height_px
        try:
            mesh, evidence = self.runtime.run(self.image, grid)
            metrics = Metrics.model_validate(evidence)
            if not 0 < len(mesh) <= MAX_MESH_BYTES:
                raise ValueError("mesh size")
            vertices, triangles = comparator_mesh(mesh)
        except (ValueError, OSError, TypeError, IndexError, RecursionError) as error:
            raise AdapterFault("comparator_output_invalid") from error
        if (
            metrics.mesh_sha256 != sha256(mesh).hexdigest()
            or metrics.input_sha256 != capture.original.sha256
            or (vertices, triangles) != (metrics.vertices, metrics.triangles)
        ):
            raise AdapterFault("comparator_output_provenance_mismatch")
        self.metrics = metrics
        return ComparatorOutput(capture, mesh, vertices, triangles)


def execute_release(
    service: Service, token: str, release: Release, release_sha: str, runtime_root: Path
):
    scope = release.scope
    release.current()
    if release.max_output_bytes > service.settings.comparator_limit(scope):
        raise Fault(409, "comparator_storage_profile_mismatch")
    event, contents, _ = service.read(
        token, scope, lambda records: _input(records, release), private=True
    )
    runtime = OfflineRuntime(runtime_root, release)
    runtime.verify()

    def consumed(_records, _saved):
        raise Fault(409, "comparator_release_consumed")

    claim = service.write(
        token,
        scope,
        CLAIM,
        release_sha,
        {"capture": event.image_id},
        lambda records: _register(records, release, release_sha),
        private=True,
        replay=consumed,
    )
    job = claim["job_id"]

    def read_plan(records):
        registered = records.read("model_registrations", claim["model_id"])
        configured = records.read("config_versions", claim["config_id"])
        return (
            decode_packet("model.registration", registered["record"]),
            decode_packet("config.pin", configured["record"]),
        )

    out = None
    metrics = None
    failure = "comparator_preflight_failed"
    try:
        entry, config = service.read(token, scope, read_plan, private=True)
        runner = TripoSRAdapter(entry.implementation, runtime, contents)

        def verify_output(result):
            if len(result.mesh) > release.max_output_bytes:
                raise AdapterFault("comparator_store_limit")
            try:
                runtime.verify()
            except (OSError, ValueError) as error:
                raise AdapterFault("comparator_runtime_changed") from error

        out = EngineRun(ModelRegistry((entry,))).invoke(
            COMPARATOR,
            event,
            runner,
            EngineContext(job, entry.key, config, ComputeDevice.CPU),
            verify_output=verify_output,
        )
        metrics = runner.metrics
    except EngineExecutionError as error:
        failure = (
            error.code
            if error.code.startswith("comparator_") and error.code.isidentifier()
            else "comparator_engine_failed"
        )
    except (Fault, ValueError, OSError):
        pass
    except KeyboardInterrupt:
        return _finalize(service, token, scope, claim, _interrupted(claim))

    def finish(records):
        reason = failure
        if out is not None and metrics is not None:
            try:
                current, current_bytes, _ = _input(records, release)
                release.current()
            except (Fault, ValueError):
                reason = "comparator_publication_scope_changed"
            else:
                if current != event or current_bytes != contents:
                    reason = "comparator_publication_scope_changed"
                else:
                    try:
                        mesh = pin(
                            records.publish_comparator(
                                out.mesh, metrics.mesh_sha256, release.max_output_bytes
                            )
                        )
                    except Fault as error:
                        if error.status != 507:
                            raise
                        reason = "comparator_storage_budget"
                    else:
                        records.add_attempt(job, {"attempt": 1, "status": "succeeded"})
                        return claim | {
                            "status": "succeeded",
                            "mesh": asdict(mesh),
                            "metrics": metrics.model_dump(),
                        }
        records.add_attempt(job, {"attempt": 1, "status": "failed"})
        return claim | {"status": "failed", "reason": reason}

    return _finalize(service, token, scope, claim, finish)


def _finalize(service, token, scope, claim, action):
    return service.write(
        token,
        scope,
        ATTEMPT,
        claim["job_id"],
        {"release_sha256": claim["release_sha256"]},
        action,
        private=True,
    )


def _interrupted(claim):
    def finish(records):
        records.add_attempt(claim["job_id"], {"attempt": 1, "status": "failed"})
        return claim | {"status": "failed", "reason": "comparator_interrupted"}

    return finish


def _owned_job(records, job):
    row = records.read("jobs", job)
    records.principal.own(row["created_by"])
    records.session(row["session_id"], for_write=True)
    if (records.principal.audience, records.principal.purpose) != ("research", "development"):
        raise Fault(403, "comparator_scope_forbidden")


def _owned_claim(records, job):
    _owned_job(records, job)
    stored = records.connection.execute(
        """SELECT response_json FROM idempotency
           WHERE scope_id = ? AND identity_id = ? AND operation = ?
             AND json_extract(response_json, '$.job_id') = ?""",
        (records.scope, records.identity, CLAIM, job),
    ).fetchone()
    if stored is None:
        raise Fault(404, "comparator_receipt_unavailable")
    claim = json.loads(stored[0])
    if "recover_after" not in claim:
        raise Fault(409, "comparator_legacy_claim_requires_review")
    return claim


def recover_attempt(service, token, scope, job):
    """Make an abandoned one-time claim terminal without running a worker."""
    claim = service.read(token, scope, lambda records: _owned_claim(records, job), private=True)

    def finish(records):
        if records.principal.role != "operator":
            raise Fault(403, "comparator_scope_forbidden")
        if _now() < datetime.fromisoformat(claim["recover_after"]):
            raise Fault(409, "comparator_claim_active")
        return _interrupted(claim)(records)

    return _finalize(service, token, scope, claim, finish)


def owned_receipt(records, job: str) -> dict:
    _owned_job(records, job)
    stored = records.connection.execute(
        """SELECT response_json FROM idempotency
           WHERE scope_id = ? AND identity_id = ? AND operation = ? AND key = ?""",
        (records.scope, records.identity, ATTEMPT, job),
    ).fetchone()
    if stored is None:
        claim = _owned_claim(records, job)
        active = _now() < datetime.fromisoformat(claim["recover_after"])
        receipt = claim | {"status": "running" if active else "recovery_required"}
    else:
        receipt = json.loads(stored[0])
    if _now() >= datetime.fromisoformat(receipt["retained_until"]):
        raise Fault(404, "comparator_receipt_unavailable")
    return receipt


def owned_asset(records, job: str, asset: str, *, profile_limit=None) -> tuple[bytes, str]:
    receipt = owned_receipt(records, job)
    if receipt["status"] != "succeeded":
        raise Fault(404, "comparator_asset_unavailable")
    ref = ArtifactRef(**receipt[asset])
    row = records.read("artifacts", ref.identifier)
    media = MEDIA if asset == "mesh" else receipt["input_media"]
    kind = "reconstruction" if asset == "mesh" else "image"
    if (row["sha256"], row["media_type"], row["kind"]) != (ref.sha256, media, kind):
        raise Fault(409, "comparator_artifact_changed")
    limit = None
    if asset == "mesh":
        current = records.store.limit if profile_limit is None else profile_limit
        limit = min(current, receipt.get("max_output_bytes", records.store.limit))
        if row["size_bytes"] > limit:
            raise Fault(409, "comparator_storage_profile_mismatch")
    body = records.store.read(ref.identifier, ref.sha256, row["size_bytes"], comparator_limit=limit)
    return body, "model/gltf-binary" if asset == "mesh" else media


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, nargs="?")
    parser.add_argument("runtime_root", type=Path, nargs="?")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--qualify-only", action="store_true")
    modes.add_argument("--recover-job")
    parser.add_argument("--scope")
    args = parser.parse_args()
    if args.recover_job:
        if not args.scope or args.release or args.runtime_root:
            parser.error("--recover-job requires --scope and no runtime paths")
    elif args.release is None or args.runtime_root is None or args.scope:
        parser.error("a release and runtime root are required")
    try:
        if args.qualify_only:
            qualification = read_runtime_approval(
                args.release, os.environ.get("MENUAR_TRIPOSR_RUNTIME_APPROVED_SHA256", "")
            )
            OfflineRuntime(args.runtime_root, qualification).verify()
            print(
                json.dumps(
                    {
                        "status": "runtime_readback_verified",
                        "runtime_sha256": qualification.runtime_sha256,
                        "runner_sha256": qualification.runner_sha256,
                        "source_commit": SOURCE,
                        "weight_pins": WEIGHT_PINS,
                        "inference_executed": False,
                    },
                    indent=2,
                )
            )
            return
        settings = Settings.from_environment()
        service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
        service.require_ready()
        token = os.environ.get("MENUAR_ACCESS_TOKEN", "")
        if args.recover_job:
            receipt = recover_attempt(service, token, args.scope, args.recover_job)
        else:
            digest = os.environ.get("MENUAR_TRIPOSR_APPROVED_SHA256", "")
            release, _ = read_release(args.release, digest)
            receipt = execute_release(service, token, release, digest, args.runtime_root)
    except (Fault, OSError, ValueError) as error:
        code = error.code if isinstance(error, Fault) else "comparator_preflight_blocked"
        parser.exit(2, code + "\n")
    print(json.dumps(receipt, indent=2, allow_nan=False))
    if receipt["status"] != "succeeded" and not args.recover_job:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
