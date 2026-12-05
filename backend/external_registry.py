"""Transactional external qualification using the canonical Stage 14 storage and bindings."""

import json
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date
from hashlib import sha256
from pathlib import Path
from time import monotonic
from zipfile import BadZipFile

from ai.contracts.core import ArtifactRef
from ai.contracts.evidence import DatasetPartition, DatasetPin
from backend.blender_runtime import host_memory
from backend.dataset_pipeline import _operator, _read_file
from backend.external_acquire import _acquire_approved, read_deliveries, regular_directory
from backend.stage06_archive import REGISTRY, ResearchReader, ResearchWriter
from training.dataset_ingest import RuntimePins
from training.dataset_split import NEAR_PROFILE, GroupedSample, assign_groups
from training.external_dataset import (
    APPROVAL,
    MANIFEST,
    Approval,
    Subset,
    authorize,
    portable_digest,
)
from training.external_media import normalize
from training.records import MAX_RECORD_BYTES, canonical, decode, load, require, save

DATASET = "stage14.external-dataset"
GROUP = "stage14.external-group"
MEDIA = "stage14-external-media"
MAX_HISTORY = 16
MAX_SCREEN_IMAGES = 1024
MAX_TOTAL_INSPECTION_BYTES = 256 * 1024**2
QUALIFIED = "qualified_external"
FIXTURE = "authored_external_format_fixture"
RESEARCH_READ = DatasetPartition.DEVELOPMENT


@dataclass(frozen=True, slots=True)
class SourceApproval:
    data: bytes
    trusted_digest: str

    def verify(self, subset: Subset, manifest: bytes, operation: str) -> Approval:
        require(sha256(self.data).hexdigest() == self.trusted_digest, "external_untrusted_approval")
        value = decode(self.data, APPROVAL, Approval)
        authorize(subset, value, manifest, operation, date.today())
        return value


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


def acquire(service, token, scope, manifest: bytes, approval: SourceApproval, dest: Path, verify):
    _operator_scope(service, token, scope)
    subset = decode(manifest, MANIFEST, Subset)
    require(subset.scope == scope, "external_wrong_scope")
    grant = approval.verify(subset, manifest, "download")

    def preflight():
        _operator_scope(service, token, scope)
        approval.verify(subset, manifest, "download")
        _host_ready(grant, dest.parent, grant.download_bytes)
        verify()

    preflight()
    _acquire_approved(dest, subset, grant, preflight)
    preflight()


def _host_ready(grant: Approval, root: Path, additional: int) -> None:
    regular_directory(root)
    require(
        shutil.disk_usage(root).free >= grant.free_disk_reserve_bytes + additional,
        "external_free_disk",
    )
    require(host_memory()[1] >= 512 * 1024**2 + 4 * grant.extracted_bytes, "external_host_memory")


def _binding(archive, pin, version: Version, subset: Subset):
    require(
        subset.scope == archive.scope
        and version.profile in (QUALIFIED, FIXTURE)
        and archive.resolve(_key(version.profile, subset.dataset_id, subset.revision)) == pin
        and (version.approval is None) == (version.profile == FIXTURE),
        "external_registry_binding",
    )


def _normalized(subset: Subset, data: dict) -> tuple[dict, ...]:
    return tuple(
        normalize(
            subset.source,
            g,
            {a.role: data[a.delivery, a.member] for a in g.assets},
            fixture=subset.release == "fixture-v1",
        )
        for g in subset.groups
    )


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


def _read_existing(records, archive, pin):
    version = load(archive, pin, DATASET, Version)
    manifest = archive.get(version.source_manifest)
    subset = decode(manifest, MANIFEST, Subset)
    _binding(archive, pin, version, subset)
    if version.approval is not None:
        approval = SourceApproval(archive.get(version.approval), version.approval.sha256)
        approval.verify(subset, manifest, "qualify")
    require(len(version.groups) == len(subset.groups), "external_group_correspondence")
    restored = []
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
                media == archive.bound_artifact(MEDIA, f"{a.role}-{receipt.sha256}")
                and media.sha256 == receipt.sha256,
                "external_media_correspondence",
            )
            raw, mime = records.download(media.identifier)
            require(
                mime == "application/octet-stream" and len(raw) == receipt.size,
                "external_media_correspondence",
            )
            data[a.role] = raw
        normalized = normalize(subset.source, group, data, fixture=subset.release == "fixture-v1")
        require(portable_digest(normalized) == row.normalized_sha256, "external_normalized_digest")
        restored.append(normalized)
    return version, subset, tuple(restored)


def _groups_for_screening(subset: Subset, groups: tuple[dict, ...]) -> tuple[GroupedSample, ...]:
    return tuple(
        GroupedSample(
            f"{subset.source}:{subset.release}:{g['group_id']}:{index:02d}",
            f"{subset.source}:{g['group_id']}",
            signature["sha256"],
            signature["perceptual"],
            RESEARCH_READ,
            tuple(g["ancestors"]),
        )
        for g in groups
        for index, signature in enumerate(g["signatures"])
    )


def _report(records, archive, subset: Subset, profile: str, groups, history):
    require(len(history) == len(set(history)) <= MAX_HISTORY, "external_history_limit")
    current = _groups_for_screening(subset, groups)
    previous = []
    bytes_to_inspect = sum(f.size for f in subset.files().values())
    for pin in history:
        head = load(archive, pin, DATASET, Version)
        other = decode(archive.get(head.source_manifest), MANIFEST, Subset)
        require(head.profile == profile, "external_history_profile")
        bytes_to_inspect += sum(f.size for f in other.files().values())
        require(bytes_to_inspect <= MAX_TOTAL_INSPECTION_BYTES, "external_inspection_byte_limit")
        _, _, verified = _read_existing(records, archive, pin)
        previous.extend(_groups_for_screening(other, verified))
        require(len(current) + len(previous) <= MAX_SCREEN_IMAGES, "external_screening_image_limit")
    split = assign_groups(current, tuple(previous), 0, 25, count_history_matches=True)
    return {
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


def _parent(archive, subset, kind, history):
    if subset.parent is not None:
        expected = archive.resolve(_key(kind, subset.dataset_id, subset.revision - 1))
        require(subset.parent == expected and expected in history, "external_parent_mismatch")
        parent = load(archive, expected, DATASET, Version)
        previous = decode(archive.get(parent.source_manifest), MANIFEST, Subset)
        require(
            (previous.source, previous.release, previous.adapter, previous.custody)
            == (subset.source, subset.release, subset.adapter, subset.custody),
            "external_parent_source_mismatch",
        )


def _inspect(records, pin, profile):
    archive = ResearchReader(records)
    version, subset, groups = _read_existing(records, archive, pin)
    require(version.profile == profile and pin not in version.history, "external_registry_profile")
    _parent(archive, subset, profile, version.history)
    report = _report(records, archive, subset, profile, groups, version.history)
    require(portable_digest(report) == version.report_sha256, "external_restored_report_mismatch")
    return report | {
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


def inspect(service, token, scope, dataset_id, revision, *, fixture=False):
    profile = FIXTURE if fixture else QUALIFIED

    def read(records):
        archive = ResearchReader(records)
        pin = archive.resolve(_key(profile, dataset_id, revision))
        require(pin is not None, "external_dataset_not_found")
        return _inspect(records, pin, profile)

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
    subset = decode(manifest, MANIFEST, Subset)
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
        profile, seconds = QUALIFIED, grant.seconds
    verify()
    until = monotonic() + seconds
    try:
        payloads = read_deliveries(staging, subset, until)
        groups = _normalized(subset, payloads)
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
        report = _report(records, archive, subset, profile, groups, history)
        group_pins = []
        for group, normalized in zip(subset.groups, groups, strict=True):
            media = tuple(
                archive.publish(
                    MEDIA,
                    f"{asset.role}-{sha256(raw).hexdigest()}",
                    raw,
                    "evidence",
                    "application/octet-stream",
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
        _inspect(records, pin, profile)
        freshness()
        return asdict(pin)

    def replay(records, raw):
        _operator(records)
        pin = ArtifactRef(**raw)
        _inspect(records, pin, profile)
        freshness()
        return raw

    pin = service.write(token, scope, op, key, command, write, private=True, replay=replay)
    return service.read(
        token, scope, lambda records: _inspect(records, ArtifactRef(**pin), profile), private=True
    )


def qualify(service, token, scope, manifest, staging, runtime, verify, *, approval: SourceApproval):
    require(isinstance(approval, SourceApproval), "external_approval_required")
    return _qualify(service, token, scope, manifest, staging, runtime, verify, approval=approval)


def source_manifest(path: Path) -> bytes:
    regular_directory(path.parent)
    return _read_file(path, MAX_RECORD_BYTES)
