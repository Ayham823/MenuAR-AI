"""Strict bounded decoder for the pilot's RGB8, non-interlaced PNG profile."""

from struct import unpack_from
from zlib import crc32, decompressobj, error

SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _paeth(left, above, upper_left):
    p = left + above - upper_left
    a, b, c = abs(p - left), abs(p - above), abs(p - upper_left)
    if a <= b and a <= c:
        return left
    return above if b <= c else upper_left


def decode_rgb(data: bytes, width: int, height: int) -> bytes:
    _check(0 < width <= 256 and 0 < height <= 256, "blender_png_dimensions")
    _check(data.startswith(SIGNATURE) and 33 <= len(data) <= 256 * 1024, "blender_preview_png")
    pos, count, header, ended, idat_ended = 8, 0, False, False, False
    compressed = bytearray()
    while pos < len(data):
        count += 1
        _check(count <= 128 and len(data) - pos >= 12, "blender_png_chunk")
        length, kind = unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        _check(end + 4 <= len(data), "blender_png_chunk")
        _check(
            all(65 <= v <= 90 or 97 <= v <= 122 for v in kind) and kind[2] < 97,
            "blender_png_chunk_type",
        )
        payload = data[pos + 8 : end]
        _check(crc32(kind + payload) == unpack_from(">I", data, end)[0], "blender_png_crc")
        pos = end + 4
        if kind == b"IHDR":
            _check(
                count == 1
                and length == 13
                and unpack_from(">IIBBBBB", payload) == (width, height, 8, 2, 0, 0, 0),
                "blender_png_profile",
            )
            header = True
        elif kind == b"IDAT":
            _check(header and not idat_ended, "blender_png_order")
            compressed.extend(payload)
        elif kind == b"IEND":
            _check(header and length == 0 and pos == len(data), "blender_png_end")
            ended = True
        else:
            _check(header and kind[0] >= 97, "blender_png_critical_chunk")
            _check(kind not in (b"acTL", b"fcTL", b"fdAT", b"tRNS"), "blender_png_profile")
            idat_ended |= bool(compressed)
    _check(ended and bool(compressed), "blender_png_end")
    stride = width * 3
    expected = (stride + 1) * height
    decoder = decompressobj()
    try:
        inflated = decoder.decompress(compressed, expected + 1)
    except error as exc:
        raise ValueError("blender_png_deflate") from exc
    _check(
        len(inflated) == expected
        and decoder.eof
        and not decoder.unused_data
        and not decoder.unconsumed_tail,
        "blender_png_decoded_size",
    )

    result = bytearray(stride * height)
    for y in range(height):
        offset = y * (stride + 1)
        mode = inflated[offset]
        _check(mode <= 4, "blender_png_filter")
        start = y * stride
        if mode == 0:
            result[start : start + stride] = inflated[offset + 1 : offset + stride + 1]
            continue
        for x in range(stride):
            index = start + x
            left = result[index - 3] if x >= 3 else 0
            above = result[index - stride] if y else 0
            upper_left = result[index - stride - 3] if y and x >= 3 else 0
            delta = (0, left, above, (left + above) // 2, _paeth(left, above, upper_left))[mode]
            result[index] = (inflated[offset + 1 + x] + delta) & 255
    return bytes(result)
