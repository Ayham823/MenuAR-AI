"""Transactional external qualification using the canonical Stage 14 storage and bindings."""

import json
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from time import monotonic
from zipfile import BadZipFile

from ai.contracts.core import ArtifactRef
from ai.contracts.evidence import DatasetPartition, DatasetPin
from backend.blender_runtime import host_memory
from backend.dataset_pipeline import _operator, _read_file
from backend.external_acquire import _acquire_approved, read_deliveries, regular_directory
from backend.external_authority import (
    QUALIFIED,
    TEST_PROFILE,
    CurrentCustody,
    SourceApproval,
    admission_status,
    record_admission,
    require_custody,
)
from backend.external_codec_evidence import DecoderEvidence, archived_evidence, conversion_payloads
from backend.external_quarantine import BootstrapEvidence, archived_bootstrap
from backend.stage06_archive import REGISTRY, ResearchReader, ResearchWriter
from training.dataset_ingest import RuntimePins
from training.dataset_split import NEAR_PROFILE, GroupedSample, assign_groups
from training.external_dataset import Approval, Subset, portable_digest
from training.external_media import normalize
from training.external_native import NativeSubset, decode_manifest, normalized_group
from training.records import MAX_RECORD_BYTES, ResearchError, canonical, load, require, save

DATASET = "stage14.external-dataset"
GROUP = "stage14.external-group"
MEDIA = "stage14-external-media"
CUSTODIED_MEDIA = "application/vnd.menuar.external-media"
MAX_HISTORY = 16
MAX_SCREEN_IMAGES = 1024
MAX_TOTAL_INSPECTION_BYTES = 256 * 1024**2
FIXTURE = "authored_external_format_fixture"
RESEARCH_READ = DatasetPartition.DEVELOPMENT


@dataclass(frozen=True, slots=True)
class GroupRecord:
    group_id: str
    media: tuple[ArtifactRef, ...]
    normalized_sha256: str


@dataclass(frozen=True, slots=True)
class Version:
    source_manifest: ArtifactRef
    approval: ArtifactRef | None
    profile: str
    groups: tuple[ArtifactRef, ...]
    history: tuple[ArtifactRef, ...]
    runtime: RuntimePins
    report_sha256: str


def _key(kind: str, dataset: str, revision: int) -> str:
    return f"stage14-external-{kind}-{dataset}-{revision}"


def _operator_scope(service, token: str, scope: str) -> None:
    service.read(token, scope, _operator, private=True)


def acquire(
    service,
    token,
    scope,
    manifest: bytes,
    approval: SourceApproval,
    dest: Path,
    verify,
    *,
    test_transport=None,
):
    _operator_scope(service, token, scope)
    subset = decode_manifest(manifest)
    require(subset.scope == scope, "external_wrong_scope")
    grant = approval.verify(subset, manifest, "download")
    _upstream_guard(subset)
    require(approval.test_only == (test_transport is not None), "external_test_transport_required")

    def preflight():
        _operator_scope(service, token, scope)
        approval.verify(subset, manifest, "download")
        _host_ready(grant, dest.parent, 0)
        verify()

    preflight()
    _acquire_approved(dest, subset, grant, preflight, opener=test_transport)
    preflight()


def _upstream_guard(subset):
    if isinstance(subset, NativeSubset):
        require(
            all(g.upstream_split != "publisher_test" for g in subset.groups),
            "external_upstream_test_hold",
        )


def _host_ready(grant: Approval, root: Path, additional: int) -> None:
    regular_directory(root)
    require(
        shutil.disk_usage(root).free >= grant.free_disk_reserve_bytes + additional,
        "external_free_disk",
    )
    require(host_memory()[1] >= 512 * 1024**2 + 4 * grant.extracted_bytes, "external_host_memory")


def _asset_binding(profile, role, sha):
    return f"{role}-{sha}" if profile == FIXTURE else f"custody-{profile}-{role}-{sha}"


def _binding(archive, pin, version: Version, subset: Subset):
    require(
        subset.scope == archive.scope
        and version.profile in (QUALIFIED, FIXTURE, TEST_PROFILE)
        and archive.resolve(_key(version.profile, subset.dataset_id, subset.revision)) == pin
        and (version.approval is None) == (version.profile == FIXTURE),
        "external_registry_binding",
    )


def _normalize_group(subset, group, data):
    fixture = subset.release in ("fixture-v1", "authored-authority-v1")
    if isinstance(subset, NativeSubset):
        return normalized_group(subset, group, data, fixture=fixture)
    return normalize(
        subset.source,
        group,
        {a.role: data[a.delivery, a.member] for a in group.assets},
        fixture=fixture,
    )


def _normalized(subset: Subset, data: dict) -> tuple[dict, ...]:
    return tuple(_normalize_group(subset, group, data) for group in subset.groups)


def _history(records, archive, profile: str) -> tuple[ArtifactRef, ...]:
    # Query the same canonical binding index as the existing Stage 14 pipeline.
    prefix = f"stage14-external-{profile}-"
    keys = records.connection.execute(
        """SELECT DISTINCT key FROM idempotency
           WHERE scope_id=? AND operation=? AND substr(key, 1, ?)=? ORDER BY key LIMIT ?""",
        (archive.scope, REGISTRY, len(prefix), prefix, MAX_HISTORY + 1),
    ).fetchall()
    require(len(keys) <= MAX_HISTORY, "external_history_limit")
    return tuple(archive.resolve(row[0]) for row in keys)


def _read_existing(records, archive, pin, custody, operation):
    version = load(archive, pin, DATASET, Version)
    manifest = archive.get(version.source_manifest)
    subset = decode_manifest(manifest)
    _binding(archive, pin, version, subset)
    status = (
        admission_status(archive, pin, version, subset, manifest, custody, operation)
        if (version.approval is not None)
        else None
    )
    require(len(version.groups) == len(subset.groups), "external_group_correspondence")
    restored, conversions = [], []
    for group, group_pin in zip(subset.groups, version.groups, strict=True):
        row = load(archive, group_pin, GROUP, GroupRecord)
        require(
            row.group_id == group.group_id and len(row.media) == len(group.assets),
            "external_group_correspondence",
        )
        data = {}
        files = subset.files()
        for a, media in zip(group.assets, row.media, strict=True):
            receipt = files[a.delivery, a.member]
            require(
                media
                == archive.bound_artifact(
                    MEDIA, _asset_binding(version.profile, a.role, receipt.sha256)
                )
                and media.sha256 == receipt.sha256,
                "external_media_correspondence",
            )
            raw, mime = records.download(media.identifier, external_custody=True)
            require(
                mime
                == ("application/octet-stream" if version.profile == FIXTURE else CUSTODIED_MEDIA)
                and len(raw) == receipt.size,
                "external_media_correspondence",
            )
            data[a.delivery, a.member] = raw
        conversions.extend(
            data[a.delivery, a.member] for a in group.assets if a.role == "decoded-receipt"
        )
        normalized = _normalize_group(subset, group, data)
        require(portable_digest(normalized) == row.normalized_sha256, "external_normalized_digest")
        restored.append(normalized)
    if status is not None:
        receipt, _ = status
        if conversions:
            archived_evidence(archive, pin).verify(
                subset,
                conversions,
                receipt.rights_receipt_sha256,
                test_only=version.profile == TEST_PROFILE,
                admitted_at=datetime.fromisoformat(receipt.admitted_at_utc),
            )
        if version.profile == QUALIFIED and subset.source == "nutrition5k":
            archived_bootstrap(archive, pin).verify(subset, manifest, version.approval.sha256)
    return version, subset, tuple(restored), status


def _groups_for_screening(subset: Subset, groups: tuple[dict, ...]) -> tuple[GroupedSample, ...]:
    return tuple(
        GroupedSample(
            f"{subset.source}:{subset.release}:{g['group_id']}:{index:02d}",
            f"{subset.source}:{g['group_id']}",
            signature["sha256"],
            signature["perceptual"],
            {
                "publisher_train": DatasetPartition.TRAIN,
                "publisher_validation": DatasetPartition.VALIDATION,
                "publisher_test": DatasetPartition.LOCKED_TEST,
            }.get(g.get("upstream_split")),
            tuple(g["ancestors"]),
        )
        for g in groups
        for index, signature in enumerate(g["signatures"])
    )


def _report(records, archive, subset: Subset, profile: str, groups, history, custody, operation):
    require(len(history) == len(set(history)) <= MAX_HISTORY, "external_history_limit")
    current = _groups_for_screening(subset, groups)
    previous = []
    bytes_to_inspect = sum(f.size for f in subset.files().values())
    require(len(current) <= MAX_SCREEN_IMAGES, "external_screening_image_limit")
    for pin in history:
        head = load(archive, pin, DATASET, Version)
        other = decode_manifest(archive.get(head.source_manifest))
        require(head.profile == profile, "external_history_profile")
        bytes_to_inspect += sum(f.size for f in other.files().values())
        require(bytes_to_inspect <= MAX_TOTAL_INSPECTION_BYTES, "external_inspection_byte_limit")
        _, _, verified, _ = _read_existing(records, archive, pin, custody, operation)
        previous.extend(_groups_for_screening(other, verified))
        require(len(current) + len(previous) <= MAX_SCREEN_IMAGES, "external_screening_image_limit")
    split = assign_groups(current, tuple(previous), 0, 25, count_history_matches=True)
    report = {
        "status": profile,
        "source": subset.source,
        "release": subset.release,
        "adapter": subset.adapter,
        "dataset_id": subset.dataset_id,
        "revision": subset.revision,
        "usage_partition": str(
            RESEARCH_READ if profile == QUALIFIED else DatasetPartition.SYNTHETIC_FIXTURE
        ),
        "training_or_rdls_targets": 0,
        "statistics": {
            "groups": len(groups),
            "portable_assets": len(subset.files()),
            "portable_bytes": sum(f.size for f in subset.files().values()),
            "disclosed_rgb": sum("rgb" in g for g in groups),
            "video_frames": sum(g.get("video", {}).get("frames", 0) for g in groups),
            "annotation_groups": sum(
                "annotation" in g and g["annotation"]["state"] == "review_existing_mask"
                for g in groups
            ),
            "flagged_rgb_groups": sum(bool(g.get("rgb", {}).get("flags")) for g in groups),
            "components": split.components,
            "duplicate_profile": NEAR_PROFILE,
            "exact_pairs": split.exact_pairs,
            "near_pairs": split.near_pairs,
            "historical_cohorts_screened": len(history),
        },
        "screened_components": dict(
            zip((row.sample_id for row in current), split.component_keys, strict=True)
        ),
        "groups": json.loads(canonical(groups)),
    }

    if isinstance(subset, NativeSubset):
        sessions = [c for group in groups for c in group["captures"]]
        views = [v for session in sessions for v in session["views"]]
        report["statistics"].update(
            capture_sessions=len(sessions),
            disclosed_rgb=len(views),
            video_streams=sum(len(c["stream_ids"]) for c in sessions),
            video_frames=sum(g["video_frames"] for g in groups),
            annotation_groups=sum(
                any(
                    v["annotation"]["state"] == "review_existing_mask"
                    for c in g["captures"]
                    for v in c["views"]
                )
                for g in groups
            ),
            flagged_rgb_groups=sum(
                any(bool(v["rgb"]["flags"]) for c in g["captures"] for v in c["views"])
                for g in groups
            ),
        )
    return report


def _parent(archive, subset, kind, history):
    if subset.parent is not None:
        expected = archive.resolve(_key(kind, subset.dataset_id, subset.revision - 1))
        require(subset.parent == expected and expected in history, "external_parent_mismatch")
        parent = load(archive, expected, DATASET, Version)
        previous = decode_manifest(archive.get(parent.source_manifest))
        require(
            (previous.source, previous.release, previous.adapter, previous.custody)
            == (subset.source, subset.release, subset.adapter, subset.custody),
            "external_parent_source_mismatch",
        )


def _inspect(records, pin, profile, custody=None):
    archive = ResearchReader(records)
    version, subset, groups, status = _read_existing(records, archive, pin, custody, "audit")
    require(version.profile == profile and pin not in version.history, "external_registry_profile")
    _parent(archive, subset, profile, version.history)
    report = _report(records, archive, subset, profile, groups, version.history, custody, "audit")
    require(portable_digest(report) == version.report_sha256, "external_restored_report_mismatch")
    result = report | {
        "portable_content_sha256": version.report_sha256,
        "runtime": asdict(version.runtime),
        "dataset_pin": asdict(
            DatasetPin(
                pin,
                RESEARCH_READ
                if version.profile == QUALIFIED
                else DatasetPartition.SYNTHETIC_FIXTURE,
            )
        ),
    }

    if status is not None:
        receipt, state = status
        result["authorization"] = {
            "status": state,
            "admitted_at_utc": receipt.admitted_at_utc,
            "expires_on": receipt.expires_on,
            "approval_sha256": receipt.configured_approval_sha256,
            "operation": receipt.operation,
        }
        eligible = state == "active" and _development_allowed(custody, subset, receipt)
        result["authorization"]["development_allowed"] = eligible
        if not eligible:
            result.pop("dataset_pin", None)
    return result


def _development_allowed(custody, subset, receipt):
    try:
        return not require_custody(
            custody, subset, receipt.configured_approval_sha256, "develop"
        ).withdrawn
    except ResearchError as error:
        if str(error) != "external_custody_denied":
            raise
        return False


def use_dataset_pin(service, token, scope, pin: DatasetPin, *, custody: CurrentCustody, action):
    """Authorize a cached pin in the same scoped read transaction as development use."""
    require(pin.partition is RESEARCH_READ, "external_development_partition_required")

    def read(records):
        archive = ResearchReader(records)
        version = load(archive, pin.manifest, DATASET, Version)
        require(
            version.profile == QUALIFIED and version.approval is not None,
            "external_development_profile",
        )
        raw = archive.get(version.source_manifest)
        subset = decode_manifest(raw)
        _binding(archive, pin.manifest, version, subset)
        _, state = admission_status(archive, pin.manifest, version, subset, raw, custody, "develop")
        require(state == "active", "external_development_authority_inactive")
        _read_existing(records, archive, pin.manifest, custody, "develop")
        # Only the verified version is passed to the trusted in-process consumer.
        return action(version)

    return service.read(token, scope, read, private=True)


def inspect(
    service,
    token,
    scope,
    dataset_id,
    revision,
    *,
    fixture=False,
    custody=None,
    test_only=False,
):
    profile = FIXTURE if fixture else TEST_PROFILE if test_only else QUALIFIED

    def read(records):
        archive = ResearchReader(records)
        pin = archive.resolve(_key(profile, dataset_id, revision))
        require(pin is not None, "external_dataset_not_found")
        return _inspect(records, pin, profile, custody)

    return service.read(token, scope, read, private=True)


def _qualify(
    service,
    token,
    scope,
    manifest: bytes,
    staging: Path,
    runtime: RuntimePins,
    verify: Callable[[], None],
    *,
    approval: SourceApproval | None,
) -> dict:
    _operator_scope(service, token, scope)
    subset = decode_manifest(manifest)
    require(subset.scope == scope, "external_wrong_scope")
    if approval is None:
        require(
            subset.release == "fixture-v1" and all(d.url is None for d in subset.deliveries),
            "external_fixture_namespace",
        )
        profile, seconds = FIXTURE, 30
    else:
        grant = approval.verify(subset, manifest, "qualify")
        _host_ready(grant, staging, 4 * grant.extracted_bytes)
        _host_ready(grant, service.settings.root, 4 * grant.extracted_bytes)
        profile, seconds = approval.profile, grant.seconds
        _upstream_guard(subset)
    custody = approval.custody if approval else None
    verify()
    until = monotonic() + seconds
    try:
        payloads = read_deliveries(staging, subset, until)
        groups = _normalized(subset, payloads)
        if approval is not None:
            conversions = conversion_payloads(subset, payloads)
            if conversions:
                require(
                    isinstance(approval.decoder_evidence, DecoderEvidence),
                    "external_decoder_evidence_missing",
                )
                approval.decoder_evidence.verify(
                    subset,
                    conversions,
                    grant.rights_receipt_sha256,
                    test_only=approval.test_only,
                )
            if not approval.test_only and subset.source == "nutrition5k":
                require(
                    isinstance(approval.bootstrap_evidence, BootstrapEvidence),
                    "external_bootstrap_qualification_required",
                )
                approval.bootstrap_evidence.verify(subset, manifest, approval.trusted_digest)
    except (OSError, ValueError, BadZipFile) as error:
        try:
            service.store.quarantine_notice(
                canonical(
                    {
                        "kind": "stage14_external_input_rejected",
                        "scope": scope,
                        "manifest_sha256": sha256(manifest).hexdigest(),
                        "error_class": type(error).__name__,
                    }
                )
            )
        except OSError:
            error.add_note("external_quarantine_notice_unavailable")
        raise
    op = "stage14-external-qualification"
    key = _key(profile, subset.dataset_id, subset.revision)
    command = {
        "source": sha256(manifest).hexdigest(),
        "approval": approval.trusted_digest if approval is not None else None,
    }

    def freshness():
        require(monotonic() < until, "external_deadline")
        if approval is not None:
            approval.verify(subset, manifest, "qualify")
        verify()

    def write(records):
        _operator(records)
        archive = ResearchWriter(records)
        pin = archive.resolve(key)
        if pin is not None:
            version = load(archive, pin, DATASET, Version)
            require(
                command
                == {
                    "source": version.source_manifest.sha256,
                    "approval": version.approval.sha256 if version.approval else None,
                },
                "external_revision_conflict",
            )
            return replay(records, asdict(pin))
        history = _history(records, archive, profile)
        require(len(history) < MAX_HISTORY, "external_history_limit")
        _parent(archive, subset, profile, history)
        report = _report(records, archive, subset, profile, groups, history, custody, "screen")
        group_pins = []
        for group, normalized in zip(subset.groups, groups, strict=True):
            media = tuple(
                archive.publish(
                    MEDIA,
                    _asset_binding(profile, asset.role, sha256(raw).hexdigest()),
                    raw,
                    "evidence",
                    "application/octet-stream" if profile == FIXTURE else CUSTODIED_MEDIA,
                )
                for asset in group.assets
                for raw in (payloads[asset.delivery, asset.member],)
            )
            group_pins.append(
                save(
                    archive, GROUP, GroupRecord(group.group_id, media, portable_digest(normalized))
                )
            )
            freshness()
        version = Version(
            archive.put(manifest),
            archive.put(approval.data) if approval else None,
            profile,
            tuple(group_pins),
            history,
            runtime,
            portable_digest(report),
        )
        pin = save(archive, DATASET, version, binding=key)
        if approval is not None:
            freshness()
            record_admission(archive, pin, version, approval, grant)
            if conversions:
                approval.decoder_evidence.archive(archive, pin)
            if not approval.test_only and subset.source == "nutrition5k":
                approval.bootstrap_evidence.archive(archive, pin)

        _inspect(records, pin, profile, custody)
        freshness()
        return asdict(pin)

    def replay(records, raw):
        _operator(records)
        pin = ArtifactRef(**raw)
        _inspect(records, pin, profile, custody)
        freshness()
        return raw

    pin = service.write(token, scope, op, key, command, write, private=True, replay=replay)
    return service.read(
        token,
        scope,
        lambda records: _inspect(records, ArtifactRef(**pin), profile, custody),
        private=True,
    )


def qualify(service, token, scope, manifest, staging, runtime, verify, *, approval: SourceApproval):
    require(isinstance(approval, SourceApproval), "external_approval_required")
    return _qualify(service, token, scope, manifest, staging, runtime, verify, approval=approval)


def source_manifest(path: Path) -> bytes:
    regular_directory(path.parent)
    return _read_file(path, MAX_RECORD_BYTES)
