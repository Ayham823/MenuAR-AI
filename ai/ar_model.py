"""Dependency-free AR packages (GLB for Android, USDZ for iPhone) from colored points or meshes.

Every package carries its evidence class and scale status. Sizes are display sizes unless the
source has verified metric scale: a reconstruction with unknown scale is normalized to
``DISPLAY_WIDTH_M`` so it fits on a table and is labelled as not real size.
"""

import json
import struct
import zipfile
from dataclasses import dataclass
from io import BytesIO
from math import isfinite

DISPLAY_WIDTH_M = 0.24
MAX_POINTS = 60_000
MAX_TRIANGLES = 400_000


@dataclass(frozen=True, slots=True)
class Mesh:
    positions: tuple[tuple[float, float, float], ...]
    colors: tuple[tuple[int, int, int], ...]
    triangles: tuple[tuple[int, int, int], ...]

    def __post_init__(self) -> None:
        if not self.positions or len(self.positions) != len(self.colors) or not self.triangles:
            raise ValueError("a mesh needs vertices, one color per vertex and triangles")
        if len(self.triangles) > MAX_TRIANGLES:
            raise ValueError("mesh is too large for a phone AR package")
        count = len(self.positions)
        for triangle in self.triangles:
            if len(triangle) != 3 or any(not 0 <= index < count for index in triangle):
                raise ValueError("triangle index out of range")
        for point in self.positions:
            if len(point) != 3 or not all(isfinite(value) for value in point):
                raise ValueError("vertex positions must be finite")
        for color in self.colors:
            if len(color) != 3 or any(not 0 <= value <= 255 for value in color):
                raise ValueError("vertex colors must be 8-bit RGB")


_OCTAHEDRON = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_OCTA_FACES = (
    (0, 2, 4),
    (2, 1, 4),
    (1, 3, 4),
    (3, 0, 4),
    (2, 0, 5),
    (1, 2, 5),
    (3, 1, 5),
    (0, 3, 5),
)


def _bounds(points):
    low = [min(point[axis] for point in points) for axis in range(3)]
    high = [max(point[axis] for point in points) for axis in range(3)]
    return low, high


def trim_outliers(points, colors, keep: float = 0.98):
    """Drop the points farthest from the median (sparse SfM keeps far background strays)."""
    if not 0.5 <= keep <= 1 or len(points) != len(colors):
        raise ValueError("invalid outlier trim")
    centre = [sorted(point[axis] for point in points)[len(points) // 2] for axis in range(3)]
    order = sorted(
        range(len(points)),
        key=lambda index: sum((points[index][axis] - centre[axis]) ** 2 for axis in range(3)),
    )
    kept = sorted(order[: max(1, int(len(points) * keep))])
    return [points[index] for index in kept], [colors[index] for index in kept]


def points_mesh(points, colors, *, radius_fraction: float = 0.006) -> Mesh:
    """Turn a sparse point cloud into small colored octahedra so phone AR viewers can show it."""
    if not points or len(points) != len(colors):
        raise ValueError("points need one color each")
    if len(points) > MAX_POINTS:
        raise ValueError(f"at most {MAX_POINTS} points per phone package")
    low, high = _bounds(points)
    extent = max(high[axis] - low[axis] for axis in range(3))
    if not extent > 0:
        raise ValueError("points have no spatial extent")
    radius = extent * radius_fraction
    positions, vertex_colors, triangles = [], [], []
    for point, color in zip(points, colors, strict=True):
        base = len(positions)
        positions.extend(
            tuple(point[axis] + radius * offset[axis] for axis in range(3))
            for offset in _OCTAHEDRON
        )
        vertex_colors.extend([tuple(int(value) for value in color)] * 6)
        triangles.extend(tuple(base + index for index in face) for face in _OCTA_FACES)
    return Mesh(tuple(positions), tuple(vertex_colors), tuple(triangles))


def normalize(mesh: Mesh, *, metric_scale: float | None = None) -> tuple[Mesh, dict]:
    """Centre on the floor (Y up, base at 0) and size it; report what the size means."""
    low, high = _bounds(mesh.positions)
    centre = [(low[axis] + high[axis]) / 2 for axis in range(3)]
    width = max(high[0] - low[0], high[2] - low[2])
    if metric_scale is None:
        if not width > 0:
            raise ValueError("model has no horizontal extent")
        factor = DISPLAY_WIDTH_M / width
        scale = {
            "status": "display_only",
            "meaning": f"Resized to {DISPLAY_WIDTH_M} m wide for viewing; not the real size.",
        }
    else:
        if not (isfinite(metric_scale) and metric_scale > 0):
            raise ValueError("metric scale must be positive")
        factor = metric_scale
        scale = {"status": "metric", "meaning": "Real size from a verified metric scale."}
    positions = tuple(
        (
            (point[0] - centre[0]) * factor,
            (point[1] - low[1]) * factor,
            (point[2] - centre[2]) * factor,
        )
        for point in mesh.positions
    )
    low, high = _bounds(positions)
    scale["extent_m"] = [round(high[axis] - low[axis], 4) for axis in range(3)]
    return Mesh(positions, mesh.colors, mesh.triangles), scale


def glb(mesh: Mesh) -> bytes:
    """Binary glTF 2.0 with vertex colors and an unlit material (Scene Viewer, model viewers)."""
    count = len(mesh.positions)
    position_bytes = b"".join(struct.pack("<3f", *point) for point in mesh.positions)
    color_bytes = b"".join(struct.pack("<4B", *color, 255) for color in mesh.colors)
    index_bytes = b"".join(struct.pack("<3I", *triangle) for triangle in mesh.triangles)
    binary = position_bytes + color_bytes + index_bytes
    binary += b"\0" * (-len(binary) % 4)
    low, high = _bounds(mesh.positions)
    document = {
        "asset": {"version": "2.0", "generator": "MenuAR AI ai.ar_model"},
        "extensionsUsed": ["KHR_materials_unlit"],
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "MenuAR result"}],
        "materials": [
            {
                "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0},
                "doubleSided": True,
                "extensions": {"KHR_materials_unlit": {}},
            }
        ],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": 0, "COLOR_0": 1},
                        "indices": 2,
                        "material": 0,
                    }
                ]
            }
        ],
        "buffers": [{"byteLength": len(binary)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(position_bytes), "target": 34962},
            {
                "buffer": 0,
                "byteOffset": len(position_bytes),
                "byteLength": len(color_bytes),
                "target": 34962,
            },
            {
                "buffer": 0,
                "byteOffset": len(position_bytes) + len(color_bytes),
                "byteLength": len(index_bytes),
                "target": 34963,
            },
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": count,
                "type": "VEC3",
                "min": low,
                "max": high,
            },
            {
                "bufferView": 1,
                "componentType": 5121,
                "normalized": True,
                "count": count,
                "type": "VEC4",
            },
            {
                "bufferView": 2,
                "componentType": 5125,
                "count": len(mesh.triangles) * 3,
                "type": "SCALAR",
            },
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


def _palette(color):
    """Quantize to 4 levels per channel; Quick Look reliably shows per-subset material colors."""
    return tuple(min(3, value // 64) for value in color)


def usda(mesh: Mesh) -> str:
    """USD ASCII layer: one mesh, one GeomSubset and UsdPreviewSurface per quantized color."""
    groups: dict[tuple[int, int, int], list[int]] = {}
    for face, triangle in enumerate(mesh.triangles):
        groups.setdefault(_palette(mesh.colors[triangle[0]]), []).append(face)

    def vec(values):
        return "(" + ", ".join(f"{value:.6g}" for value in values) + ")"

    low, high = _bounds(mesh.positions)
    points = ", ".join(vec(point) for point in mesh.positions)
    indices = ", ".join(str(index) for triangle in mesh.triangles for index in triangle)
    counts = ", ".join("3" for _ in mesh.triangles)
    subsets, materials = [], []
    for number, (key, faces) in enumerate(sorted(groups.items())):
        rgb = tuple((level * 64 + 32) / 255 for level in key)
        name = f"color_{number}"
        subsets.append(
            f"""        def GeomSubset "{name}" (prepend apiSchemas = ["MaterialBindingAPI"])
        {{
            uniform token elementType = "face"
            uniform token familyName = "materialBind"
            int[] indices = [{", ".join(map(str, faces))}]
            rel material:binding = </Root/Materials/{name}>
        }}
"""
        )
        materials.append(
            f"""        def Material "{name}"
        {{
            token outputs:surface.connect = </Root/Materials/{name}/Surface.outputs:surface>
            def Shader "Surface"
            {{
                uniform token info:id = "UsdPreviewSurface"
                color3f inputs:diffuseColor = {vec(rgb)}
                color3f inputs:emissiveColor = {vec(tuple(value * 0.35 for value in rgb))}
                float inputs:roughness = 0.8
                float inputs:metallic = 0
                token outputs:surface
            }}
        }}
"""
        )
    return f"""#usda 1.0
(
    customLayerData = {{ string creator = "MenuAR AI ai.ar_model" }}
    defaultPrim = "Root"
    metersPerUnit = 1
    upAxis = "Y"
)

def Xform "Root" (kind = "component")
{{
    def Mesh "Result" (prepend apiSchemas = ["MaterialBindingAPI"])
    {{
        float3[] extent = [{vec(low)}, {vec(high)}]
        int[] faceVertexCounts = [{counts}]
        int[] faceVertexIndices = [{indices}]
        point3f[] points = [{points}]
        uniform token subdivisionScheme = "none"
        uniform bool doubleSided = 1
        rel material:binding = </Root/Materials/color_0>
        uniform token subsetFamily:materialBind:familyType = "partition"
{"".join(subsets)}    }}

    def Scope "Materials"
    {{
{"".join(materials)}    }}
}}
"""


def usdz(mesh: Mesh) -> bytes:
    """USDZ: an uncompressed zip whose first file is the layer, data aligned to 64 bytes."""
    layer = usda(mesh).encode("utf-8")
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_STORED) as archive:
        info = zipfile.ZipInfo("model.usda", date_time=(2026, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_STORED
        name = len(info.filename.encode("ascii"))
        start = stream.tell() + 30 + name + 4
        padding = -start % 64
        info.extra = struct.pack("<HH", 0x1986, padding) + b"\0" * padding
        archive.writestr(info, layer)
    return stream.getvalue()


def usdz_data_offset(package: bytes) -> int:
    """Offset of the first stored file's data (for the 64-byte alignment check)."""
    signature, *_rest = struct.unpack_from("<4s", package, 0)
    if signature != b"PK\x03\x04":
        raise ValueError("not a zip package")
    name, extra = struct.unpack_from("<HH", package, 26)
    return 30 + name + extra


def read_ply(data: bytes):
    """Read vertices and colors from an ASCII or binary little-endian PLY (COLMAP export)."""
    line_end = b"\r\n" if data.startswith(b"ply\r\n") else b"\n"
    terminator = b"end_header" + line_end
    end = data.find(line_end + terminator)
    if not data.startswith(b"ply" + line_end) or end < 0:
        raise ValueError("not a PLY file")
    header = data[:end].decode("ascii").splitlines()
    form = next(line.split()[1] for line in header if line.startswith("format "))
    count, properties, in_vertex = 0, [], False
    for line in header:
        parts = line.split()
        if parts[0] == "element":
            in_vertex = parts[1] == "vertex"
            if in_vertex:
                count = int(parts[2])
        elif parts[0] == "property" and in_vertex:
            properties.append((parts[-1], parts[1]))
    if not 0 < count <= MAX_POINTS * 20:
        raise ValueError("unsupported PLY vertex count")
    names = [name for name, _ in properties]
    if not {"x", "y", "z"} <= set(names):
        raise ValueError("PLY vertices need x, y and z")
    codes = {"float": "f", "float32": "f", "double": "d", "uchar": "B", "uint8": "B"}
    body = data[end + len(line_end) + len(terminator) :]
    if form == "ascii":
        rows = [
            [float(value) for value in line.split()] for line in body.decode("ascii").splitlines()
        ][:count]
    elif form == "binary_little_endian":
        layout = "<" + "".join(codes[kind] for _, kind in properties)
        size = struct.calcsize(layout)
        rows = [struct.unpack_from(layout, body, index * size) for index in range(count)]
    else:
        raise ValueError("unsupported PLY format")
    at = {name: names.index(name) for name in names}
    points = [(row[at["x"]], row[at["y"]], row[at["z"]]) for row in rows]
    if {"red", "green", "blue"} <= set(names):
        colors = [
            (int(row[at["red"]]), int(row[at["green"]]), int(row[at["blue"]])) for row in rows
        ]
    else:
        colors = [(200, 200, 200)] * len(points)
    return points, colors
