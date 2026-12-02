"""Join a canonical development result to governed Stage 06 synthetic training."""

import json
from dataclasses import asdict, dataclass
from hashlib import sha256

from ai.contracts.core import ArtifactRef
from backend import repository
from backend.services import Records, Service
from backend.stage06_archive import ScopedArchive
from backend.stage09_worker import pin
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
from training.runner import Experiment, Runner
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
    evidence = []
    rows = records.connection.execute(
        """SELECT id FROM evidence WHERE scope_id=? AND session_id=?
           ORDER BY coalesce(after_revision, 999), id LIMIT 4""",
        (records.scope, session),
    ).fetchall()
    require(len(rows) == 3, "integration_image_evidence_mismatch")
    for row in rows:
        item = records.read("evidence", row[0])
        record = decode_packet("capture.image_evidence", item["record"])
        repository.verify_refs(records.connection, records.scope, record, records.store)
        evidence.append((item["id"], sha256(canonical(item["record"]).encode("ascii")).hexdigest()))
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
        binding=f"stage09-origin-{bundle.result_source.identifier}",
    )
    authored = tuple(
        fixture_entry(archive, i, Partition.TRAIN if i <= 7 else Partition.VALIDATION)
        for i in range(1, 12)
    )
    parent = registry.register(Manifest(scope, "stage09-integration", 1, authored))
    entries = (*authored, Entry(SAMPLE, SAMPLE, Partition.TRAIN, bundle_ref))
    data = registry.register(Manifest(scope, "stage09-integration", 2, entries, parent))
    targets = registry.targets(data)
    analysis = save(archive, "analysis", Analysis(data, targets))
    trained = run_fixture_experiment(archive, data, analysis, provenance(), "stage09-integration")
    candidate = ArtifactRef(**trained["candidate_reference"])
    link = save(archive, "stage09_training", TrainingLink(origin, data, bundle_ref, candidate))
    return {"link": asdict(link), "dataset": asdict(data), "analysis": asdict(analysis), **trained}


def verify(service: Service, token: str, scope: str, link: ArtifactRef) -> dict:
    archive = ScopedArchive(service, token, scope)
    record = load(archive, link, "stage09_training", TrainingLink)
    origin, edge = _lookup(service, token, scope, record.origin.result_id)
    require(origin == record.origin, "integration_result_lineage_mismatch")
    bundle = load(archive, record.bundle, "bundle", Bundle)
    origin_ref = archive.resolve(f"stage09-origin-{bundle.result_source.identifier}")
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
    require(experiment.dataset == record.dataset, "integration_experiment_dataset_mismatch")
    return {
        "result_id": origin.result_id,
        "training_targets": sum(target.partition is Partition.TRAIN for target in targets),
        "validation_targets": sum(target.partition is Partition.VALIDATION for target in targets),
        "checkpoint_replayed": True,
        "candidate": asdict(candidate),
    }
