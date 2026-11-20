"""Check the container and embedded resources of worker-generated GLBs."""

import json
from pathlib import Path
import struct

MAX_MODEL_BYTES = 16 * 1024 * 1024


def validate_glb(path: Path) -> None:
    size = path.stat().st_size
    if not 28 <= size <= MAX_MODEL_BYTES:
        raise ValueError('GLB size is outside the allowed range')
    with path.open('rb') as stream:
        header = struct.unpack('<4sII', stream.read(12))
        if header != (b'glTF', 2, size):
            raise ValueError('expected a GLB 2.0 header with the exact file length')
        json_size, kind = struct.unpack('<I4s', stream.read(8))
        if kind != b'JSON' or not 0 < json_size <= size - 28 or json_size % 4:
            raise ValueError('missing or invalid GLB JSON chunk')
        document = json.loads(stream.read(json_size).decode('utf-8'))
        bin_size, kind = struct.unpack('<I4s', stream.read(8))
        if kind != b'BIN\0' or not bin_size or bin_size % 4 or stream.tell() + bin_size != size:
            raise ValueError('missing or invalid embedded GLB binary chunk')

    if document.get('asset', {}).get('version') != '2.0' or not document.get('meshes'):
        raise ValueError('expected a glTF 2.0 mesh')
    buffers = document.get('buffers', [])
    if len(buffers) != 1 or 'uri' in buffers[0] or not bin_size - 3 <= buffers[0]['byteLength'] <= bin_size:
        raise ValueError('expected a single embedded GLB buffer of the declared length')
    if any('uri' in image for image in document.get('images', [])):
        raise ValueError('GLB images must be embedded in the binary buffer')
