"""Bounded portable fixture media and reproducible quality measurements."""

import re
from dataclasses import dataclass
from hashlib import sha256

from ai.contracts.capture import ImageGrid
from training.records import require

MAX_AXIS = 256
MAX_MEDIA_BYTES = 256 * 1024
MAX_BATCH_BYTES = 4 * 1024 * 1024

RGB_MIME = "image/x-portable-pixmap"
RASTER_MIME = "image/x-portable-graymap"
DIMENSIONS = re.compile(rb"([1-9][0-9]{0,2}) ([1-9][0-9]{0,2})")


@dataclass(frozen=True, slots=True)
class Raster:
    grid: ImageGrid
    pixels: bytes


def read_pnm(
    data: bytes,
    *,
    channels: int,
    maximum: int,
    axis: int = MAX_AXIS,
    byte_limit: int = MAX_MEDIA_BYTES,
) -> Raster:
    """Read the strict binary P6/P5 subset, with size checked before inspecting pixels."""
    require(0 < len(data) <= byte_limit, "fixture_media_size")
    fields = data.split(b"\n", 3)
    require(len(fields) == 4, "fixture_media_header")
    magic, dimensions, depth, pixels = fields
    size = DIMENSIONS.fullmatch(dimensions)
    require(
        magic == (b"P6" if channels == 3 else b"P5")
        and size is not None
        and depth == str(maximum).encode("ascii"),
        "fixture_media_header",
    )
    width, height = map(int, size.groups())
    require(9 <= width <= axis and 8 <= height <= axis, "fixture_grid_limit")
    sample_bytes = 1 if maximum <= 255 else 2
    require(len(pixels) == width * height * channels * sample_bytes, "fixture_media_length")
    return Raster(ImageGrid(width, height), pixels)


@dataclass(frozen=True, slots=True)
class Quality:
    pixels: int
    foreground: int
    valid_depth: int
    clipped_pixels: int
    mean_luma: float
    mean_horizontal_delta: float
    minimum_depth_m: float | None
    maximum_depth_m: float | None
    flags: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MediaReview:
    grid: ImageGrid
    image_digest: str
    perceptual_hash: str
    quality: Quality
    foreground_width_px: int
    foreground_depth: int | None
    foreground_box: tuple[int, int, int, int] | None


def inspect_media(image: bytes, mask: bytes, depth: bytes, validity: bytes, metres: float):
    rgb = read_pnm(image, channels=3, maximum=255)
    foreground = read_pnm(mask, channels=1, maximum=255)
    raster = read_pnm(depth, channels=1, maximum=65535)
    valid = read_pnm(validity, channels=1, maximum=255)
    require(
        foreground.grid == raster.grid == valid.grid == rgb.grid, "fixture_registration_mismatch"
    )
    require(
        set(foreground.pixels) <= {0, 255} and set(valid.pixels) <= {0, 255},
        "fixture_mask_label",
    )
    width, height = rgb.grid.width_px, rgb.grid.height_px
    depths = [
        int.from_bytes(raster.pixels[i : i + 2], "big") for i in range(0, len(raster.pixels), 2)
    ]
    require(
        all(bool(value) == bool(flag) for value, flag in zip(depths, valid.pixels, strict=True)),
        "fixture_depth_validity",
    )
    filled = [index for index, value in enumerate(foreground.pixels) if value]
    require(all(depths[index] for index in filled), "fixture_mask_depth_missing")
    values = [value for value in depths if value]
    # Integer RGB luma weights keep perceptual decisions stable across hosts.
    luma = [
        (77 * r + 150 * g + 29 * b) // 256
        for r, g, b in zip(rgb.pixels[::3], rgb.pixels[1::3], rgb.pixels[2::3], strict=True)
    ]
    edges = sum(abs(luma[index] - luma[index - 1]) for index in range(len(luma)) if index % width)
    clipped = sum(value in (0, 255) for value in luma)
    flags = []
    if max(luma) - min(luma) < 20:
        flags.append("low_contrast")
    if 4 * clipped > len(luma):
        flags.append("clipped_luma")
    if not filled:
        flags.append("empty_foreground")
    quality = Quality(
        len(luma),
        len(filled),
        len(values),
        clipped,
        round(sum(luma) / len(luma), 6),
        round(edges / ((width - 1) * height), 6),
        min(values) * metres if values else None,
        max(values) * metres if values else None,
        tuple(flags),
    )
    columns = {index % width for index in filled}
    rows = {index // width for index in filled}
    plane = {depths[index] for index in filled}
    return MediaReview(
        rgb.grid,
        sha256(image).hexdigest(),
        luma_signature(luma, width, height),
        quality,
        max(columns) - min(columns) + 1 if columns else 0,
        next(iter(plane)) if len(plane) == 1 else None,
        (min(columns), min(rows), max(columns) + 1, max(rows) + 1) if filled else None,
    )


def luma_signature(luma, width: int, height: int) -> str:
    signature = 0
    for y in range(8):
        row = (y * (height - 1) // 7) * width
        for x in range(8):
            left = luma[row + x * (width - 1) // 8]
            right = luma[row + (x + 1) * (width - 1) // 8]
            signature = (signature << 1) | (left > right)
    return f"{signature:016x}"
