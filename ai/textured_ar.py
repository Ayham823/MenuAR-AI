"""Textured-mesh AR packages: GLB (Android Scene Viewer, web) and USDZ (iPhone Quick Look).

Both files carry the *same* vertices, triangles, UVs and texture bytes, so the two platforms show
the same surface; ``read_glb`` and ``read_usdz`` let tests prove that. Y is up, the dish rests on
Y=0 and units are metres. A model without a verified metric scale is resized to
``ai.ar_model.DISPLAY_WIDTH_M`` and labelled ``display_only``.
"""

from __future__ import annotations

import json
import re
import struct
import zipfile
from io import BytesIO

import numpy as np

from ai.ar_model import DISPLAY_WIDTH_M

ROUGHNESS = 0.85


def place(positions: np.ndarray, metres_per_unit: float | None) -> tuple[np.ndarray, dict]:
    """Centre on the floor and size it; return metre positions and what the size means."""
    low, high = positions.min(axis=0), positions.max(axis=0)
    centre = (low + high) / 2
    width = max(high[0] - low[0], high[2] - low[2])
    if metres_per_unit is None:
        factor = DISPLAY_WIDTH_M / width
        scale = {
            "status": "display_only",
            "meaning": f"Resized to {DISPLAY_WIDTH_M} m wide for viewing; not the real size.",
        }
    else:
        if not (np.isfinite(metres_per_unit) and metres_per_unit > 0):
            raise ValueError("metric scale must be positive")
        factor = metres_per_unit
        scale = {"status": "metric", "meaning": "Real size from a measured reference."}
    out = (positions - [centre[0], low[1], centre[2]]) * factor
    scale["extent_m"] = [round(float(v), 4) for v in out.max(axis=0) - out.min(axis=0)]
    return out.astype(np.float32), scale


def vertex_normals(positions: np.ndarray, faces: np.ndarray) -> np.ndarray:
    """Smooth normals, shared by vertices at the same position (UV seams split vertices; without
    welding every seam shows as a dark shading line)."""
    _, weld = np.unique(positions, axis=0, return_inverse=True)
    weld = weld.ravel()
    tri = positions[faces].astype(np.float64)
    face_n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    welded = np.zeros((weld.max() + 1, 3))
    for corner in range(3):
        np.add.at(welded, weld[faces[:, corner]], face_n)
    normals = welded[weld]
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.where(length > 0, normals / np.maximum(length, 1e-20), [0, 1, 0])
    return normals.astype(np.float32)


def _check(positions, faces, uvs):
    if positions.ndim != 2 or positions.shape[1] != 3 or len(positions) != len(uvs):
        raise ValueError("one position and one UV per vertex")
    if faces.ndim != 2 or faces.shape[1] != 3 or faces.min() < 0 or faces.max() >= len(positions):
        raise ValueError("triangle index out of range")
    if not np.isfinite(positions).all() or not np.isfinite(uvs).all():
        raise ValueError("positions and UVs must be finite")


def glb(positions, faces, uvs, texture_jpeg: bytes, *, name: str = "MenuAR result") -> bytes:
    """Binary glTF 2.0: one lit PBR primitive with a baseColor JPEG texture and normals."""
    positions = np.asarray(positions, np.float32)
    faces = np.asarray(faces, np.uint32)
    uvs = np.asarray(uvs, np.float32)
    _check(positions, faces, uvs)
    normals = vertex_normals(positions, faces.astype(np.int64))
    tex = uvs.copy()
    tex[:, 1] = 1 - tex[:, 1]  # glTF UV origin is the top-left of the image
    chunks = [positions.tobytes(), normals.tobytes(), tex.tobytes(), faces.tobytes()]
    views, offset, binary = [], 0, b""
    for index, chunk in enumerate(chunks):
        view = {"buffer": 0, "byteOffset": offset, "byteLength": len(chunk)}
        view["target"] = 34963 if index == 3 else 34962
        views.append(view)
        binary += chunk
        offset += len(chunk)
    image_offset = offset
    binary += texture_jpeg
    views.append({"buffer": 0, "byteOffset": image_offset, "byteLength": len(texture_jpeg)})
    binary += b"\0" * (-len(binary) % 4)
    document = {
        "asset": {"version": "2.0", "generator": "MenuAR AI ai.textured_ar"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": name}],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                        "indices": 3,
                        "material": 0,
                    }
                ]
            }
        ],
        "materials": [
            {
                "name": "food_photo_texture",
                "pbrMetallicRoughness": {
                    "baseColorTexture": {"index": 0},
                    "metallicFactor": 0,
                    "roughnessFactor": ROUGHNESS,
                },
                "doubleSided": True,
            }
        ],
        "textures": [{"source": 0, "sampler": 0}],
        "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
        "images": [{"bufferView": 4, "mimeType": "image/jpeg"}],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": views,
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": len(positions),
                "type": "VEC3",
                "min": positions.min(axis=0).tolist(),
                "max": positions.max(axis=0).tolist(),
            },
            {"bufferView": 1, "componentType": 5126, "count": len(positions), "type": "VEC3"},
            {"bufferView": 2, "componentType": 5126, "count": len(positions), "type": "VEC2"},
            {"bufferView": 3, "componentType": 5125, "count": int(faces.size), "type": "SCALAR"},
        ],
    }
    text = json.dumps(document, separators=(",", ":")).encode("ascii")
    text += b" " * (-len(text) % 4)
    total = 12 + 8 + len(text) + 8 + len(binary)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(text), b"JSON")
        + text
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )


def read_glb(data: bytes) -> dict:
    """Positions, faces, UVs (USD convention, v up) and texture bytes from ``glb`` output."""
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or total != len(data):
        raise ValueError("not a glTF 2.0 binary")
    length, kind = struct.unpack_from("<I4s", data, 12)
    document = json.loads(data[20 : 20 + length])
    blob_at = 20 + length + 8
    views = document["bufferViews"]

    def raw(index):
        view = views[index]
        start = blob_at + view.get("byteOffset", 0)
        return data[start : start + view["byteLength"]]

    acc = document["accessors"]
    prim = document["meshes"][0]["primitives"][0]
    pos = np.frombuffer(raw(acc[prim["attributes"]["POSITION"]]["bufferView"]), np.float32)
    uv = np.frombuffer(raw(acc[prim["attributes"]["TEXCOORD_0"]]["bufferView"]), np.float32)
    idx = np.frombuffer(raw(acc[prim["indices"]]["bufferView"]), np.uint32)
    uv = uv.reshape(-1, 2).copy()
    uv[:, 1] = 1 - uv[:, 1]
    image = document["images"][0]
    return {
        "positions": pos.reshape(-1, 3),
        "faces": idx.reshape(-1, 3).astype(np.int64),
        "uvs": uv,
        "texture": raw(image["bufferView"]),
        "document": document,
    }


def _fmt(array: np.ndarray, width: int) -> str:
    flat = np.asarray(array).reshape(-1, width)
    return ", ".join("(" + ", ".join(f"{v:.7g}" for v in row) + ")" for row in flat)


def usda(positions, faces, uvs, *, texture_name: str = "texture.jpg") -> str:
    """USD ASCII layer with UsdPreviewSurface + UsdUVTexture (the subset Quick Look supports)."""
    positions = np.asarray(positions, np.float32)
    faces = np.asarray(faces, np.int64)
    uvs = np.asarray(uvs, np.float32)
    _check(positions, faces, uvs)
    normals = vertex_normals(positions, faces)
    low, high = positions.min(axis=0), positions.max(axis=0)
    indices = ", ".join(map(str, faces.reshape(-1).tolist()))
    counts = ", ".join(["3"] * len(faces))
    material = "/Root/Materials/FoodPhoto"
    return f"""#usda 1.0
(
    customLayerData = {{ string creator = "MenuAR AI ai.textured_ar" }}
    defaultPrim = "Root"
    metersPerUnit = 1
    upAxis = "Y"
)

def Xform "Root" (kind = "component")
{{
    def Mesh "Result" (prepend apiSchemas = ["MaterialBindingAPI"])
    {{
        float3[] extent = [{_fmt(low, 3)}, {_fmt(high, 3)}]
        int[] faceVertexCounts = [{counts}]
        int[] faceVertexIndices = [{indices}]
        point3f[] points = [{_fmt(positions, 3)}]
        normal3f[] normals = [{_fmt(normals, 3)}] (interpolation = "vertex")
        texCoord2f[] primvars:st = [{_fmt(uvs, 2)}] (interpolation = "vertex")
        uniform token orientation = "rightHanded"
        uniform token subdivisionScheme = "none"
        uniform bool doubleSided = 1
        rel material:binding = <{material}>
    }}

    def Scope "Materials"
    {{
        def Material "FoodPhoto"
        {{
            token outputs:surface.connect = <{material}/Surface.outputs:surface>

            def Shader "Surface"
            {{
                uniform token info:id = "UsdPreviewSurface"
                color3f inputs:diffuseColor.connect = <{material}/Texture.outputs:rgb>
                float inputs:roughness = {ROUGHNESS}
                float inputs:metallic = 0
                token outputs:surface
            }}

            def Shader "Texture"
            {{
                uniform token info:id = "UsdUVTexture"
                asset inputs:file = @{texture_name}@
                float2 inputs:st.connect = <{material}/Reader.outputs:result>
                token inputs:sourceColorSpace = "sRGB"
                token inputs:wrapS = "clamp"
                token inputs:wrapT = "clamp"
                float3 outputs:rgb
            }}

            def Shader "Reader"
            {{
                uniform token info:id = "UsdPrimvarReader_float2"
                string inputs:varname = "st"
                float2 outputs:result
            }}
        }}
    }}
}}
"""


def _stored(archive: zipfile.ZipFile, stream: BytesIO, name: str, data: bytes) -> None:
    """Add an uncompressed member whose data starts on a 64-byte boundary (USDZ rule)."""
    info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    start = stream.tell() + 30 + len(name.encode("ascii")) + 4
    padding = -start % 64
    info.extra = struct.pack("<HH", 0x1986, padding) + b"\0" * padding
    archive.writestr(info, data)


def usdz(positions, faces, uvs, texture_jpeg: bytes) -> bytes:
    """USDZ package: the layer first, then the texture, both stored and 64-byte aligned."""
    layer = usda(positions, faces, uvs).encode("utf-8")
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_STORED) as archive:
        _stored(archive, stream, "model.usda", layer)
        _stored(archive, stream, "texture.jpg", texture_jpeg)
    return stream.getvalue()


_ARRAY = r"{kind}\[\] {name} = \[(.*?)\]"


def read_usdz(data: bytes) -> dict:
    """Parse our own USDZ back (positions, faces, UVs, texture) without needing the USD SDK."""
    with zipfile.ZipFile(BytesIO(data)) as archive:
        members = archive.infolist()
        for info in members:
            if info.compress_type != zipfile.ZIP_STORED:
                raise ValueError("USDZ members must be stored")
        text = archive.read("model.usda").decode("utf-8")
        texture = archive.read("texture.jpg")

    def array(kind, name):
        match = re.search(_ARRAY.format(kind=re.escape(kind), name=re.escape(name)), text, re.S)
        if not match:
            raise ValueError(f"missing {name}")
        numbers = re.findall(r"-?[0-9.]+(?:e-?[0-9]+)?", match.group(1))
        return np.array([float(v) for v in numbers])

    return {
        "positions": array("point3f", "points").reshape(-1, 3),
        "faces": array("int", "faceVertexIndices").astype(np.int64).reshape(-1, 3),
        "uvs": array("texCoord2f", "primvars:st").reshape(-1, 2),
        "texture": texture,
        "members": [(m.filename, m.header_offset) for m in members],
    }
