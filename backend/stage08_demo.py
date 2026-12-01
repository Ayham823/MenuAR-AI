"""Run the Stage 08 synthetic backup and restore drill in a new scratch directory."""

import argparse
import json
import logging
import secrets
import sqlite3
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic
from uuid import uuid4

from ai.contracts.core import ArtifactRef
from backend.access import Principal, provision
from backend.backup import BackupError, create_backup, restore_backup
from backend.database import transaction
from backend.errors import Fault
from backend.operations import (
    CostRequest,
    estimate_cost,
    log_event,
    require_local_cpu,
    resource_snapshot,
)
from backend.services import Service
from backend.settings import Settings
from backend.stage06_archive import ScopedArchive
from backend.storage import ArtifactStore
from training.metrics import IdentityBaseline
from training.rdls import DatasetRegistry
from training.runner import Runner
from training.stage06_demo import demo as training_fixture
from training.stage06_demo import provenance


def drill(root: Path) -> dict:
    started = monotonic()
    run_id = uuid4().hex
    root.mkdir()
    require_local_cpu(CostRequest(compute="local_cpu"))
    settings = Settings(root / "source")
    research = Principal(uuid4().hex, uuid4().hex, "research", "development", "operator")
    research_token = secrets.token_urlsafe(32)
    training = training_fixture(settings.root, research_grant=(research, research_token))
    token, scope = secrets.token_urlsafe(32), uuid4().hex
    with transaction(settings.database, write=True) as connection:
        provision(
            connection,
            Principal(uuid4().hex, scope, "control", "administration", "operator"),
            token,
        )
    service = Service(settings, ArtifactStore(settings.root, settings.max_artifact_bytes))
    command = {"label": "Synthetic restore session"}
    session = service.write(
        token,
        scope,
        "stage08-fixture-session",
        uuid4().hex,
        command,
        lambda records: records.create_session(command),
    )
    archived = root / "backup"
    restored = root / "restored"
    manifest, digest = create_backup(settings, archived)
    verified = restore_backup(archived, restored, digest)
    target_settings = Settings(restored)
    target = Service(target_settings, ArtifactStore(restored, target_settings.max_artifact_bytes))
    target.require_ready()
    recovered = target.read(
        token, scope, lambda records: records.read_session(session["id"]), private=True
    )
    if recovered != session or verified != manifest:
        raise BackupError("restore_round_trip_failed")

    # Check exact pins before reopening the restored canonical registry.
    training_pins = [
        training["dataset"],
        training["analysis"],
        training["experiment"],
        training["interrupted_attempt"],
        training["attempt_reference"],
        training["attempt"]["checkpoint"],
        training["candidate_reference"],
    ]
    inventory = {pin.id: pin for pin in verified.blobs}
    for record in training_pins:
        pin = inventory.get(record["identifier"])
        if pin is None or pin.sha256 != record["sha256"]:
            raise BackupError("training_lineage_missing")
        target.store.read(pin.id, pin.sha256, pin.size_bytes)

    runtime = provenance()
    research_archive = ScopedArchive(target, research_token, research.scope)
    targets = DatasetRegistry(research_archive).targets(ArtifactRef(**training["dataset"]))
    candidate = Runner(research_archive, IdentityBaseline(), runtime).verify_candidate(
        ArtifactRef(**training["candidate_reference"])
    )
    if (
        asdict(candidate) != training["candidate"]
        or candidate.evidence_status != "ready_for_review"
    ):
        raise BackupError("restored_training_replay_failed")
    if sha256(target_settings.database.read_bytes()).hexdigest() != verified.database.sha256:
        raise BackupError("restore_verification_changed_database")

    log_event(
        "synthetic_restore_verified",
        run_id=run_id,
        code_revision=runtime[0],
        manifest_sha256=digest,
        artifacts=len(verified.blobs),
    )
    return {
        "run_id": run_id,
        "code_revision": runtime[0],
        "purpose": verified.purpose,
        "status": "verified",
        "manifest_sha256": digest,
        "database_sha256": verified.database.sha256,
        "database_bytes": verified.database.size_bytes,
        "artifacts_verified": len(verified.blobs),
        "artifact_bytes": verified.bytes - verified.database.size_bytes,
        "training_pins_verified": len(training_pins),
        "restored_dataset_targets": len(targets),
        "restored_checkpoint_replayed": True,
        "restored_candidate_status": candidate.evidence_status,
        "candidate_promotion": candidate.promotion,
        "canonical_session_round_trip": True,
        "elapsed_seconds": round(monotonic() - started, 6),
        "resources": resource_snapshot(restored).model_dump(),
        "estimate_example": estimate_cost(
            CostRequest(
                compute="cloud",
                planned_seconds=1800,
                hourly_rate_minor=100,
                currency="USD",
            )
        ).model_dump(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "root", type=Path, help="new disposable scratch directory under an existing parent"
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        report = drill(args.root.absolute())
    except (OSError, ValueError, sqlite3.Error, Fault) as error:
        code = str(error) if isinstance(error, BackupError) else "fixture_unavailable"
        log_event("synthetic_restore_failed", category=code)
        raise SystemExit(1) from None
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
