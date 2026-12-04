"""Transactional, synthetic-only Stage 14 dataset intake and reporting."""

import stat
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from ai.contracts.capture import MaskKind, MaskRef
from ai.contracts.core import ArtifactRef, ContractError
from ai.contracts.evidence import DatasetPartition, DatasetPin
from ai.contracts.spatial import DepthKind, DepthRef, LengthUnit
from backend.errors import Fault
from backend.stage06_archive import ResearchReader, ResearchWriter
from training import rdls
from training.dataset_fixture import INDEX, AuthoredPlanes, batch_bytes
from training.dataset_ingest import (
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
    SourceAdapter,
    Statistics,
    source_profile,
)
from training.dataset_media import (
    MAX_BATCH_BYTES,
    RASTER_MIME,
    RGB_MIME,
    MediaReview,
)
from training.dataset_split import NEAR_PROFILE, GroupedSample, assign_groups
from training.records import MAX_RECORD_BYTES, ResearchError, canonical, decode, load, require, save

MEDIA_OPERATION = "stage14-authored-media"
BATCH_OPERATION = "stage14-authored-batch"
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


def _registered(archive: ResearchReader, pin: ArtifactRef) -> DatasetVersion:
    version = load(archive, pin, DATASET_SCHEMA, DatasetVersion)
    require(
        version.scope == archive.scope
        and archive.resolve(_key(version.dataset_id, version.revision)) == pin,
        "unregistered_fixture_dataset",
    )
    require(
        version.source == source_profile(version.source.source_id, version.source.version)
        and version.duplicate_profile == NEAR_PROFILE,
        "unsupported_fixture_profile",
    )
    return version


def _history(archive: ResearchReader, batch: Batch) -> tuple[DatasetVersion, ...]:
    history = []
    pin = batch.parent
    expected = batch.revision - 1
    while pin is not None:
        version = _registered(archive, pin)
        require(
            version.dataset_id == batch.dataset_id
            and version.revision == expected
            and version.source.source_id == batch.source_id
            and version.source.version == batch.source_version
            and version.validation_percent == batch.validation_percent,
            "fixture_parent_mismatch",
        )
        history.append(version)
        pin = version.parent
        expected -= 1
    return tuple(history)


def _sample_payload(archive: ResearchWriter, raw, data, review: MediaReview) -> Sample:
    def media(file, kind, mime):
        return archive.publish(
            MEDIA_OPERATION,
            f"{kind}-{file.sha256}",
            data[file.sha256],
            kind,
            mime,
        )

    rgb = media(raw.rgb, "image", RGB_MIME)
    mask = media(raw.mask, "evidence", RASTER_MIME)
    depth = media(raw.depth, "evidence", RASTER_MIME)
    validity = media(raw.validity, "evidence", RASTER_MIME)
    calibration = save(archive, CAMERA_SCHEMA, raw.calibration)
    intrinsics = raw.calibration.intrinsics(calibration)
    observed = (
        review.foreground_width_px
        * LengthUnit.MILLIMETRE.metres(review.foreground_depth)
        / intrinsics.fx_px
        if review.foreground_depth is not None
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


def _rdls_entry(archive, sample: Sample, partition: DatasetPartition, source) -> rdls.Entry:
    provenance = rdls.Source(
        archive.scope,
        sample.sample_id,
        sample.family,
        source.origin,
        source.rights,
        "MenuAR authored analytic plane fixture",
        source.version,
    )
    source_pin = save(archive, "fixture_source", provenance)
    supported = sample.observable_width_m is not None
    frame = sample.pose.session.identifier
    observation = rdls.Length(
        sample.observable_width_m,
        rdls.Unit.M,
        frame,
        rdls.Support.OBSERVED if supported else rdls.Support.UNKNOWN,
    )
    reference = rdls.Reference(
        source_pin,
        sample.sample_id,
        rdls.ReferenceKind.SYNTHETIC,
        rdls.Length(sample.authored_width_m, rdls.Unit.M, frame, rdls.Support.OBSERVED),
    )
    bundle = save(
        archive,
        "bundle",
        rdls.Bundle(
            sample.sample_id, source_pin, sample.sample_id, observation, reference, "identity"
        ),
    )
    return rdls.Entry(sample.sample_id, sample.family, rdls.Partition(partition.value), bundle)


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


def _verify_sample(records, archive, entry: DatasetEntry) -> Sample:
    sample = load(archive, entry.normalized, SAMPLE_SCHEMA, Sample)
    require(
        (sample.sample_id, sample.family, sample.rgb.sha256, sample.perceptual_hash)
        == (entry.sample_id, entry.family, entry.rgb_sha256, entry.perceptual_hash),
        "fixture_sample_lineage_mismatch",
    )
    calibration = load(archive, sample.intrinsics.calibration, CAMERA_SCHEMA, Calibration)
    require(
        sample.intrinsics == calibration.intrinsics(sample.intrinsics.calibration)
        and sample.pose == calibration.pose
        and sample.depth.camera == sample.pose.camera
        and sample.foreground.registered_image == sample.depth.registered_image == sample.rgb
        and sample.foreground.grid == sample.depth.grid == sample.intrinsics.grid,
        "fixture_sample_registration_mismatch",
    )
    specs = (
        (sample.rgb, "image", RGB_MIME),
        (sample.foreground.raster, "evidence", RASTER_MIME),
        (sample.depth.raster, "evidence", RASTER_MIME),
        (sample.depth.validity_mask, "evidence", RASTER_MIME),
    )
    for pin, kind, mime in specs:
        row = records.read("artifacts", pin.identifier)
        require(
            (row["sha256"], row["kind"], row["media_type"]) == (pin.sha256, kind, mime),
            "fixture_media_lineage_mismatch",
        )
        records.download(pin.identifier)
    return sample


def _report(records, archive, pin: ArtifactRef, version: DatasetVersion, *, detailed=False) -> dict:
    samples = [_verify_sample(records, archive, entry) for entry in version.entries]
    targets = rdls.DatasetRegistry(archive).targets(version.rdls_manifest)
    require(
        [(target.sample_id, target.partition.value) for target in targets]
        == [(entry.sample_id, entry.partition.value) for entry in version.entries],
        "fixture_rdls_lineage_mismatch",
    )
    pins = [
        asdict(DatasetPin(pin, partition))
        for partition in (DatasetPartition.TRAIN, DatasetPartition.VALIDATION)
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
        "rdls_manifest": asdict(version.rdls_manifest),
        "rdls_eligible_fixture_targets": sum(target.error_m is not None for target in targets),
    }
    if detailed:
        report["samples"] = [
            {
                "partition": entry.partition.value,
                "record": asdict(entry.normalized),
                **asdict(sample),
            }
            for entry, sample in zip(version.entries, samples, strict=True)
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
        return _report(records, archive, pin, _registered(archive, pin), detailed=detailed)

    return service.read(token, scope, inspect, private=True)


def ingest(service, token, scope, directory: Path, runtime: RuntimePins) -> dict:
    """Validate all inputs before writing, then commit version and both registries atomically."""
    service.read(token, scope, _operator, private=True)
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
        adapter = _ADAPTERS.get(batch.source_id)
        require(adapter is not None and adapter.profile == source, "dataset_adapter_unavailable")
        require(raw == batch_bytes(batch), "fixture_input_not_canonical")
        payloads = _payloads(directory, batch)
        reviews = adapter.prepare(batch, payloads)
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
            existing = _registered(archive, pin)
            require(
                (existing.input_sha256, existing.runtime) == (digest, runtime),
                "fixture_revision_conflict",
            )
            return _report(records, archive, pin, existing)

        def publish(records):
            _operator(records)
            archive = ResearchWriter(records)
            if archive.resolve(key) is not None:
                return replay(records, None)
            history = _history(archive, batch)
            past, verified = {}, set()
            for version in history:
                for entry in version.entries:
                    item = GroupedSample(
                        entry.sample_id,
                        entry.family,
                        entry.rgb_sha256,
                        entry.perceptual_hash,
                        entry.partition,
                    )
                    if entry.normalized not in verified:
                        _verify_sample(records, archive, entry)
                        verified.add(entry.normalized)
                    past.setdefault(item, None)
            current = tuple(
                GroupedSample(
                    row.sample_id, row.family, review.image_digest, review.perceptual_hash
                )
                for row, review in zip(batch.samples, reviews, strict=True)
            )
            split = assign_groups(current, tuple(past), batch.seed, batch.validation_percent)
            entries, rdls_entries = [], []
            for spec, review, partition in zip(
                batch.samples, reviews, split.partitions, strict=True
            ):
                sample = _sample_payload(archive, spec, payloads, review)
                pin = save(archive, SAMPLE_SCHEMA, sample)
                entries.append(
                    DatasetEntry(
                        spec.sample_id,
                        spec.family,
                        partition,
                        pin,
                        sample.rgb.sha256,
                        sample.perceptual_hash,
                    )
                )
                rdls_entries.append(_rdls_entry(archive, sample, partition, source))
            rdls_pin = rdls.DatasetRegistry(archive).register(
                rdls.Manifest(
                    scope,
                    f"s14-{batch.dataset_id}",
                    batch.revision,
                    tuple(rdls_entries),
                    history[0].rdls_manifest if history else None,
                )
            )
            portable = sha256(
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
            manifest = DatasetVersion(
                scope,
                batch.dataset_id,
                batch.revision,
                batch.parent,
                digest,
                portable,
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
            return _report(records, archive, pin, manifest)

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
