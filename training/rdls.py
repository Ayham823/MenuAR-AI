"""Synthetic dataset registry, reference-aware analysis and task target contracts."""

import re
from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.core import ArtifactRef
from training.records import Archive, decode, finite, load, require, save

_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")


def identifier(value: str) -> None:
    require(type(value) is str and _ID.fullmatch(value) is not None, "invalid_research_id")


def _provenance(scope, sample_id, dish_group, attribution, source_version, rights):
    for identity in (scope, sample_id, dish_group):
        identifier(identity)
    require(isinstance(rights, Rights), "invalid_source_rights")
    require(
        0 < len(attribution.strip()) <= 200 and 0 < len(source_version.strip()) <= 80,
        "missing_source_provenance",
    )


class Partition(StrEnum):
    TRAIN = "train"
    VALIDATION = "validation"
    LOCKED_TEST = "locked_test"


class Rights(StrEnum):
    APPROVED = "approved_synthetic"
    UNKNOWN = "unknown"
    DENIED = "denied"


class Origin(StrEnum):
    SYNTHETIC = "synthetic_fixture"
    MANUAL_RESULT = "simulated_manual_result"
    PRODUCT = "product_capture"
    EXTERNAL = "real_external"


class ReferenceKind(StrEnum):
    PHYSICAL = "independent_physical"
    SYNTHETIC = "authored_synthetic"
    CORRECTION = "reviewed_correction"
    TEACHER = "teacher_prediction"
    UNKNOWN = "unknown"


class Support(StrEnum):
    OBSERVED = "observed"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


class Unit(StrEnum):
    M = "m"
    CM = "cm"
    MM = "mm"


@dataclass(frozen=True, slots=True)
class Length:
    value: float | None
    unit: Unit
    frame: str
    support: Support
    uncertainty: float | None = None

    def __post_init__(self):
        identifier(self.frame)
        require(
            isinstance(self.unit, Unit) and isinstance(self.support, Support),
            "invalid_length_metadata",
        )
        require((self.value is None) == (self.support is Support.UNKNOWN), "invalid_unknown_value")
        if self.value is not None:
            require(finite(self.value) and self.value > 0, "invalid_length")
        if self.uncertainty is not None:
            require(finite(self.uncertainty) and self.uncertainty >= 0, "invalid_uncertainty")
            require(self.value is not None, "uncertainty_without_length")

    def metres(self) -> float | None:
        if self.value is None:
            return None
        return self.value * {Unit.M: 1.0, Unit.CM: 0.01, Unit.MM: 0.001}[self.unit]


@dataclass(frozen=True, slots=True)
class Source:
    scope: str
    sample_id: str
    dish_group: str
    origin: Origin
    rights: Rights
    attribution: str
    source_version: str
    original: ArtifactRef | None = None

    def __post_init__(self):
        _provenance(
            self.scope,
            self.sample_id,
            self.dish_group,
            self.attribution,
            self.source_version,
            self.rights,
        )
        require(isinstance(self.origin, Origin), "invalid_source")
        require(
            (self.original is not None) == (self.origin is Origin.MANUAL_RESULT),
            "invalid_manual_pin",
        )


@dataclass(frozen=True, slots=True)
class ManualFixture:
    scope: str
    sample_id: str
    dish_group: str
    purpose: str
    pairing: str | None
    attribution: str
    source_version: str
    rights: Rights
    length: Length

    def __post_init__(self):
        _provenance(
            self.scope,
            self.sample_id,
            self.dish_group,
            self.attribution,
            self.source_version,
            self.rights,
        )
        require(self.purpose == "synthetic_fixture", "source_purpose_forbidden")
        if self.pairing is not None:
            identifier(self.pairing)
        require(
            self.length.support in (Support.INFERRED, Support.UNKNOWN),
            "manual_result_cannot_claim_observed",
        )

    def source(self, original: ArtifactRef) -> Source:
        return Source(
            self.scope,
            self.sample_id,
            self.dish_group,
            Origin.MANUAL_RESULT,
            self.rights,
            self.attribution,
            self.source_version,
            original,
        )


def ingest_manual_fixture(archive: Archive, data: bytes) -> ArtifactRef:
    """Preserve a local synthetic export and register its asserted provenance."""
    fixture = decode(data, "manual_fixture", ManualFixture)
    require(fixture.scope == archive.scope, "foreign_source")
    original = archive.put(data)
    return save(archive, "fixture_source", fixture.source(original))


@dataclass(frozen=True, slots=True)
class Reference:
    source: ArtifactRef
    pairing: str | None
    kind: ReferenceKind
    length: Length


@dataclass(frozen=True, slots=True)
class Bundle:
    sample_id: str
    result_source: ArtifactRef
    pairing: str | None
    result_length: Length
    reference: Reference | None
    alignment: str

    def __post_init__(self):
        identifier(self.sample_id)
        if self.pairing is not None:
            identifier(self.pairing)
        if self.reference is not None and self.reference.pairing is not None:
            identifier(self.reference.pairing)
        require(self.alignment in ("identity", "shape_only", "unknown"), "invalid_alignment")


@dataclass(frozen=True, slots=True)
class Entry:
    sample_id: str
    dish_group: str
    partition: Partition
    bundle: ArtifactRef

    def __post_init__(self):
        identifier(self.sample_id)
        identifier(self.dish_group)
        require(isinstance(self.partition, Partition), "invalid_partition")


@dataclass(frozen=True, slots=True)
class Manifest:
    scope: str
    dataset_id: str
    revision: int
    entries: tuple[Entry, ...]
    parent: ArtifactRef | None = None

    def __post_init__(self):
        identifier(self.scope)
        identifier(self.dataset_id)
        require(
            type(self.revision) is int and 1 <= self.revision <= 128, "invalid_dataset_revision"
        )
        require((self.parent is None) == (self.revision == 1), "invalid_dataset_parent")
        require(
            type(self.entries) is tuple and 1 <= len(self.entries) <= 128, "invalid_dataset_size"
        )
        require(
            len({entry.sample_id for entry in self.entries}) == len(self.entries),
            "duplicate_sample",
        )
        require(
            len({entry.bundle.sha256 for entry in self.entries}) == len(self.entries),
            "duplicate_bundle",
        )
        groups = {}
        for entry in self.entries:
            require(
                groups.setdefault(entry.dish_group, entry.partition) is entry.partition,
                "dish_partition_leakage",
            )


@dataclass(frozen=True, slots=True)
class Target:
    sample_id: str
    partition: Partition
    observable_m: float | None
    reference_m: float | None
    error_m: float | None
    reason: str | None
    bundle: ArtifactRef
    reference_source: ArtifactRef | None
    reference_uncertainty_m: float | None
    support: Support


@dataclass(frozen=True, slots=True)
class Analysis:
    dataset: ArtifactRef
    targets: tuple[Target, ...]


@dataclass(frozen=True, slots=True)
class NextViewTarget:
    """Future FA-MONBV payload. Missing objectives remain masked."""

    geometry_gain: float | None
    scale_gain: float | None
    texture_gain: float | None
    coverage_gain: float | None
    semantic_gain: float | None
    capture_cost: float | None
    evidence: ArtifactRef

    def __post_init__(self):
        for gain in (
            self.geometry_gain,
            self.scale_gain,
            self.texture_gain,
            self.coverage_gain,
            self.semantic_gain,
        ):
            require(gain is None or finite(gain), "invalid_gain")
        require(
            self.capture_cost is None or (finite(self.capture_cost) and self.capture_cost >= 0),
            "invalid_capture_cost",
        )


@dataclass(frozen=True, slots=True)
class MetricScaleTarget:
    """Future T5 payload. Inference uses only the observable side."""

    observable_m: float
    reference_m: float
    reference_evidence: ArtifactRef

    def __post_init__(self):
        require(
            all(finite(value) and value > 0 for value in (self.observable_m, self.reference_m)),
            "invalid_scale_target",
        )


class DatasetRegistry:
    def __init__(self, archive: Archive):
        self.archive = archive

    def register(self, manifest: Manifest) -> ArtifactRef:
        self._check(manifest)
        self._history(manifest)
        # Validate the full fixture inventory before publishing its manifest.
        for entry in manifest.entries:
            self._target(entry)
        return save(self.archive, "dataset", manifest, binding=self._key(manifest))

    @staticmethod
    def _key(manifest: Manifest) -> str:
        return f"dataset-{manifest.dataset_id}-{manifest.revision}"

    def _registered(self, pin: ArtifactRef) -> Manifest:
        manifest = load(self.archive, pin, "dataset", Manifest)
        self._check(manifest)
        require(self.archive.resolve(self._key(manifest)) == pin, "unregistered_dataset_revision")
        return manifest

    def _check(self, manifest: Manifest) -> None:
        require(manifest.scope == self.archive.scope, "foreign_dataset_scope")
        require(
            all(
                entry.partition in (Partition.TRAIN, Partition.VALIDATION)
                for entry in manifest.entries
            ),
            "partition_forbidden",
        )

    def _history(self, manifest: Manifest) -> None:
        groups, samples, bundles, sources = {}, {}, {}, {}
        history = []
        current = manifest
        while True:
            history.append(current)
            for entry in current.entries:
                require(
                    groups.setdefault(entry.dish_group, entry.partition) is entry.partition,
                    "dish_partition_leakage",
                )
                identity = (entry.dish_group, entry.partition)
                require(
                    samples.setdefault(entry.sample_id, identity) == identity,
                    "sample_lineage_conflict",
                )
            if current.parent is None:
                break
            parent = self._registered(current.parent)
            require(
                parent.dataset_id == manifest.dataset_id
                and parent.revision == current.revision - 1,
                "invalid_dataset_parent",
            )
            current = parent

        # Keep the exact pins for reused bytes. New evidence can have a new digest
        # without changing the identity or split of the sample it describes.
        for current in history:
            for entry in current.entries:
                bundle_pin = entry.bundle
                existing = bundles.get(bundle_pin.sha256)
                require(
                    existing is None or existing == (bundle_pin, entry.sample_id),
                    "bundle_lineage_conflict",
                )
                if existing is not None:
                    continue
                bundles[bundle_pin.sha256] = (bundle_pin, entry.sample_id)
                bundle = load(self.archive, bundle_pin, "bundle", Bundle)
                pins = (bundle.result_source,)
                if bundle.reference is not None:
                    pins += (bundle.reference.source,)
                for pin in pins:
                    lineage = (pin, entry.sample_id)
                    require(
                        sources.setdefault(pin.sha256, lineage) == lineage,
                        "source_lineage_conflict",
                    )

    def targets(self, pin: ArtifactRef) -> tuple[Target, ...]:
        manifest = self._registered(pin)
        self._history(manifest)
        return tuple(self._target(entry) for entry in manifest.entries)

    def _source(self, ref: ArtifactRef, entry: Entry) -> Source:
        source = load(self.archive, ref, "fixture_source", Source)
        require(
            source.scope == self.archive.scope
            and source.sample_id == entry.sample_id
            and source.dish_group == entry.dish_group,
            "foreign_source",
        )
        require(
            source.origin in (Origin.SYNTHETIC, Origin.MANUAL_RESULT), "source_purpose_forbidden"
        )
        return source

    def _target(self, entry: Entry) -> Target:
        bundle = load(self.archive, entry.bundle, "bundle", Bundle)
        require(bundle.sample_id == entry.sample_id, "foreign_bundle")
        result = self._source(bundle.result_source, entry)
        if result.origin is Origin.MANUAL_RESULT:
            original = load(self.archive, result.original, "manual_fixture", ManualFixture)
            require(
                original.source(result.original) == result
                and original.pairing == bundle.pairing
                and original.length == bundle.result_length,
                "manual_lineage_mismatch",
            )
        reference = bundle.reference
        observed = bundle.result_length.metres()
        reason, expected = None, None
        reference_source = None
        if reference is not None:
            reference_source = self._source(reference.source, entry)
        if result.rights is not Rights.APPROVED or (
            reference_source is not None and reference_source.rights is not Rights.APPROVED
        ):
            reason = "training_rights_unresolved"
        elif reference is None or not bundle.pairing or bundle.pairing != reference.pairing:
            reason = "unpaired"
        elif (
            reference.kind is not ReferenceKind.SYNTHETIC
            or reference_source.origin is not Origin.SYNTHETIC
        ):
            reason = "reference_not_eligible"
        elif bundle.alignment != "identity" or bundle.result_length.frame != reference.length.frame:
            reason = "metric_alignment_missing"
        elif (
            observed is None
            or reference.length.support is not Support.OBSERVED
            or reference.length.value is None
        ):
            reason = "missing_observation"
        else:
            expected = reference.length.metres()
        uncertainty = None
        if expected is not None and reference.length.uncertainty is not None:
            uncertainty = (
                reference.length.uncertainty
                * {Unit.M: 1, Unit.CM: 0.01, Unit.MM: 0.001}[reference.length.unit]
            )
        return Target(
            entry.sample_id,
            entry.partition,
            observed,
            expected,
            observed - expected if expected is not None else None,
            reason,
            entry.bundle,
            reference.source if reference is not None else None,
            uncertainty,
            bundle.result_length.support,
        )
