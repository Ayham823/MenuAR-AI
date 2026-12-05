"""Versioned receipt and subset contracts for Stage 14 external qualification."""

import re
from dataclasses import dataclass
from datetime import date
from hashlib import sha256
from urllib.parse import urlsplit

from ai.contracts.core import ArtifactRef
from training.dataset_ingest import SHA256, SOURCES
from training.rdls import identifier
from training.records import canonical, require

MANIFEST = "stage14.external-source"
APPROVAL = "stage14.external-approval"
MAX_DOWNLOAD_BYTES = 5_000_000_000
MAX_ITEM_BYTES = 1024**2
MAX_SUBSET_BYTES = 64 * MAX_ITEM_BYTES
NATIVE_ITEM_BYTES = 8 * MAX_ITEM_BYTES
NATIVE_SUBSET_BYTES = 256 * MAX_ITEM_BYTES
MAX_ENTRIES = 128
SAFE_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")
RELEASE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,95}")
RESERVED = re.compile(r"(?i:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])")
ASSET_ROLES = frozenset(
    (
        "rgb",
        "depth",
        "mask",
        "camera",
        "metadata",
        "video",
        "mesh",
        "points",
        "jpeg",
        "mp4",
        "decoded-receipt",
    )
)
SOURCE_LIMITS = {"nutrition5k": (10, 20), "foodkit": (4, 6)}
SOURCE_HOSTS = {
    "nutrition5k": ("storage.googleapis.com",),
    "foodkit": ("figshare.com", "api.figshare.com", "ndownloader.figshare.com"),
}
ADAPTERS = {
    "nutrition5k": "nutrition5k-selected-v1",
    "foodkit": "foodkit-subset-mapping-v1",
}


def path_parts(value: str) -> tuple[str, ...]:
    parts = tuple(value.split("/"))
    require(
        len(parts) <= 6
        and len(value) <= 240
        and all(
            SAFE_COMPONENT.fullmatch(part)
            and not part.endswith(".")
            and not RESERVED.fullmatch(part.split(".")[0])
            for part in parts
        ),
        "external_unsafe_path",
    )
    return parts


def digest(value: str) -> None:
    require(SHA256.fullmatch(value) is not None, "external_digest")


@dataclass(frozen=True, slots=True)
class File:
    name: str
    size: int
    sha256: str

    def __post_init__(self):
        path_parts(self.name)
        digest(self.sha256)
        require(0 < self.size <= MAX_DOWNLOAD_BYTES, "external_file_size")


@dataclass(frozen=True, slots=True)
class Delivery:
    file: File
    url: str | None
    strong_etag: str | None
    members: tuple[File, ...]

    def __post_init__(self):
        require(len(path_parts(self.file.name)) == 1, "external_delivery_name")
        if self.url is not None:
            url = urlsplit(self.url)
            require(
                url.scheme == "https"
                and url.hostname
                and url.hostname == url.netloc
                and not url.fragment
                and url.path.startswith("/")
                and len(self.url) <= 600
                and all(33 <= ord(c) < 127 for c in self.url),
                "external_https_url",
            )
            require(
                self.strong_etag is not None
                and re.fullmatch(r'"[\x21\x23-\x7e]{1,120}"', self.strong_etag) is not None
                and '"' not in self.strong_etag[1:-1],
                "external_strong_etag",
            )
        else:
            require(self.strong_etag is None, "external_etag_without_url")
        names = [m.name.casefold() for m in self.members]
        require(
            len(names) == len(set(names))
            and len(names) <= MAX_ENTRIES
            and not any(
                "/".join(p.split("/")[:i]) in names
                for p in names
                for i in range(1, p.count("/") + 1)
            ),
            "external_member_collision",
        )


@dataclass(frozen=True, slots=True)
class Asset:
    role: str
    delivery: str
    member: str | None

    def __post_init__(self):
        require(self.role in ASSET_ROLES, "external_asset_role")
        path_parts(self.delivery)
        if self.member is not None:
            path_parts(self.member)


@dataclass(frozen=True, slots=True)
class Group:
    group_id: str
    # Reviewed stable ancestry, including incremental captures, mirrors and derivatives.
    ancestors: tuple[str, ...]
    assets: tuple[Asset, ...]

    def __post_init__(self):
        identifier(self.group_id)
        roles = [a.role for a in self.assets]
        require(
            len(set(roles)) == len(roles)
            and not {"jpeg", "mp4", "decoded-receipt"}.intersection(roles)
            and "metadata" in roles
            and {"rgb", "video"}.intersection(roles)
            and (not {"mask", "depth", "camera"}.intersection(roles) or "rgb" in roles),
            "external_group_roles",
        )
        require(
            1 <= len(self.ancestors) <= 12
            and tuple(sorted(set(self.ancestors))) == self.ancestors
            and all(RELEASE.fullmatch(a) and ":" in a for a in self.ancestors),
            "external_group_ancestry",
        )


@dataclass(frozen=True, slots=True)
class Subset:
    profiles = ADAPTERS
    item_limit = MAX_ITEM_BYTES
    subset_limit = MAX_SUBSET_BYTES

    scope: str
    dataset_id: str
    revision: int
    parent: ArtifactRef | None
    source: str
    release: str
    adapter: str
    custody: str
    deliveries: tuple[Delivery, ...]
    groups: tuple[Group, ...]

    def __post_init__(self):
        for value in (self.scope, self.dataset_id, self.custody):
            identifier(value)
        require(len(self.dataset_id) <= 60, "external_dataset_id")
        require(
            1 <= self.revision <= 8 and (self.parent is None) == (self.revision == 1),
            "external_revision_parent",
        )
        require(
            self.profiles.get(self.source) == self.adapter and RELEASE.fullmatch(self.release),
            "external_adapter_unavailable",
        )
        ids = [g.group_id for g in self.groups]
        require(1 <= len(ids) <= 20 and ids == sorted(set(ids)), "external_group_set")
        names = [d.file.name.casefold() for d in self.deliveries]
        require(
            1 <= len(names) <= MAX_ENTRIES and len(names) == len(set(names)),
            "external_delivery_collision",
        )
        require(
            sum(d.file.size for d in self.deliveries) <= MAX_DOWNLOAD_BYTES,
            "external_subset_download_limit",
        )
        files = self.files()
        links = [(a.delivery, a.member) for g in self.groups for a in g.assets]
        require(
            len(files) <= MAX_ENTRIES
            and set(links) == files.keys()
            and len(set(links)) == len(links)
            and all(f.size <= self.item_limit for f in files.values())
            and sum(f.size for f in files.values()) <= self.subset_limit,
            "external_exact_asset_set",
        )
        for delivery in self.deliveries:
            if delivery.url:
                url = urlsplit(delivery.url)
                require(
                    url.hostname in SOURCE_HOSTS[self.source],
                    "external_source_host",
                )
                if self.source == "foodkit":
                    require(not url.query, "external_unsigned_foodkit_locator")
                if self.source == "nutrition5k":
                    require(
                        url.path.startswith("/nutrition5k_dataset/")
                        and re.fullmatch(r"generation=[0-9]{1,25}", url.query) is not None,
                        "external_cloud_generation",
                    )

    def files(self) -> dict[tuple[str, str | None], File]:
        files = {}
        for d in self.deliveries:
            if d.members:
                files.update({(d.file.name, m.name): m for m in d.members})
            else:
                files[d.file.name, None] = d.file
        return files


@dataclass(frozen=True, slots=True)
class Approval:
    scope: str
    source: str
    release: str
    custody: str
    manifest_sha256: str
    rights_receipt_sha256: str
    lineage_review_sha256: str
    host_qualification_sha256: str
    operations: tuple[str, ...]
    expires_on: str
    download_bytes: int
    extracted_bytes: int
    files: int
    seconds: int
    free_disk_reserve_bytes: int

    def __post_init__(self):
        for value in (
            self.manifest_sha256,
            self.rights_receipt_sha256,
            self.lineage_review_sha256,
            self.host_qualification_sha256,
        ):
            digest(value)
        require(
            self.operations == ("qualify",) or self.operations == ("download", "qualify"),
            "external_approval_purpose",
        )
        require(
            0 < self.download_bytes <= MAX_DOWNLOAD_BYTES
            and 0 < self.extracted_bytes <= NATIVE_SUBSET_BYTES
            and 0 < self.files <= MAX_ENTRIES
            and 0 < self.seconds <= 3600
            and self.free_disk_reserve_bytes >= 2**30,
            "external_approval_budget",
        )
        require(
            date.fromisoformat(self.expires_on).isoformat() == self.expires_on,
            "external_expiry_format",
        )


def authorize(
    subset: Subset,
    approval: Approval,
    manifest: bytes,
    operation: str,
    today: date,
    *,
    test_only: bool = False,
):
    require(
        (approval.scope, approval.source, approval.release, approval.custody)
        == (subset.scope, subset.source, subset.release, subset.custody)
        and approval.manifest_sha256 == sha256(manifest).hexdigest()
        and operation in approval.operations
        and today <= date.fromisoformat(approval.expires_on),
        "external_approval_mismatch",
    )
    lower, upper = SOURCE_LIMITS[subset.source]
    catalog = next(s for s in SOURCES if s.source_id == subset.source)
    require(
        (test_only and subset.release == "authored-authority-v1")
        or (
            not test_only
            and lower <= len(subset.groups) <= upper
            and (subset.source != "foodkit" or subset.release == catalog.version)
            and subset.release
            not in (
                "documentation-pinned",
                "payload-unresolved",
                "fixture-v1",
                "authored-authority-v1",
            )
        ),
        "external_release_or_group_count",
    )
    if operation == "download":
        require(any(d.url for d in subset.deliveries), "external_missing_locator")
    files = subset.files()
    require(
        max(len(files), len(subset.deliveries)) <= approval.files
        and sum(d.file.size for d in subset.deliveries) <= approval.download_bytes
        and sum(f.size for f in files.values()) <= approval.extracted_bytes,
        "external_approved_budget",
    )


def stable_ancestor(source: str, group: str) -> str:
    return f"{source}:{group}"


def portable_digest(record: dict) -> str:
    return sha256(canonical(record)).hexdigest()
