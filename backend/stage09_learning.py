"""Join a canonical development result to governed Stage 06 synthetic training."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend.errors import Fault
from backend.services import Records, Service
from backend.stage06_archive import ResearchReader, ScopedArchive
from backend.stage09_worker import pin, verify_executions
from backend.wire import canonical, decode_packet
from training.metrics import IdentityBaseline
from training.rdls import (
    Analysis,
    Bundle,
    DatasetRegistry,
    Entry,
    Length,
    Manifest,
    Origin,
    Partition,
    Reference,
    ReferenceKind,
    Rights,
    Source,
    Support,
    Unit,
)
from training.records import ResearchError, load, require, save
from training.runner import (
    CHECKPOINT_VERSION,
    Attempt,
    AttemptStart,
    Candidate,
    Checkpoint,
    Experiment,
    Runner,
)
from training.stage06_demo import fixture_entry, provenance, run_fixture_experiment

SAMPLE = "capture-prism"
FRAME = "fixture-axis"
REFERENCE_EDGE_METRES = 0.8


@dataclass(frozen=True, slots=True)
class TrainingOrigin:
    scope: str
    session_id: str
    result_id: str
    revision: int
    geometry: ArtifactRef
    evidence: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class TrainingLink:
    origin: TrainingOrigin
    dataset: ArtifactRef
    bundle: ArtifactRef
    candidate: ArtifactRef


@dataclass(frozen=True, slots=True)
class VerifiedEvaluation:
    link: TrainingLink
    candidate: Candidate
    interrupted: Attempt
    completed: Attempt
    dataset_revision: int
    training_targets: int
    validation_targets: int


def _binding(result_id: str) -> str:
    return f"stage09-training-{result_id}"


def _current(records: Records, result_id: str) -> tuple[TrainingOrigin, float]:
    principal = records.principal
    require(
        (principal.audience, principal.purpose) == ("research", "development"),
        "integration_research_purpose_required",
    )
    result = records.result(result_id)
    session, revision = result["session_id"], result["revision"]
    records.session(session, for_write=True)
    require(result["evidence_status"] == "evidence_complete", "integration_evidence_unavailable")
    ref = pin(records.read("artifacts", result["artifact_id"]))
    data, _ = records.download(ref.identifier)
    try:
        shape = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ResearchError("not_authored_geometry") from error
    require(
        type(shape) is dict
        and type(shape.get("views")) is list
        and shape.get("schema") == "menuar.synthetic-geometry.v1"
        and shape.get("unit") == "authored_unit"
        and shape.get("primitive") == "prism"
        and type(shape.get("edge")) is float
        and shape["edge"] in (0.4, 0.5),
        "not_authored_geometry",
    )
    state = decode_packet("reconstruction.state", records.read_revision(session, revision)["state"])
    require(tuple(shape["views"]) == state.accepted_image_ids, "geometry_capture_lineage_mismatch")
    evidence, images = [], []
    rows = records.connection.execute(
        """SELECT id FROM evidence WHERE scope_id=? AND session_id=?
           ORDER BY coalesce(after_revision, 999), id LIMIT 4""",
        (records.scope, session),
    ).fetchall()
    require(len(rows) == 3, "integration_image_evidence_mismatch")
    for row in rows:
        item = records.read("evidence", row[0])
        record = decode_packet("capture.image_evidence", item["record"])
        images.append(record)
        evidence.append((item["id"], sha256(canonical(item["record"]).encode("ascii")).hexdigest()))
    verify_executions(records, tuple(images))
    return TrainingOrigin(records.scope, session, result_id, revision, ref, tuple(evidence)), shape[
        "edge"
    ]


def _lookup(service: Service, token: str, scope: str, result: str):
    return service.read(token, scope, lambda records: _current(records, result), private=True)


def _linked_bundle(archive: ScopedArchive, origin: TrainingOrigin, edge: float) -> Bundle:
    source = Source(
        archive.scope,
        SAMPLE,
        SAMPLE,
        Origin.SYNTHETIC,
        Rights.APPROVED,
        "Project-authored Stage 09 fixture geometry. Synthetic metre mapping is fixture-only.",
        f"stage09-v1-{origin.geometry.sha256}",
    )
    reference = Source(
        archive.scope,
        SAMPLE,
        SAMPLE,
        Origin.SYNTHETIC,
        Rights.APPROVED,
        "Separate project-authored target with no physical measurement",
        "stage09-authored-reference-v1",
    )
    pair = "paired-prism"
    return Bundle(
        SAMPLE,
        save(archive, "fixture_source", source),
        pair,
        Length(edge, Unit.M, FRAME, Support.INFERRED),
        Reference(
            save(archive, "fixture_source", reference),
            pair,
            ReferenceKind.SYNTHETIC,
            Length(REFERENCE_EDGE_METRES, Unit.M, FRAME, Support.OBSERVED),
        ),
        "identity",
    )


def train(service: Service, token: str, scope: str, result_id: str) -> dict:
    origin, edge = _lookup(service, token, scope, result_id)
    archive = ScopedArchive(service, token, scope)
    registry = DatasetRegistry(archive)
    bundle = _linked_bundle(archive, origin, edge)
    bundle_ref = save(archive, "bundle", bundle)
    save(
        archive,
        "stage09_origin",
        origin,
        binding=f"stage09-origin-{origin.result_id}-{bundle.result_source.identifier}",
    )
    authored = tuple(
        fixture_entry(archive, i, Partition.TRAIN if i <= 7 else Partition.VALIDATION)
        for i in range(1, 12)
    )
    dataset_id = f"stage09-{result_id}"
    parent = registry.register(Manifest(scope, dataset_id, 1, authored))
    entries = (*authored, Entry(SAMPLE, SAMPLE, Partition.TRAIN, bundle_ref))
    data = registry.register(Manifest(scope, dataset_id, 2, entries, parent))
    targets = registry.targets(data)
    analysis = save(archive, "analysis", Analysis(data, targets))
    trained = run_fixture_experiment(archive, data, analysis, provenance(), dataset_id)
    candidate = ArtifactRef(**trained["candidate_reference"])
    link = save(
        archive,
        "stage09_training",
        TrainingLink(origin, data, bundle_ref, candidate),
        binding=_binding(result_id),
    )
    return {"link": asdict(link), "dataset": asdict(data), "analysis": asdict(analysis), **trained}


def verify_evaluation(records: Records, link: ArtifactRef) -> VerifiedEvaluation:
    archive = ResearchReader(records)
    record = load(archive, link, "stage09_training", TrainingLink)
    origin, edge = _current(records, record.origin.result_id)
    require(origin == record.origin, "integration_result_lineage_mismatch")
    require(archive.resolve(_binding(origin.result_id)) == link, "unregistered_training_link")
    bundle = load(archive, record.bundle, "bundle", Bundle)
    origin_ref = archive.resolve(
        f"stage09-origin-{origin.result_id}-{bundle.result_source.identifier}"
    )
    require(
        origin_ref is not None
        and load(archive, origin_ref, "stage09_origin", TrainingOrigin) == origin,
        "integration_origin_not_registered",
    )
    source = load(archive, bundle.result_source, "fixture_source", Source)
    require(
        source.source_version == f"stage09-v1-{origin.geometry.sha256}"
        and bundle.result_length.metres() == edge,
        "integration_geometry_source_mismatch",
    )
    targets = DatasetRegistry(archive).targets(record.dataset)
    related = [target for target in targets if target.bundle == record.bundle]
    require(
        len(related) == 1
        and related[0].partition is Partition.TRAIN
        and related[0].reason is None
        and related[0].reference_m == REFERENCE_EDGE_METRES,
        "integration_target_not_eligible",
    )
    candidate = Runner(archive, IdentityBaseline(), provenance()).verify_candidate(record.candidate)
    require(candidate.evidence_status == "ready_for_review", "integration_candidate_incomplete")
    experiment = load(archive, candidate.experiment, "experiment", Experiment)
    dataset = load(archive, record.dataset, "dataset", Manifest)
    require(
        experiment.dataset == record.dataset
        and experiment.run_id == dataset.dataset_id == f"stage09-{origin.result_id}",
        "integration_experiment_dataset_mismatch",
    )
    completed = load(archive, candidate.attempt, "attempt", Attempt)
    interruption = completed.resumed_from
    require(interruption is not None, "stage09_interruption_required")
    checkpoint = load(archive, interruption, "checkpoint", Checkpoint, version=CHECKPOINT_VERSION)
    previous = archive.resolve(f"attempt-{checkpoint.attempt_id}")
    start = archive.resolve(f"attempt-start-{checkpoint.attempt_id}")
    require(previous is not None and start is not None, "stage09_interruption_unregistered")
    interrupted = load(archive, previous, "attempt", Attempt)
    started = load(archive, start, "attempt_start", AttemptStart)
    # The candidate verifier already replayed this exact resume checkpoint.
    require(
        interrupted.attempt_id == checkpoint.attempt_id == started.attempt_id
        and interrupted.attempt_id != completed.attempt_id
        and interrupted.experiment == started.experiment == candidate.experiment
        and interrupted.status == "interrupted"
        and interrupted.reason == "fixture_interruption"
        and interrupted.resumed_from is None
        and started.resumed_from is None
        and interrupted.checkpoint == interruption
        and interrupted.epochs_completed == checkpoint.epoch == started.interrupt_after
        and 0 < checkpoint.epoch < completed.epochs_completed,
        "stage09_interruption_lineage_mismatch",
    )
    return VerifiedEvaluation(
        record,
        candidate,
        interrupted,
        completed,
        dataset.revision,
        sum(target.partition is Partition.TRAIN for target in targets),
        sum(target.partition is Partition.VALIDATION for target in targets),
    )


def verify(service: Service, token: str, scope: str, link: ArtifactRef) -> dict:
    try:
        verified = service.read(
            token, scope, lambda records: verify_evaluation(records, link), private=True
        )
    except Fault as error:
        raise ResearchError(error.code) from error
    return {
        "result_id": verified.link.origin.result_id,
        "training_targets": verified.training_targets,
        "validation_targets": verified.validation_targets,
        "checkpoint_replayed": True,
        "candidate": asdict(verified.candidate),
    }
