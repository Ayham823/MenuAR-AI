"""Nutrition5k-only checksum bootstrap and independently reviewed qualification."""

import base64
import os
import re
import shutil
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from hashlib import md5, sha256
from pathlib import Path
from time import monotonic
from urllib.request import ProxyHandler, Request, build_opener

from ai.contracts.core import ArtifactRef
from backend.external_acquire import CHUNK, _deadline, _NoRedirect, _one_header, regular_directory
from training.dataset_ingest import RuntimePins
from training.external_dataset import NATIVE_ITEM_BYTES, digest
from training.external_native import NativeSubset
from training.rdls import identifier
from training.records import canonical, decode, load, require, save

PLAN = "stage14.nutrition5k-quarantine-plan"
ACQUIRED = "stage14.nutrition5k-quarantine-acquisition"
REVIEW = "stage14.nutrition5k-quarantine-qualification"
ARCHIVED = "stage14.nutrition5k-bootstrap-archive"
BUCKET = "https://storage.googleapis.com/nutrition5k_dataset/"
RGBD = "nutrition5k_dataset/imagery/realsense_overhead/"
SCAN = re.compile(r"dish_[0-9]{10}")


def _utc(value):
    at = datetime.fromisoformat(value)
    require(
        at.tzinfo is not None and at.utcoffset() == UTC.utcoffset(at) and at.isoformat() == value,
        "external_bootstrap_timestamp",
    )
    return at


def _date(value):
    day = date.fromisoformat(value)
    require(day.isoformat() == value, "external_bootstrap_date")
    return day


def _checksum(value, length):
    raw = base64.b64decode(value, validate=True)
    require(
        len(raw) == length and base64.b64encode(raw).decode("ascii") == value,
        "external_bootstrap_publisher_checksum",
    )
    return raw


@dataclass(frozen=True, slots=True)
class PublisherObject:
    role: str
    generation: str
    size_bytes: int
    # Strong data endpoint ETag from HEAD. Catalogue-only JSON ETags cannot substitute.
    data_etag: str
    md5_base64: str | None
    crc32c_base64: str | None

    def __post_init__(self):
        require(
            self.role in ("rgb", "depth")
            and re.fullmatch(r"[0-9]{1,25}", self.generation)
            and 0 < self.size_bytes <= NATIVE_ITEM_BYTES
            and re.fullmatch(r'"[\x21\x23-\x7e]{1,120}"', self.data_etag)
            and '"' not in self.data_etag[1:-1]
            and (self.md5_base64 is not None or self.crc32c_base64 is not None),
            "external_bootstrap_object",
        )
        if self.md5_base64 is not None:
            _checksum(self.md5_base64, 16)
        if self.crc32c_base64 is not None:
            _checksum(self.crc32c_base64, 4)

    def key(self, scan):
        leaf = "rgb.png" if self.role == "rgb" else "depth_raw.png"
        return f"{RGBD}{scan}/{leaf}"

    def url(self, scan):
        return f"{BUCKET}{self.key(scan)}?generation={self.generation}"


@dataclass(frozen=True, slots=True)
class Plate:
    plate_id: str
    scan_id: str
    upstream_split: str
    metadata_row_sha256: str
    objects: tuple[PublisherObject, ...]

    def __post_init__(self):
        identifier(self.plate_id)
        digest(self.metadata_row_sha256)
        require(
            SCAN.fullmatch(self.scan_id)
            and self.upstream_split == "publisher_train"
            and tuple(o.role for o in self.objects) == ("depth", "rgb"),
            "external_bootstrap_plate_shape",
        )


@dataclass(frozen=True, slots=True)
class Plan:
    scope: str
    custody: str
    acquirer: str
    release: str
    rights_receipt_sha256: str
    plate_mapping_sha256: str
    training_split_sha256: str
    host_receipt_sha256: str
    expires_on: str
    maximum_bytes: int
    maximum_seconds: int
    purpose: str
    plates: tuple[Plate, ...]

    def __post_init__(self):
        for identity in (self.scope, self.custody, self.acquirer):
            identifier(identity)
        for pin in (
            self.rights_receipt_sha256,
            self.plate_mapping_sha256,
            self.training_split_sha256,
            self.host_receipt_sha256,
        ):
            digest(pin)
        _date(self.expires_on)
        plates = tuple(p.plate_id for p in self.plates)
        require(
            self.purpose == "nutrition5k_quarantine_sha256_only"
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,95}", self.release)
            and self.release not in ("documentation-pinned", "payload-unresolved", "fixture-v1")
            and 10 <= len(plates) <= 20
            and plates == tuple(sorted(set(plates)))
            and len({p.scan_id for p in self.plates}) == len(plates)
            and sum(o.size_bytes for p in self.plates for o in p.objects)
            <= self.maximum_bytes
            <= 5_000_000_000
            and 1 <= self.maximum_seconds <= 1800,
            "external_bootstrap_plan",
        )


@dataclass(frozen=True, slots=True)
class AcquiredObject:
    scan_id: str
    role: str
    generation: str
    bytes: int
    data_etag: str
    publisher_md5_base64: str | None
    publisher_crc32c_base64: str | None
    local_sha256: str

    def __post_init__(self):
        digest(self.local_sha256)


@dataclass(frozen=True, slots=True)
class Acquisition:
    plan_sha256: str
    acquired_at_utc: str
    runtime: RuntimePins
    objects: tuple[AcquiredObject, ...]


@dataclass(frozen=True, slots=True)
class Qualification:
    acquisition_sha256: str
    manifest_sha256: str
    source_approval_sha256: str
    reviewed_at_utc: str
    reviewer: str
    decision: str


@dataclass(frozen=True, slots=True)
class BootstrapArchive:
    version: ArtifactRef
    plan: ArtifactRef
    acquired: ArtifactRef
    review: ArtifactRef
    configured_review_sha256: str


def _key(version):
    return f"stage14-bootstrap-{version.identifier}"


@dataclass(frozen=True, slots=True)
class BootstrapEvidence:
    plan: bytes
    acquired: bytes
    review: bytes
    trusted_review_sha256: str

    def verify(self, subset, manifest, approval_sha):
        plan = decode(self.plan, PLAN, Plan)
        acquired = decode(self.acquired, ACQUIRED, Acquisition)
        review = decode(self.review, REVIEW, Qualification)
        require(
            isinstance(subset, NativeSubset) and subset.source == "nutrition5k",
            "external_bootstrap_native_profile_required",
        )
        identifier(review.reviewer)
        at = _utc(acquired.acquired_at_utc)
        reviewed = _utc(review.reviewed_at_utc)
        require(
            sha256(self.review).hexdigest() == self.trusted_review_sha256
            and acquired.plan_sha256 == sha256(self.plan).hexdigest()
            and review.acquisition_sha256 == sha256(self.acquired).hexdigest()
            and review.manifest_sha256 == sha256(manifest).hexdigest()
            and review.source_approval_sha256 == approval_sha
            and (plan.scope, plan.custody, plan.release)
            == (subset.scope, subset.custody, subset.release)
            and review.reviewer != plan.acquirer
            and review.decision == "approved_verified_quarantine_bytes_for_intake"
            and at <= reviewed <= datetime.now(UTC)
            and at.date() <= _date(plan.expires_on),
            "external_bootstrap_receipt_chain",
        )
        expected = tuple(
            (
                p.scan_id,
                o.role,
                o.generation,
                o.size_bytes,
                o.data_etag,
                o.md5_base64,
                o.crc32c_base64,
            )
            for p in plan.plates
            for o in p.objects
        )
        require(
            expected
            == tuple(
                (
                    x.scan_id,
                    x.role,
                    x.generation,
                    x.bytes,
                    x.data_etag,
                    x.publisher_md5_base64,
                    x.publisher_crc32c_base64,
                )
                for x in acquired.objects
            ),
            "external_bootstrap_publisher_correspondence",
        )
        known = {(x.scan_id, x.role): x for x in acquired.objects}
        files = subset.files()
        require(len(plan.plates) == len(subset.groups), "external_bootstrap_plate_correspondence")
        for plate, group in zip(plan.plates, subset.groups, strict=True):
            require(
                (plate.plate_id, plate.upstream_split) == (group.group_id, group.upstream_split)
                and len(group.captures) == 1
                and not group.geometry,
                "external_bootstrap_plate_correspondence",
            )
            capture = group.captures[0]
            meta = files[capture.metadata.delivery, capture.metadata.member]
            require(
                capture.source_item_id == plate.scan_id
                and len(capture.views) == 1
                and not capture.streams
                and meta.sha256 == plate.metadata_row_sha256,
                "external_bootstrap_metadata_correspondence",
            )
            assets = capture.views[0].assets
            require(
                {a.role for a in assets} == {"rgb", "depth"}, "external_bootstrap_scope_rgbd_only"
            )
            for asset in assets:
                file = files[asset.delivery, asset.member]
                observed = known[plate.scan_id, asset.role]
                require(
                    (file.size, file.sha256) == (observed.bytes, observed.local_sha256),
                    "external_bootstrap_local_digest_correspondence",
                )

    def archive(self, archive, version):
        value = BootstrapArchive(
            version,
            archive.put(self.plan),
            archive.put(self.acquired),
            archive.put(self.review),
            self.trusted_review_sha256,
        )
        save(archive, ARCHIVED, value, binding=_key(version))


def archived_bootstrap(archive, version):
    pin = archive.resolve(_key(version))
    require(pin is not None, "external_bootstrap_qualification_required")
    row = load(archive, pin, ARCHIVED, BootstrapArchive)
    require(
        row.version == version and row.review.sha256 == row.configured_review_sha256,
        "external_bootstrap_archive_correspondence",
    )
    return BootstrapEvidence(
        archive.get(row.plan),
        archive.get(row.acquired),
        archive.get(row.review),
        row.configured_review_sha256,
    )


def _table_entry(value):
    for _ in range(8):
        value = (value >> 1) ^ (0x82F63B78 if value & 1 else 0)
    return value


_TABLE = tuple(_table_entry(i) for i in range(256))


def _crc32c(data, state=0xFFFFFFFF):
    for value in data:
        state = (state >> 8) ^ _TABLE[(state ^ value) & 255]
    return state


def _transfer(root, scan, obj, opener, deadline):
    url = obj.url(scan)
    request = Request(url, headers={"If-Match": obj.data_etag, "Accept-Encoding": "identity"})
    digest = sha256()
    publisher_md5 = md5(usedforsecurity=False)
    crc, total = 0xFFFFFFFF, 0
    with opener.open(request, timeout=min(_deadline(deadline), 10)) as response:
        require(
            response.geturl() == url
            and response.status == 200
            and _one_header(response, "ETag") == obj.data_etag
            and _one_header(response, "x-goog-generation") == obj.generation
            and _one_header(response, "Content-Length") == str(obj.size_bytes)
            and _one_header(response, "Content-Encoding") in (None, "identity")
            and _one_header(response, "Transfer-Encoding") is None,
            "external_bootstrap_publisher_response",
        )
        with (root / f"{scan}-{obj.role}.quarantine").open("xb") as f:
            while total < obj.size_bytes:
                _deadline(deadline)
                block = response.read1(min(CHUNK, obj.size_bytes - total))
                require(
                    block and len(block) <= obj.size_bytes - total, "external_bootstrap_interrupted"
                )
                require(
                    shutil.disk_usage(root).free >= 1024**3 + len(block),
                    "external_bootstrap_free_disk",
                )
                f.write(block)
                total += len(block)
                digest.update(block)
                if obj.md5_base64 is not None:
                    publisher_md5.update(block)
                if obj.crc32c_base64 is not None:
                    crc = _crc32c(block, crc)
            f.flush()
            os.fsync(f.fileno())
    md5_ok = obj.md5_base64 is None or publisher_md5.digest() == _checksum(obj.md5_base64, 16)
    crc_ok = obj.crc32c_base64 is None or (crc ^ 0xFFFFFFFF).to_bytes(4, "big") == _checksum(
        obj.crc32c_base64, 4
    )
    require(md5_ok and crc_ok, "external_bootstrap_publisher_integrity")
    return AcquiredObject(
        scan,
        obj.role,
        obj.generation,
        total,
        obj.data_etag,
        obj.md5_base64,
        obj.crc32c_base64,
        digest.hexdigest(),
    )


def bootstrap(service, token, scope, data: bytes, trusted_sha: str, root: Path, runtime, verify):
    """Run the separately authorized acquisition into a fresh non-registry quarantine."""
    from backend.blender_runtime import host_memory
    from backend.dataset_pipeline import _operator

    def authorize(records):
        _operator(records)
        require(
            records.identity == plan.acquirer and records.scope == plan.scope,
            "external_bootstrap_acquirer_scope",
        )

    require(sha256(data).hexdigest() == trusted_sha, "external_untrusted_bootstrap_plan")
    plan = decode(data, PLAN, Plan)
    deadline = monotonic() + plan.maximum_seconds

    def check():
        service.read(token, scope, authorize, private=True)
        require(datetime.now(UTC).date() <= _date(plan.expires_on), "external_bootstrap_expired")
        _deadline(deadline)
        verify()

    check()
    regular_directory(root.parent)
    require(
        shutil.disk_usage(root.parent).free >= 1024**3 + plan.maximum_bytes,
        "external_bootstrap_free_disk",
    )
    require(host_memory()[1] >= 1024**3, "external_bootstrap_host_memory")
    root.mkdir()
    with (root / "approved-plan.json").open("xb") as f:
        f.write(data)
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    rows = []
    for plate in plan.plates:
        for obj in plate.objects:
            check()
            rows.append(_transfer(root, plate.scan_id, obj, opener, deadline))
    check()
    receipt = Acquisition(
        trusted_sha, datetime.now(UTC).replace(microsecond=0).isoformat(), runtime, tuple(rows)
    )
    with (root / "acquisition.json").open("xb") as f:
        f.write(canonical({"schema": ACQUIRED, "version": 1, "payload": asdict(receipt)}))
    return receipt
