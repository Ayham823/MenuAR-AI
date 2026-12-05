"""Transactional, synthetic-only Stage 14 dataset intake and reporting."""

import stat
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from hashlib import sha256
from pathlib import Path

from ai.contracts.capture import MaskKind, MaskRef
from ai.contracts.core import ArtifactRef, ContractError
from ai.contracts.evidence import DatasetPartition, DatasetPin
from ai.contracts.spatial import DepthKind, DepthRef, LengthUnit
from backend.blender_archive import publish_support, read_support
from backend.errors import Fault
from backend.stage06_archive import OPERATION, ResearchReader, ResearchWriter
from training import rdls
from training.blender_adapter import AuthoredBlender, make_batch
from training.blender_adapter import input_digest as blender_input_digest
from training.blender_geometry import mesh_for, scene_for, verify_mesh
from training.dataset_fixture import INDEX, AuthoredPlanes, batch_bytes, fixture
from training.dataset_ingest import (
    BLENDER_SOURCE,
    CAMERA_SCHEMA,
    DATASET_SCHEMA,
    INPUT_SCHEMA,
    SAMPLE_SCHEMA,
    Batch,
    Calibration,
    DatasetEntry,
    DatasetVersion,
    RuntimePins,
    Sample,
    SampleInput,
    SourceAdapter,
    SourceProfile,
    Statistics,
    source_profile,
)
from training.dataset_media import (
    MAX_BATCH_BYTES,
    RASTER_MIME,
    RGB_MIME,
    MediaReview,
)
from training.dataset_split import NEAR_PROFILE, GroupedSample, Split, assign_groups
from training.records import MAX_RECORD_BYTES, ResearchError, canonical, decode, load, require, save

MEDIA_OPERATION = "stage14-authored-media"
BATCH_OPERATION = "stage14-authored-batch"
LINEAGE_SCHEMA = "stage14.lineage"
_ADAPTERS: dict[str, SourceAdapter] = {"menuar-authored": AuthoredPlanes()}


def _operator(records) -> None:
    if (records.principal.audience, records.principal.purpose, records.principal.role) != (
        "research",
        "development",
        "operator",
    ):
        raise Fault(403, "dataset_operator_required")
    records.principal.permit(write=True, private=True)


def _read_file(path: Path, limit: int) -> bytes:
    try:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and not path.is_junction(), "fixture_input_not_regular")
        require(0 < info.st_size <= limit, "fixture_input_size")
        with path.open("rb") as handle:
            data = handle.read(limit + 1)
        require(len(data) == info.st_size, "fixture_input_changed")
        return data
    except OSError as error:
        raise ResearchError("fixture_input_unavailable") from error


def _payloads(directory: Path, batch: Batch) -> dict[str, bytes]:
    pins = {}
    for sample in batch.samples:
        for pin in sample.files():
            require(
                pins.setdefault(pin.sha256, pin.size_bytes) == pin.size_bytes,
                "fixture_size_conflict",
            )
    require(sum(pins.values()) <= MAX_BATCH_BYTES, "fixture_batch_limit")
    verified = {}
    for digest, size in sorted(pins.items()):
        data = _read_file(directory / f"{digest}.pnm", size)
        require(
            len(data) == size and sha256(data).hexdigest() == digest, "fixture_media_pin_mismatch"
        )
        verified[digest] = data
    return verified


def _key(dataset_id: str, revision: int) -> str:
    return f"stage14-{dataset_id}-{revision}"


def _lineage_key(dataset_id: str, revision: int) -> str:
    return f"stage14-lineage-{dataset_id}-{revision}"


def _registered(
    archive: ResearchReader, pin: ArtifactRef, dataset_id: str, revision: int, *, as_parent=False
) -> DatasetVersion:
    version = load(archive, pin, DATASET_SCHEMA, DatasetVersion)
    require(
        (version.scope, version.dataset_id, version.revision)
        == (archive.scope, dataset_id, revision)
        and archive.resolve(_key(dataset_id, revision)) == pin,
        "fixture_parent_mismatch" if as_parent else "unregistered_fixture_dataset",
    )
    require(
        version.source == source_profile(version.source.source_id, version.source.version)
        and version.duplicate_profile == NEAR_PROFILE,
        "unsupported_fixture_profile",
    )
    return version


def _adapter(source: SourceProfile, blender: AuthoredBlender | None = None) -> SourceAdapter:
    if source == BLENDER_SOURCE:
        require(blender is not None, "blender_verified_run_required")
        return blender
    require(blender is None, "blender_proof_wrong_source")
    adapter = _ADAPTERS.get(source.source_id)
    require(adapter is not None and adapter.profile == source, "dataset_adapter_unavailable")
    return adapter


def _normalize(
    raw: SampleInput,
    review: MediaReview,
    calibration: ArtifactRef,
    rgb: ArtifactRef,
    mask: ArtifactRef,
    depth: ArtifactRef,
    validity: ArtifactRef,
    *,
    measure_width=True,
) -> Sample:
    intrinsics = raw.calibration.intrinsics(calibration)
    observed = (
        review.foreground_width_px
        * LengthUnit.MILLIMETRE.metres(review.foreground_depth)
        / intrinsics.fx_px
        if measure_width and review.foreground_depth is not None
        else None
    )
    return Sample(
        raw.sample_id,
        raw.family,
        rgb,
        MaskRef(mask, rgb, review.grid, MaskKind.FOREGROUND),
        DepthRef(
            depth,
            rgb,
            raw.calibration.pose.camera,
            review.grid,
            DepthKind.CAMERA_Z,
            LengthUnit.MILLIMETRE,
            validity,
        ),
        intrinsics,
        raw.calibration.pose,
        review.quality,
        review.perceptual_hash,
        raw.authored_width_m,
        observed,
        review.foreground_box,
    )


MEDIA_ROLES = (("image", RGB_MIME), *(("evidence", RASTER_MIME),) * 3)


def _sample_payload(
    archive: ResearchWriter, raw, data, review: MediaReview, *, measure_width=True
) -> Sample:
    media = tuple(
        archive.publish(MEDIA_OPERATION, f"{kind}-{file.sha256}", data[file.sha256], kind, mime)
        for file, (kind, mime) in zip(raw.files(), MEDIA_ROLES, strict=True)
    )
    calibration = save(archive, CAMERA_SCHEMA, raw.calibration)
    return _normalize(raw, review, calibration, *media, measure_width=measure_width)


def _rdls_source(scope: str, sample: Sample, source: SourceProfile) -> rdls.Source:
    return rdls.Source(
        scope,
        sample.sample_id,
        sample.family,
        source.origin,
        source.rights,
        "MenuAR authored analytic plane fixture",
        source.version,
    )


def _pairing(input_digest: str, normalized: ArtifactRef) -> str:
    return sha256(
        canonical(
            {
                "profile": "stage14-exact-sample-v1",
                "input_sha256": input_digest,
                "normalized": asdict(normalized),
            }
        )
    ).hexdigest()


def _rdls_bundle(sample: Sample, source: ArtifactRef, pairing: str) -> rdls.Bundle:
    supported = sample.observable_width_m is not None
    frame = sample.pose.session.identifier
    observation = rdls.Length(
        sample.observable_width_m,
        rdls.Unit.M,
        frame,
        rdls.Support.OBSERVED if supported else rdls.Support.UNKNOWN,
    )
    reference = rdls.Reference(
        source,
        pairing,
        rdls.ReferenceKind.SYNTHETIC,
        rdls.Length(sample.authored_width_m, rdls.Unit.M, frame, rdls.Support.OBSERVED),
    )
    return rdls.Bundle(sample.sample_id, source, pairing, observation, reference, "identity")


def _rdls_entry(archive, sample: Sample, entry: DatasetEntry, source, input_digest) -> rdls.Entry:
    source_pin = save(archive, "fixture_source", _rdls_source(archive.scope, sample, source))
    bundle = save(
        archive,
        "bundle",
        _rdls_bundle(sample, source_pin, _pairing(input_digest, entry.normalized)),
    )
    return rdls.Entry(
        sample.sample_id, sample.family, rdls.Partition(entry.partition.value), bundle
    )


def _split(
    batch: Batch,
    reviews: tuple[MediaReview, ...],
    history: tuple[GroupedSample, ...],
    *,
    development=False,
) -> Split:
    current = tuple(
        GroupedSample(row.sample_id, row.family, review.image_digest, review.perceptual_hash)
        for row, review in zip(batch.samples, reviews, strict=True)
    )
    split = assign_groups(current, history, batch.seed, batch.validation_percent)
    if development:
        require(split.components == 1, "blender_single_family_required")
        return replace(split, partitions=(DatasetPartition.DEVELOPMENT,) * len(current))
    return split


def _portable_digest(batch: Batch, source: SourceProfile, split: Split) -> str:
    return sha256(
        canonical(
            {
                "source": asdict(source),
                "entries": [
                    {"sample": asdict(row), "partition": partition.value}
                    for row, partition in zip(batch.samples, split.partitions, strict=True)
                ],
                "duplicates": NEAR_PROFILE,
            }
        )
    ).hexdigest()


def _statistics(batch, data, reviews, split) -> Statistics:
    ratings = [review.quality for review in reviews]
    return Statistics(
        len(batch.samples),
        len({row.family for row in batch.samples}),
        split.components,
        split.partitions.count(DatasetPartition.TRAIN),
        split.partitions.count(DatasetPartition.VALIDATION),
        split.exact_pairs,
        split.near_pairs,
        sum(map(len, data.values())),
        sum(row.pixels for row in ratings),
        sum(row.foreground for row in ratings),
        sum(row.valid_depth for row in ratings),
        sum(row.clipped_pixels for row in ratings),
        sum(bool(row.flags) for row in ratings),
        sum("low_contrast" in row.flags for row in ratings),
        sum("clipped_luma" in row.flags for row in ratings),
        sum("empty_foreground" in row.flags for row in ratings),
    )


def _record(archive: ResearchReader, pin: ArtifactRef, schema: str, kind: type):
    require(archive.bound_artifact(OPERATION, pin.sha256) == pin, "fixture_record_binding_mismatch")
    return load(archive, pin, schema, kind)


def _read_samples(records, archive, batch: Batch, entries: tuple[DatasetEntry, ...]):
    require(len(entries) == len(batch.samples), "fixture_sample_lineage_mismatch")
    values, payloads = [], {}
    for raw, entry in zip(batch.samples, entries, strict=True):
        sample = _record(archive, entry.normalized, SAMPLE_SCHEMA, Sample)
        require(
            (entry.sample_id, entry.family, entry.rgb_sha256)
            == (raw.sample_id, raw.family, raw.rgb.sha256),
            "fixture_sample_lineage_mismatch",
        )
        calibration = _record(archive, sample.intrinsics.calibration, CAMERA_SCHEMA, Calibration)
        require(calibration == raw.calibration, "fixture_calibration_lineage_mismatch")
        media = (
            sample.rgb,
            sample.foreground.raster,
            sample.depth.raster,
            sample.depth.validity_mask,
        )
        for pin, expected, (kind, mime) in zip(media, raw.files(), MEDIA_ROLES, strict=True):
            row = records.read("artifacts", pin.identifier)
            require(
                pin.sha256 == expected.sha256
                and (row["sha256"], row["kind"], row["media_type"], row["size_bytes"])
                == (expected.sha256, kind, mime, expected.size_bytes)
                and archive.bound_artifact(MEDIA_OPERATION, f"{kind}-{expected.sha256}") == pin,
                "fixture_media_lineage_mismatch",
            )
            if pin.sha256 not in payloads:
                payloads[pin.sha256], _ = records.download(pin.identifier)
        values.append((sample, media))
    return values, payloads


def _verify_rdls(
    archive: ResearchReader,
    version: DatasetVersion,
    samples: tuple[Sample, ...],
    parent: ArtifactRef | None,
    exact: bool,
) -> tuple[rdls.Target, ...]:
    require(version.rdls_manifest is not None, "fixture_rdls_manifest_mismatch")
    manifest = load(archive, version.rdls_manifest, "dataset", rdls.Manifest)
    require(
        (manifest.scope, manifest.dataset_id, manifest.revision, manifest.parent)
        == (version.scope, f"s14-{version.dataset_id}", version.revision, parent)
        and len(manifest.entries) == len(samples),
        "fixture_rdls_manifest_mismatch",
    )
    expected_targets = []
    for entry, sample, linked in zip(version.entries, samples, manifest.entries, strict=True):
        require(
            (linked.sample_id, linked.dish_group, linked.partition.value)
            == (entry.sample_id, entry.family, entry.partition.value),
            "fixture_rdls_lineage_mismatch",
        )
        bundle = _record(archive, linked.bundle, "bundle", rdls.Bundle)
        provenance = _record(archive, bundle.result_source, "fixture_source", rdls.Source)
        require(
            provenance == _rdls_source(archive.scope, sample, version.source),
            "fixture_rdls_source_mismatch",
        )
        pairing = _pairing(version.input_sha256, entry.normalized) if exact else sample.sample_id
        require(
            bundle == _rdls_bundle(sample, bundle.result_source, pairing),
            "fixture_rdls_bundle_mismatch",
        )
        observed = sample.observable_width_m
        reference = sample.authored_width_m if observed is not None else None
        expected_targets.append(
            rdls.Target(
                linked.sample_id,
                linked.partition,
                observed,
                reference,
                observed - reference if reference is not None else None,
                "missing_observation" if observed is None else None,
                linked.bundle,
                bundle.result_source,
                None,
                bundle.result_length.support,
            )
        )
    targets = rdls.DatasetRegistry(archive).targets(version.rdls_manifest)
    require(targets == tuple(expected_targets), "fixture_rdls_target_mismatch")
    return targets


@dataclass(frozen=True, slots=True)
class _Verified:
    version: DatasetVersion
    exact: bool
    samples: tuple[Sample, ...]
    targets: tuple[rdls.Target, ...]
    groups: tuple[GroupedSample, ...]
    legacy_revisions: tuple[int, ...]
    blender_admission: ArtifactRef | None
    blender_evidence_class: str | None


def _verify_snapshot(
    records,
    archive: ResearchReader,
    pin: ArtifactRef,
    version: DatasetVersion,
    parent: _Verified | None,
) -> _Verified:
    lineage = archive.resolve(_lineage_key(version.dataset_id, version.revision))
    if lineage is not None:
        require(
            load(archive, lineage, LINEAGE_SCHEMA, ArtifactRef) == pin,
            "fixture_lineage_manifest_mismatch",
        )
    if parent is not None:
        require(
            (version.source, version.validation_percent)
            == (parent.version.source, parent.version.validation_percent),
            "fixture_parent_mismatch",
        )
    blender = None
    blender_pin = None
    if version.source == BLENDER_SOURCE:
        blender, blender_pin = read_support(records, archive, version.dataset_id, version.revision)
        batch = make_batch(
            blender.proof, version.scope, version.dataset_id, version.revision, version.parent
        )
        require(
            lineage is not None
            and version.rdls_manifest is None
            and version.seed == batch.seed
            and version.validation_percent == batch.validation_percent,
            "blender_development_lineage",
        )
        if blender.proof.execution is not None:
            require(blender.proof.execution.runtime == version.runtime, "blender_attempt_runtime")
        digest = blender_input_digest(batch, blender.proof)
    else:
        batch, _ = fixture(
            version.scope,
            version.dataset_id,
            seed=version.seed,
            validation_percent=version.validation_percent,
            revision=version.revision,
            parent=version.parent,
        )
        digest = sha256(batch_bytes(batch)).hexdigest()
    require(digest == version.input_sha256, "fixture_input_digest_mismatch")
    values, payloads = _read_samples(records, archive, batch, version.entries)
    reviews = _adapter(version.source, blender).prepare(batch, payloads)
    history = parent.groups if parent is not None else ()
    split = _split(batch, reviews, history, development=blender is not None)
    require(
        split.partitions == tuple(entry.partition for entry in version.entries),
        "fixture_split_mismatch",
    )
    groups = dict.fromkeys(history)
    samples = []
    for raw, entry, review, (sample, media) in zip(
        batch.samples,
        version.entries,
        reviews,
        values,
        strict=True,
    ):
        require(
            sample
            == _normalize(
                raw, review, sample.intrinsics.calibration, *media, measure_width=blender is None
            )
            and entry.perceptual_hash == review.perceptual_hash,
            "fixture_normalized_sample_mismatch",
        )
        samples.append(sample)
        groups[
            GroupedSample(
                entry.sample_id,
                entry.family,
                entry.rgb_sha256,
                entry.perceptual_hash,
                entry.partition,
            )
        ] = None
    require(
        _portable_digest(batch, version.source, split) == version.portable_content_sha256,
        "fixture_portable_digest_mismatch",
    )
    require(
        _statistics(batch, payloads, reviews, split) == version.statistics,
        "fixture_statistics_mismatch",
    )
    samples = tuple(samples)
    targets = (
        _verify_rdls(
            archive,
            version,
            samples,
            parent.version.rdls_manifest if parent is not None else None,
            lineage is not None,
        )
        if blender is None
        else ()
    )
    legacy = parent.legacy_revisions if parent is not None else ()
    if lineage is None:
        legacy += (version.revision,)
    return _Verified(
        version,
        lineage is not None,
        samples,
        targets,
        tuple(groups),
        legacy,
        blender_pin,
        (
            "actual_blender_verified_family"
            if blender.proof.execution is not None
            else "simulated_oracle"
        )
        if blender is not None
        else None,
    )


def _verify_chain(
    records,
    archive: ResearchReader,
    pin: ArtifactRef,
    dataset_id: str,
    revision: int,
    *,
    as_parent=False,
) -> _Verified:
    version = _registered(archive, pin, dataset_id, revision, as_parent=as_parent)
    parent = (
        _verify_chain(records, archive, version.parent, dataset_id, revision - 1, as_parent=True)
        if version.parent is not None
        else None
    )
    return _verify_snapshot(records, archive, pin, version, parent)


def _report(pin: ArtifactRef, verified: _Verified, *, detailed=False) -> dict:
    version = verified.version
    pins = [
        asdict(DatasetPin(pin, partition))
        for partition in (
            DatasetPartition.TRAIN,
            DatasetPartition.VALIDATION,
            DatasetPartition.DEVELOPMENT,
        )
        if any(entry.partition is partition for entry in version.entries)
    ]
    report = {
        "dataset_id": version.dataset_id,
        "revision": version.revision,
        "manifest": asdict(pin),
        "input_sha256": version.input_sha256,
        "portable_content_sha256": version.portable_content_sha256,
        "source": asdict(version.source),
        "runtime": asdict(version.runtime),
        "dataset_pins": pins,
        "statistics": asdict(version.statistics),
        "rdls_manifest": asdict(version.rdls_manifest) if version.rdls_manifest else None,
        "lineage_profile": "exact_normalized_sample" if verified.exact else "legacy_sample_id",
        "legacy_lineage_revisions": list(verified.legacy_revisions),
        "rdls_eligible_fixture_targets": sum(
            target.error_m is not None for target in verified.targets
        ),
    }
    if verified.blender_admission is not None:
        report["blender_admission"] = asdict(verified.blender_admission)
        report["blender_evidence_class"] = verified.blender_evidence_class
        scene = scene_for(version.entries[0].family)
        report["authored_geometry"] = verify_mesh(scene, mesh_for(scene))
    if detailed:
        report["samples"] = [
            {
                "partition": entry.partition.value,
                "record": asdict(entry.normalized),
                "rdls_target": asdict(target) if target is not None else None,
                **asdict(sample),
            }
            for entry, sample, target in zip(
                version.entries,
                verified.samples,
                verified.targets or (None,) * len(verified.samples),
                strict=True,
            )
        ]
    return report


def inspect_dataset(
    service, token, scope, dataset_id: str, revision: int, *, detailed=False
) -> dict:
    rdls.identifier(dataset_id)

    def inspect(records):
        archive = ResearchReader(records)
        pin = archive.resolve(_key(dataset_id, revision))
        require(pin is not None, "fixture_dataset_not_found")
        return _report(
            pin, _verify_chain(records, archive, pin, dataset_id, revision), detailed=detailed
        )

    return service.read(token, scope, inspect, private=True)


def ingest(
    service,
    token,
    scope,
    directory: Path,
    runtime: RuntimePins,
    *,
    verify_runtime: Callable[[], None] | None = None,
    blender: AuthoredBlender | None = None,
) -> dict:
    """Validate all inputs before writing, then commit version and both registries atomically."""
    service.read(token, scope, _operator, private=True)
    if verify_runtime is not None:
        verify_runtime()
    digest = None
    try:
        require(
            directory.is_dir() and not directory.is_symlink() and not directory.is_junction(),
            "fixture_input_directory",
        )
        raw = _read_file(directory / INDEX, MAX_RECORD_BYTES)
        digest = sha256(raw).hexdigest()
        batch = decode(raw, INPUT_SCHEMA, Batch)
        require(batch.scope == scope, "fixture_scope_mismatch")
        source = source_profile(batch.source_id, batch.source_version)
        adapter = _adapter(source, blender)
        require(raw == batch_bytes(batch), "fixture_input_not_canonical")
        payloads = _payloads(directory, batch)
        if blender is not None and blender.proof.execution is not None:
            require(
                blender.authorize is not None
                and verify_runtime is not None
                and blender.proof.execution.runtime == runtime,
                "blender_trusted_execution_required",
            )
            blender.authorize()
        reviews = adapter.prepare(batch, payloads)
        if blender is not None:
            digest = blender_input_digest(batch, blender.proof)
        require(
            all(
                row.calibration.grid == review.grid
                for row, review in zip(batch.samples, reviews, strict=True)
            ),
            "fixture_calibration_grid_mismatch",
        )
        key = _key(batch.dataset_id, batch.revision)

        def replay(records, _receipt):
            _operator(records)
            archive = ResearchReader(records)
            pin = archive.resolve(key)
            require(pin is not None, "fixture_dataset_not_found")
            verified = _verify_chain(records, archive, pin, batch.dataset_id, batch.revision)
            require(
                (verified.version.input_sha256, verified.version.runtime) == (digest, runtime),
                "fixture_revision_conflict",
            )
            result = _report(pin, verified)
            if verify_runtime is not None:
                verify_runtime()
            return result

        def publish(records):
            _operator(records)
            archive = ResearchWriter(records)
            if archive.resolve(key) is not None:
                return replay(records, None)
            parent = (
                _verify_chain(
                    records,
                    archive,
                    batch.parent,
                    batch.dataset_id,
                    batch.revision - 1,
                    as_parent=True,
                )
                if batch.parent is not None
                else None
            )
            if parent is not None:
                require(
                    (parent.version.source, parent.version.validation_percent)
                    == (source, batch.validation_percent),
                    "fixture_parent_mismatch",
                )
            split = _split(
                batch,
                reviews,
                parent.groups if parent is not None else (),
                development=blender is not None,
            )
            entries, rdls_entries = [], []
            for spec, review, partition in zip(
                batch.samples, reviews, split.partitions, strict=True
            ):
                sample = _sample_payload(
                    archive, spec, payloads, review, measure_width=blender is None
                )
                pin = save(archive, SAMPLE_SCHEMA, sample)
                entry = DatasetEntry(
                    spec.sample_id,
                    spec.family,
                    partition,
                    pin,
                    sample.rgb.sha256,
                    sample.perceptual_hash,
                )
                entries.append(entry)
                if blender is None:
                    rdls_entries.append(_rdls_entry(archive, sample, entry, source, digest))
            rdls_pin = None
            if blender is None:
                rdls_pin = rdls.DatasetRegistry(archive).register(
                    rdls.Manifest(
                        scope,
                        f"s14-{batch.dataset_id}",
                        batch.revision,
                        tuple(rdls_entries),
                        parent.version.rdls_manifest if parent is not None else None,
                    )
                )
            else:
                publish_support(archive, batch.dataset_id, batch.revision, blender)
            manifest = DatasetVersion(
                scope,
                batch.dataset_id,
                batch.revision,
                batch.parent,
                digest,
                _portable_digest(batch, source, split),
                source,
                batch.seed,
                batch.validation_percent,
                NEAR_PROFILE,
                runtime,
                tuple(entries),
                _statistics(batch, payloads, reviews, split),
                rdls_pin,
            )
            pin = save(archive, DATASET_SCHEMA, manifest, binding=key)
            save(
                archive,
                LINEAGE_SCHEMA,
                pin,
                binding=_lineage_key(batch.dataset_id, batch.revision),
            )
            stored = _registered(archive, pin, batch.dataset_id, batch.revision)
            result = _report(pin, _verify_snapshot(records, archive, pin, stored, parent))
            if verify_runtime is not None:
                verify_runtime()
            return result

        return service.write(
            token,
            scope,
            BATCH_OPERATION,
            key,
            {"input_sha256": digest, **asdict(runtime)},
            publish,
            private=True,
            replay=replay,
        )
    except (Fault, ResearchError, ContractError, OSError) as error:
        if isinstance(error, Fault) and error.status in (401, 403):
            raise
        reason = (
            error.code
            if isinstance(error, Fault)
            else (
                str(error)
                if isinstance(error, ResearchError)
                else "fixture_validation_or_io_failed"
            )
        )
        try:
            service.store.quarantine_notice(
                canonical(
                    {
                        "kind": "stage14_rejection",
                        "scope": scope,
                        "input_sha256": digest,
                        "reason": reason,
                    }
                )
            )
        except OSError:
            error.add_note("dataset_quarantine_notice_unavailable")
        raise
