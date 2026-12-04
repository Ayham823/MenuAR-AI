"""Local fixture source contracts and the metadata-only external source catalog."""

import re
from dataclasses import dataclass
from typing import Protocol

from ai.contracts.capture import ImageGrid, MaskRef
from ai.contracts.core import ArtifactRef
from ai.contracts.evidence import DatasetPartition
from ai.contracts.spatial import CameraPose, DepthRef, PinholeIntrinsics
from training.dataset_media import MAX_MEDIA_BYTES, MediaReview, Quality
from training.rdls import Origin, Rights, identifier
from training.records import finite, require

MAX_SAMPLES = 16
MAX_REVISION = 8
INPUT_SCHEMA = "stage14.fixture_input"
DATASET_SCHEMA = "stage14.dataset"
SAMPLE_SCHEMA = "stage14.sample"
CAMERA_SCHEMA = "stage14.fixture_camera"
SHA256 = re.compile(r"[a-f0-9]{64}")
GIT_REVISION = re.compile(r"[a-f0-9]{40}")
SOURCE_RECEIPTS = "docs/05-datasets/stage-13/SOURCE-RECEIPTS.md"


@dataclass(frozen=True, slots=True)
class SourceProfile:
    source_id: str
    version: str
    origin: Origin
    rights: Rights
    receipt: str


BLENDER_SOURCE = SourceProfile(
    "menuar-blender",
    "blender-geometry-v1",
    Origin.SYNTHETIC,
    Rights.APPROVED,
    "project_authored_geometric_development",
)

SOURCES = (
    SourceProfile(
        "menuar-authored", "pnm-planes-v1", Origin.SYNTHETIC, Rights.APPROVED, "fixture_recipe"
    ),
    BLENDER_SOURCE,
    SourceProfile(
        "nutrition5k", "documentation-pinned", Origin.EXTERNAL, Rights.UNKNOWN, SOURCE_RECEIPTS
    ),
    SourceProfile(
        "foodkit",
        "10.6084/m9.figshare.31158847.v1",
        Origin.EXTERNAL,
        Rights.UNKNOWN,
        SOURCE_RECEIPTS,
    ),
    SourceProfile(
        "metafood3d", "payload-unresolved", Origin.EXTERNAL, Rights.UNKNOWN, SOURCE_RECEIPTS
    ),
    SourceProfile(
        "benchseg", "payload-unresolved", Origin.EXTERNAL, Rights.UNKNOWN, SOURCE_RECEIPTS
    ),
    SourceProfile(
        "simplefood45",
        "5e588dadf8e91b65db96804faa843a5517c2acbf",
        Origin.EXTERNAL,
        Rights.UNKNOWN,
        SOURCE_RECEIPTS,
    ),
    SourceProfile(
        "foodseg103-154", "payload-unresolved", Origin.EXTERNAL, Rights.UNKNOWN, SOURCE_RECEIPTS
    ),
)
_SOURCE_BY_ID = {source.source_id: source for source in SOURCES}


def source_profile(source_id: str, version: str) -> SourceProfile:
    source = _SOURCE_BY_ID.get(source_id)
    require(source is not None, "unknown_dataset_source")
    require(source.rights is Rights.APPROVED, "dataset_permissions_pending")
    require(source.version == version, "unsupported_source_version")
    return source


@dataclass(frozen=True, slots=True)
class FilePin:
    sha256: str
    size_bytes: int

    def __post_init__(self) -> None:
        require(
            SHA256.fullmatch(self.sha256) is not None
            and type(self.size_bytes) is int
            and 0 < self.size_bytes <= MAX_MEDIA_BYTES,
            "invalid_fixture_file_pin",
        )


@dataclass(frozen=True, slots=True)
class Calibration:
    grid: ImageGrid
    fx_px: float
    fy_px: float
    cx_px: float
    cy_px: float
    pose: CameraPose

    def __post_init__(self) -> None:
        require(
            all(finite(x) for x in (self.fx_px, self.fy_px, self.cx_px, self.cy_px))
            and 0 < self.fx_px
            and 0 < self.fy_px
            and 0 <= self.cx_px < self.grid.width_px
            and 0 <= self.cy_px < self.grid.height_px,
            "invalid_fixture_intrinsics",
        )

    def intrinsics(self, pin: ArtifactRef) -> PinholeIntrinsics:
        return PinholeIntrinsics(self.grid, self.fx_px, self.fy_px, self.cx_px, self.cy_px, pin)


@dataclass(frozen=True, slots=True)
class SampleInput:
    sample_id: str
    family: str
    calibration: Calibration
    rgb: FilePin
    mask: FilePin
    depth: FilePin
    validity: FilePin
    authored_width_m: float

    def __post_init__(self) -> None:
        identifier(self.sample_id)
        identifier(self.family)
        require(
            finite(self.authored_width_m) and self.authored_width_m > 0, "invalid_authored_length"
        )

    def files(self) -> tuple[FilePin, ...]:
        return self.rgb, self.mask, self.depth, self.validity


@dataclass(frozen=True, slots=True)
class Batch:
    scope: str
    dataset_id: str
    source_id: str
    source_version: str
    revision: int
    parent: ArtifactRef | None
    seed: int
    validation_percent: int
    samples: tuple[SampleInput, ...]

    def __post_init__(self) -> None:
        for value in (self.scope, self.dataset_id, self.source_id):
            identifier(value)
        require(0 < len(self.source_version) <= 80, "fixture_source_version_length")
        require(len(self.dataset_id) <= 60, "fixture_dataset_id_length")
        require(
            type(self.revision) is int and 1 <= self.revision <= MAX_REVISION, "fixture_revision"
        )
        require((self.parent is None) == (self.revision == 1), "fixture_parent_required")
        require(type(self.seed) is int and 0 <= self.seed < 2**32, "fixture_seed")
        require(
            type(self.validation_percent) is int and 1 <= self.validation_percent <= 99,
            "fixture_split_percent",
        )
        ids = tuple(row.sample_id for row in self.samples)
        require(
            1 <= len(ids) <= MAX_SAMPLES and ids == tuple(sorted(set(ids))), "fixture_sample_ids"
        )


class SourceAdapter(Protocol):
    """A local source declares its profile and verifies normalized descriptors and bytes."""

    @property
    def profile(self) -> SourceProfile: ...

    def prepare(self, batch: Batch, payloads: dict[str, bytes]) -> tuple[MediaReview, ...]: ...


@dataclass(frozen=True, slots=True)
class RuntimePins:
    code_revision: str
    cpu_lock_sha256: str
    browser_lock_sha256: str

    def __post_init__(self) -> None:
        require(
            GIT_REVISION.fullmatch(self.code_revision) is not None
            and all(
                SHA256.fullmatch(x) is not None
                for x in (self.cpu_lock_sha256, self.browser_lock_sha256)
            ),
            "invalid_fixture_runtime_pins",
        )


@dataclass(frozen=True, slots=True)
class Sample:
    sample_id: str
    family: str
    rgb: ArtifactRef
    foreground: MaskRef
    depth: DepthRef
    intrinsics: PinholeIntrinsics
    pose: CameraPose
    quality: Quality
    perceptual_hash: str
    authored_width_m: float
    observable_width_m: float | None
    foreground_box: tuple[int, int, int, int] | None


@dataclass(frozen=True, slots=True)
class DatasetEntry:
    sample_id: str
    family: str
    partition: DatasetPartition
    normalized: ArtifactRef
    rgb_sha256: str
    perceptual_hash: str

    def __post_init__(self) -> None:
        identifier(self.sample_id)
        identifier(self.family)
        require(
            self.partition
            in (DatasetPartition.TRAIN, DatasetPartition.VALIDATION, DatasetPartition.DEVELOPMENT),
            "partition_forbidden",
        )
        require(
            SHA256.fullmatch(self.rgb_sha256) is not None
            and re.fullmatch(r"[a-f0-9]{16}", self.perceptual_hash) is not None,
            "invalid_fixture_signature",
        )


@dataclass(frozen=True, slots=True)
class Statistics:
    samples: int
    source_families: int
    split_components: int
    train_samples: int
    validation_samples: int
    exact_pairs: int
    near_pairs: int
    payload_bytes: int
    pixels: int
    foreground_pixels: int
    valid_depth_pixels: int
    clipped_pixels: int
    flagged_samples: int
    low_contrast_samples: int
    clipped_luma_samples: int
    empty_foreground_samples: int


@dataclass(frozen=True, slots=True)
class DatasetVersion:
    scope: str
    dataset_id: str
    revision: int
    parent: ArtifactRef | None
    input_sha256: str
    portable_content_sha256: str
    source: SourceProfile
    seed: int
    validation_percent: int
    duplicate_profile: str
    runtime: RuntimePins
    entries: tuple[DatasetEntry, ...]
    statistics: Statistics
    rdls_manifest: ArtifactRef | None

    def __post_init__(self) -> None:
        identifier(self.scope)
        identifier(self.dataset_id)
        ids = tuple(row.sample_id for row in self.entries)
        require(
            1 <= self.revision <= MAX_REVISION
            and (self.parent is None) == (self.revision == 1)
            and 1 <= len(ids) <= MAX_SAMPLES
            and ids == tuple(sorted(set(ids))),
            "invalid_fixture_manifest",
        )
