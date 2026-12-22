"""Saved 3D results (packages made by ``scripts.phone_ar``) for the in-browser viewer.

Textured surface packages (``scripts.surface``) are drawn from their own GLB as lit surfaces.

A package is only listed after ``scripts.phone_ar.load_models`` has checked every file against
the sha256 in its manifest, so the viewer shows exactly what was packaged. The viewer reads the
package's own GLB: each saved point is a small octahedron of six vertices, and the point is the
midpoint of its first two (opposite) vertices. Nothing is recomputed, smoothed or filled in.
"""

import json
import struct
from hashlib import sha256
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


def bread_comparison(saved):
    """Read the opt-in local comparison only for matching verified output pairs."""
    from scripts.sync_data import DATA

    root = DATA / "bread-comparison"
    path = root / "comparison.json"
    if root.is_symlink() or root.is_junction() or path.is_symlink():
        return None
    try:
        record = json.loads(path.read_bytes())
        if len(record["photos"]) != 14 or len(record["models"]) != 3:
            return None
        entries = []
        for ident, pair in record["models"].items():
            entry = find(saved, ident)
            if entry is None or set(pair) != {"glb", "usdz"}:
                return None
            if any(entry.manifest["files"][kind]["sha256"] != pair[kind] for kind in pair):
                return None
            entries.append(entry)
        if [e.manifest["representation"] for e in entries] != [
            "sparse_points",
            "textured_mesh",
            "textured_mesh",
        ]:
            return None
        inputs = [
            {"name": f"{i:02d}.jpg", "sha256": photo["input_sha256"]}
            for i, photo in enumerate(record["photos"])
        ]
        digest = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        if any(e.manifest["input"]["sha256"] != digest for e in entries[1:]):
            return None
        if not entries[1].ident.endswith("-surface-v1") or not entries[2].ident.endswith(
            "-surface-v2"
        ):
            return None
        return entries, record["photos"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def bread_photo(saved, index):
    from scripts.sync_data import DATA

    comparison = bread_comparison(saved)
    if not comparison or not 0 <= index < 14:
        return None
    path = DATA / "bread-comparison" / f"{index:02d}.jpg"
    try:
        if path.is_symlink() or path.stat().st_size > 12_000_000:
            return None
        raw = path.read_bytes()
        if (
            raw.startswith(b"\xff\xd8")
            and sha256(raw).hexdigest() == comparison[1][index]["sha256"]
        ):
            return raw
    except (OSError, KeyError, TypeError):
        return None
    return None


def bread_phone_capture():
    """An optional local iPhone capture with no confirmed model association."""
    from scripts.sync_data import DATA

    root = DATA / "bread-comparison"
    image = root / "phone.jpg"
    receipt = root / "phone.sha256"
    try:
        if root.is_symlink() or root.is_junction() or image.is_symlink() or receipt.is_symlink():
            return None
        if image.stat().st_size > 12_000_000:
            return None
        raw = image.read_bytes()
        if (
            raw.startswith(b"\xff\xd8")
            and sha256(raw).hexdigest() == receipt.read_text("ascii").strip()
        ):
            return raw
    except (OSError, ValueError):
        return None
    return None
