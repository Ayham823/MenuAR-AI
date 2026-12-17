"""Saved 3D results (packages made by ``scripts.phone_ar``) for the in-browser viewer.

Textured surface packages (``scripts.surface``) are drawn from their own GLB as lit surfaces.

A package is only listed after ``scripts.phone_ar.load_models`` has checked every file against
the sha256 in its manifest, so the viewer shows exactly what was packaged. The viewer reads the
package's own GLB: each saved point is a small octahedron of six vertices, and the point is the
midpoint of its first two (opposite) vertices. Nothing is recomputed, smoothed or filled in.
"""

import json
import struct
from pathlib import Path

POINT_LIMIT = 12_000
VERTICES_PER_POINT = 6


def load(directory: Path | None) -> list:
    """Verified model entries from a folder made by ``scripts.phone_ar`` (empty if none)."""
    if directory is None or not directory.is_dir():
        return []
    from scripts.phone_ar import load_models

    return load_models(directory)


def by_level(entries) -> dict:
    """Level id → model entry, for levels that have a saved 3D package."""
    return {entry.level: entry for entry in entries if entry.level}


def find(entries, ident: str):
    return next((entry for entry in entries if entry.ident == ident), None)


def _chunks(data: bytes) -> tuple[dict, bytes]:
    magic, version, total = struct.unpack_from("<4sII", data)
    if magic != b"glTF" or version != 2 or total != len(data):
        raise ValueError("not a binary glTF 2.0 file")
    length, kind = struct.unpack_from("<I4s", data, 12)
    if kind != b"JSON":
        raise ValueError("glTF JSON chunk missing")
    document = json.loads(data[20 : 20 + length])
    offset = 20 + length
    size, kind = struct.unpack_from("<I4s", data, offset)
    if kind != b"BIN\0":
        raise ValueError("glTF binary chunk missing")
    return document, data[offset + 8 : offset + 8 + size]


def points(entry, limit: int = POINT_LIMIT) -> dict:
    """Saved point positions (metres, display scale) and colours, evenly thinned to ``limit``.

    A textured surface package (``representation: textured_mesh``) is not thinned into points:
    the answer names its hash-checked GLB, which the viewer draws as a lit, textured surface."""
    manifest = entry.manifest or {}
    if manifest.get("representation") == "textured_mesh":
        mesh = manifest.get("mesh", {})
        return {
            "id": entry.ident,
            "title": entry.title,
            "class": manifest.get("class"),
            "scale": manifest.get("scale", {}).get("status"),
            "kind": "mesh",
            "glb": f"/ai/models/{entry.ident}/download/glb",
            "triangles": mesh.get("triangles"),
            "texture_px": mesh.get("texture_px"),
        }
    document, binary = _chunks(entry.files["glb"].read_bytes())
    if "MenuAR" not in document.get("asset", {}).get("generator", ""):
        raise ValueError("only MenuAR point packages can be opened in the viewer")
    attributes = document["meshes"][0]["primitives"][0]["attributes"]
    position = document["accessors"][attributes["POSITION"]]
    color = document["accessors"][attributes["COLOR_0"]]
    count = position["count"]
    if count % VERTICES_PER_POINT or color["count"] != count:
        raise ValueError("unexpected point package layout")
    total = count // VERTICES_PER_POINT
    step = max(1, -(-total // limit))
    position_at = document["bufferViews"][position["bufferView"]]["byteOffset"]
    color_at = document["bufferViews"][color["bufferView"]]["byteOffset"]
    xyz, rgb = [], []
    for index in range(0, total, step):
        vertex = index * VERTICES_PER_POINT
        a = struct.unpack_from("<3f", binary, position_at + vertex * 12)
        b = struct.unpack_from("<3f", binary, position_at + (vertex + 1) * 12)
        xyz.extend(round((a[axis] + b[axis]) / 2, 5) for axis in range(3))
        rgb.extend(struct.unpack_from("<3B", binary, color_at + vertex * 4))
    manifest = entry.manifest or {}
    return {
        "id": entry.ident,
        "title": entry.title,
        "class": manifest.get("class"),
        "scale": manifest.get("scale", {}).get("status"),
        "total": total,
        "shown": len(xyz) // 3,
        "points": xyz,
        "colors": rgb,
    }
