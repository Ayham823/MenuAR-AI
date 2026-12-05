"""Version 2 physical groups, capture sessions, aligned views and decoder lineage."""

from dataclasses import dataclass
from hashlib import sha256

from training.external_dataset import (
    MANIFEST,
    NATIVE_ITEM_BYTES,
    NATIVE_SUBSET_BYTES,
    Asset,
    Group,
    Subset,
    digest,
    stable_ancestor,
)
from training.external_media import normalize
from training.rdls import identifier
from training.records import ResearchError, decode, require

CONVERSION = "stage14.native-conversion"
NATIVE_ADAPTERS = {"nutrition5k": "nutrition5k-native-v2", "foodkit": "foodkit-native-v2"}
MAX_FRAMES = 16


def _roles(assets):
    result = {asset.role for asset in assets}
    require(len(result) == len(assets), "external_native_duplicate_role")
    return result


@dataclass(frozen=True, slots=True)
class FramePin:
    pts_us: int
    rgb_sha256: str

    def __post_init__(self):
        digest(self.rgb_sha256)
        require(0 <= self.pts_us <= 86_400_000_000, "external_native_timestamp")


@dataclass(frozen=True, slots=True)
class Conversion:
    original_sha256: str
    tool_policy_sha256: str
    ffmpeg_sha256: str
    ffprobe_sha256: str
    version: str
    profile: str
    width: int
    height: int
    orientation: int
    color: str
    frames: tuple[FramePin, ...]

    def __post_init__(self):
        for value in (
            self.original_sha256,
            self.tool_policy_sha256,
            self.ffmpeg_sha256,
            self.ffprobe_sha256,
        ):
            digest(value)
        require(
            self.profile in ("jpeg-rgb8-v1", "mp4-h264-rgb8-v1")
            and 9 <= self.width <= 1920
            and 8 <= self.height <= 1920
            and 0 < self.orientation <= 8
            and self.color in ("bt601-full", "bt601-limited", "bt709-full", "bt709-limited")
            and 0 < len(self.version) <= 96,
            "external_native_conversion_profile",
        )
        times = tuple(frame.pts_us for frame in self.frames)
        require(
            1 <= len(times) <= MAX_FRAMES
            and times == tuple(sorted(set(times)))
            and (self.profile != "jpeg-rgb8-v1" or times == (0,)),
            "external_native_frame_order",
        )


@dataclass(frozen=True, slots=True)
class View:
    view_id: str
    timestamp_us: int
    paired_rgb_sha256: str
    assets: tuple[Asset, ...]
    stream_id: str | None
    source_pts_us: int | None

    def __post_init__(self):
        identifier(self.view_id)
        digest(self.paired_rgb_sha256)
        roles = _roles(self.assets)
        require(
            "rgb" in roles
            and roles <= {"rgb", "depth", "mask", "camera", "jpeg", "decoded-receipt"}
            and ("jpeg" in roles) == ("decoded-receipt" in roles),
            "external_native_view_roles",
        )
        require(0 <= self.timestamp_us <= 86_400_000_000, "external_native_timestamp")
        require(
            (self.stream_id is None) == (self.source_pts_us is None)
            and (self.stream_id is None or ("jpeg" not in roles and self.source_pts_us >= 0)),
            "external_native_stream_reference",
        )


@dataclass(frozen=True, slots=True)
class Stream:
    stream_id: str
    assets: tuple[Asset, ...]

    def __post_init__(self):
        identifier(self.stream_id)
        require(
            _roles(self.assets) in ({"video"}, {"mp4", "decoded-receipt"}),
            "external_native_stream_roles",
        )


@dataclass(frozen=True, slots=True)
class Capture:
    capture_id: str
    source_item_id: str
    metadata: Asset
    views: tuple[View, ...]
    streams: tuple[Stream, ...]

    def __post_init__(self):
        identifier(self.capture_id)
        identifier(self.source_item_id)
        views = tuple(view.view_id for view in self.views)
        streams = tuple(stream.stream_id for stream in self.streams)
        require(
            self.metadata.role == "metadata"
            and 1 <= len(views) <= MAX_FRAMES
            and views == tuple(sorted(set(views)))
            and len(streams) <= 4
            and streams == tuple(sorted(set(streams))),
            "external_native_session_shape",
        )
        require(
            all(view.stream_id is None or view.stream_id in streams for view in self.views)
            and len({(v.stream_id, v.source_pts_us) for v in self.views if v.stream_id})
            == sum(bool(v.stream_id) for v in self.views),
            "external_native_stream_reference",
        )

    @property
    def assets(self):
        return (
            self.metadata,
            *(asset for row in (*self.views, *self.streams) for asset in row.assets),
        )


@dataclass(frozen=True, slots=True)
class PhysicalGroup:
    group_id: str
    ancestors: tuple[str, ...]
    upstream_split: str
    captures: tuple[Capture, ...]
    geometry: tuple[Asset, ...]

    def __post_init__(self):
        ids = tuple(c.capture_id for c in self.captures)
        require(
            1 <= len(ids) <= 4
            and ids == tuple(sorted(set(ids)))
            and _roles(self.geometry) <= {"mesh", "points"}
            and self.upstream_split
            in ("publisher_train", "publisher_validation", "publisher_test", "unspecified"),
            "external_native_physical_group",
        )
        # Reuse the V1 identifier and ancestry validation without flattening independent views.
        capture = self.captures[0]
        image = next(a for a in capture.views[0].assets if a.role == "rgb")
        Group(self.group_id, self.ancestors, (capture.metadata, image))

    @property
    def assets(self):
        return (*self.geometry, *(asset for capture in self.captures for asset in capture.assets))


@dataclass(frozen=True, slots=True)
class DecoderIdentity:
    ffmpeg_sha256: str
    ffprobe_sha256: str
    version: str

    def __post_init__(self):
        digest(self.ffmpeg_sha256)
        digest(self.ffprobe_sha256)
        require(0 < len(self.version) <= 96, "external_native_decoder_version")


@dataclass(frozen=True, slots=True)
class NativeSubset(Subset):
    profiles = NATIVE_ADAPTERS
    item_limit = NATIVE_ITEM_BYTES
    subset_limit = NATIVE_SUBSET_BYTES

    groups: tuple[PhysicalGroup, ...]
    decoder_policy_sha256: str | None
    decoder: DecoderIdentity | None

    def __post_init__(self):
        Subset.__post_init__(self)
        native = any(a.role in ("jpeg", "mp4") for g in self.groups for a in g.assets)
        require(
            native == (self.decoder_policy_sha256 is not None) == (self.decoder is not None),
            "external_native_decoder_policy",
        )
        if self.decoder_policy_sha256 is not None:
            digest(self.decoder_policy_sha256)
        for group in self.groups:
            require(
                all(
                    stable_ancestor(self.source, c.source_item_id) in group.ancestors
                    for c in group.captures
                ),
                "external_native_capture_ancestry",
            )


def decode_manifest(raw: bytes) -> Subset | NativeSubset:
    try:
        return decode(raw, MANIFEST, Subset)
    except ResearchError as error:
        if str(error) != "incompatible_research_record":
            raise
    return decode(raw, MANIFEST, NativeSubset, version=2)


def _assets(assets, data):
    return {a.role: data[a.delivery, a.member] for a in assets}


def _conversion(raw, original, subset, profile):
    record = decode(raw, CONVERSION, Conversion)
    require(
        (record.original_sha256, record.tool_policy_sha256, record.profile)
        == (sha256(original).hexdigest(), subset.decoder_policy_sha256, profile)
        and subset.decoder
        == DecoderIdentity(record.ffmpeg_sha256, record.ffprobe_sha256, record.version),
        "external_native_conversion_original",
    )
    return record


def _verify_frame(record, pts, rgb, stats):
    require(
        FramePin(pts, sha256(rgb).hexdigest()) in record.frames
        and (record.width, record.height) == (stats["width"], stats["height"]),
        "external_native_conversion_frame",
    )


def normalized_group(subset: NativeSubset, group: PhysicalGroup, data: dict, *, fixture=False):
    captures, signatures, frame_count = [], [], 0
    geometry = _assets(group.geometry, data)
    for capture in group.captures:
        metadata = data[capture.metadata.delivery, capture.metadata.member]
        streams = {}
        for stream in capture.streams:
            raw = _assets(stream.assets, data)
            if "mp4" in raw:
                result = _conversion(
                    raw["decoded-receipt"],
                    raw["mp4"],
                    subset,
                    "mp4-h264-rgb8-v1",
                )
                linked = tuple(
                    sorted(
                        view.source_pts_us
                        for view in capture.views
                        if view.stream_id == stream.stream_id
                    )
                )
                require(
                    linked == tuple(f.pts_us for f in result.frames),
                    "external_native_stream_coverage",
                )
                frame_count += len(result.frames)
                streams[stream.stream_id] = result
            else:
                view_schema = Group(
                    capture.source_item_id, group.ancestors, (capture.metadata, stream.assets[0])
                )
                observation = normalize(
                    subset.source, view_schema, raw | {"metadata": metadata}, fixture=fixture
                )
                require(
                    all(view.stream_id != stream.stream_id for view in capture.views),
                    "external_native_y4m_alignment_unverified",
                )
                signatures.extend(observation["signatures"])
                streams[stream.stream_id] = observation["video"]
                frame_count += observation["video"]["frames"]
        rows = []
        for view in capture.views:
            raw = _assets(view.assets, data)
            require(
                sha256(raw["rgb"]).hexdigest() == view.paired_rgb_sha256,
                "external_native_rgb_correspondence",
            )
            view_schema = Group(
                capture.source_item_id,
                group.ancestors,
                (
                    capture.metadata,
                    *(a for a in view.assets if a.role not in ("jpeg", "decoded-receipt")),
                ),
            )
            result = normalize(
                subset.source,
                view_schema,
                raw | {"metadata": metadata} | (geometry if not captures and not rows else {}),
                fixture=fixture,
                native=True,
            )
            if "jpeg" in raw:
                proof = _conversion(
                    raw["decoded-receipt"],
                    raw["jpeg"],
                    subset,
                    "jpeg-rgb8-v1",
                )
                _verify_frame(proof, 0, raw["rgb"], result["rgb"])
            elif view.stream_id is not None:
                _verify_frame(
                    streams[view.stream_id], view.source_pts_us, raw["rgb"], result["rgb"]
                )
            signatures.extend(result.pop("signatures"))
            rows.append(
                result
                | {
                    "view_id": view.view_id,
                    "timestamp_us": view.timestamp_us,
                    "stream": view.stream_id,
                    "source_pts_us": view.source_pts_us,
                }
            )
        captures.append(
            {
                "id": capture.capture_id,
                "source_item_id": capture.source_item_id,
                "views": rows,
                "stream_ids": list(streams),
            }
        )
    return {
        "group_id": group.group_id,
        "upstream_split": group.upstream_split,
        "ancestors": list(group.ancestors),
        "signatures": signatures,
        "captures": captures,
        "video_frames": frame_count,
    }
