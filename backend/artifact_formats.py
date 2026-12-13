"""Bounded GLB envelope and embedded mesh validation."""

import json
from math import isfinite
from struct import Struct

from backend.wire import canonical


def glb_envelope(payload: bytes) -> tuple[dict, int]:
    if (
        len(payload) < 20
        or payload[:8] != b"glTF\x02\x00\x00\x00"
        or int.from_bytes(payload[8:12], "little") != len(payload)
    ):
        raise ValueError("invalid GLB header")
    json_size = int.from_bytes(payload[12:16], "little")
    json_end = 20 + json_size
    if not json_size or json_size % 4 or json_end > len(payload) or payload[16:20] != b"JSON":
        raise ValueError("invalid GLB JSON chunk")
    document = json.loads(payload[20:json_end].decode("utf-8"))
    if not isinstance(document, dict):
        raise ValueError("expected a GLB JSON object")
    canonical(document)
    asset = document.get("asset")
    binary_size = 0
    if not isinstance(asset, dict) or asset.get("version") != "2.0":
        raise ValueError("invalid GLB asset version")
    if json_end != len(payload):
        remainder = payload[json_end:]
        binary_size = int.from_bytes(remainder[:4], "little")
        if binary_size % 4 or len(remainder) != 8 + binary_size or remainder[4:8] != b"BIN\x00":
            raise ValueError("invalid GLB BIN chunk")
    return document, binary_size


def validate_embedded_mesh(payload: bytes) -> None:
    """Verify the container, embedded resources and mesh declarations before publication.

    The embedded mesh checks adapt the worker validation from MenuAR-AI PR #137.
    This does not establish triangle quality, registration, or physical scale.
    """
    if len(payload) > 16 * 1024**2:
        raise ValueError("GLB exceeds the mesh byte limit")
    document, binary_size = glb_envelope(payload)
    buffers = document.get("buffers")
    if (
        not binary_size
        or not isinstance(buffers, list)
        or len(buffers) != 1
        or not isinstance(buffers[0], dict)
        or "uri" in buffers[0]
    ):
        raise ValueError("GLB requires one embedded binary buffer")
    size = buffers[0].get("byteLength")
    if type(size) is not int or not max(1, binary_size - 3) <= size <= binary_size:
        raise ValueError("invalid embedded buffer length")
    views = document.get("bufferViews")
    if not isinstance(views, list) or not views:
        raise ValueError("missing buffer views")
    for view in views:
        if not isinstance(view, dict) or type(view.get("buffer")) is not int or view["buffer"] != 0:
            raise ValueError("buffer view must use the embedded buffer")
        offset, length = view.get("byteOffset", 0), view.get("byteLength")
        if (
            type(offset) is not int
            or type(length) is not int
            or offset < 0
            or not 0 < length <= size - offset
        ):
            raise ValueError("buffer view exceeds embedded buffer")
    images = document.get("images", [])
    if not isinstance(images, list) or any(
        not isinstance(image, dict)
        or "uri" in image
        or type(image.get("bufferView")) is not int
        or not 0 <= image["bufferView"] < len(views)
        for image in images
    ):
        raise ValueError("GLB images require embedded buffer views")
    meshes, accessors = document.get("meshes"), document.get("accessors")
    if not isinstance(meshes, list) or not meshes or not isinstance(accessors, list):
        raise ValueError("expected a glTF mesh and position accessors")
    points = Struct("<3f")
    seen_accessors = set()
    remaining_samples = binary_size // points.size
    binary = memoryview(payload)[-binary_size:]
    for mesh in meshes:
        primitives = mesh.get("primitives") if isinstance(mesh, dict) else None
        if not isinstance(primitives, list) or not primitives:
            raise ValueError("missing mesh primitives")
        for primitive in primitives:
            attrs = primitive.get("attributes") if isinstance(primitive, dict) else None
            index = attrs.get("POSITION") if isinstance(attrs, dict) else None
            if type(index) is not int or not 0 <= index < len(accessors):
                raise ValueError("invalid mesh position accessor")
            position = accessors[index]
            if not isinstance(position, dict):
                raise ValueError("invalid mesh position declaration")
            view, count, offset = (
                position.get("bufferView"),
                position.get("count"),
                position.get("byteOffset", 0),
            )
            if (
                type(view) is not int
                or not 0 <= view < len(views)
                or type(count) is not int
                or count < 1
                or type(offset) is not int
                or offset < 0
                or position.get("type") != "VEC3"
                or position.get("componentType") != 5126
                or "sparse" in position
            ):
                raise ValueError("mesh position data must be an embedded float VEC3")
            stride = views[view].get("byteStride", 12)
            if (
                type(stride) is not int
                or stride < 12
                or offset + (count - 1) * stride + 12 > views[view]["byteLength"]
            ):
                raise ValueError("mesh position data exceeds buffer view")
            if index in seen_accessors:
                continue
            remaining_samples -= count
            if remaining_samples < 0:
                raise ValueError("mesh position verification budget exceeded")
            start = views[view].get("byteOffset", 0) + offset
            if any(
                not all(isfinite(value) for value in points.unpack_from(binary, start + i * stride))
                for i in range(count)
            ):
                raise ValueError("mesh contains nonfinite positions")
            seen_accessors.add(index)


def comparator_mesh(payload: bytes) -> tuple[int, int]:
    """Check the actual indexed triangle stream used by the comparator viewer."""
    validate_embedded_mesh(payload)
    document, binary_size = glb_envelope(payload)
    meshes = document["meshes"]
    if len(meshes) != 1 or len(meshes[0]["primitives"]) != 1:
        raise ValueError("comparator expects a single indexed triangle mesh")
    primitive = meshes[0]["primitives"][0]
    if primitive.get("mode", 4) != 4 or "extensions" in primitive:
        raise ValueError("comparator expects uncompressed triangles")
    binary = memoryview(payload)[-binary_size:]

    def accessor(index, types, limit):
        accessors = document["accessors"]
        views = document["bufferViews"]
        if type(index) is not int or not 0 <= index < len(accessors):
            raise ValueError("invalid mesh accessor")
        row = accessors[index]
        if not isinstance(row, dict) or "sparse" in row:
            raise ValueError("invalid mesh accessor")
        component, shape = row.get("componentType"), row.get("type")
        form = (
            types.get((component, shape)) if type(component) is int and type(shape) is str else None
        )
        view_index, count, offset = (
            row.get("bufferView"),
            row.get("count"),
            row.get("byteOffset", 0),
        )
        if (
            form is None
            or type(view_index) is not int
            or not 0 <= view_index < len(views)
            or type(count) is not int
            or not 0 < count <= limit
            or type(offset) is not int
            or offset < 0
        ):
            raise ValueError("invalid mesh accessor declaration")
        view = views[view_index]
        unpacker = Struct(form)
        stride = view.get("byteStride", unpacker.size)
        if (
            type(stride) is not int
            or not unpacker.size <= stride <= 252
            or offset + (count - 1) * stride + unpacker.size > view["byteLength"]
        ):
            raise ValueError("mesh accessor exceeds its buffer")
        start = view.get("byteOffset", 0) + offset
        return [unpacker.unpack_from(binary, start + i * stride) for i in range(count)]

    vertices = accessor(primitive["attributes"]["POSITION"], {(5126, "VEC3"): "<3f"}, 100_000)
    if any(not isfinite(value) for point in vertices for value in point):
        raise ValueError("mesh contains nonfinite vertices")
    color_index = primitive["attributes"].get("COLOR_0")
    if color_index is not None:
        colors = accessor(
            color_index,
            {
                (5121, "VEC3"): "<3B",
                (5121, "VEC4"): "<4B",
                (5123, "VEC3"): "<3H",
                (5123, "VEC4"): "<4H",
                (5126, "VEC3"): "<3f",
                (5126, "VEC4"): "<4f",
            },
            len(vertices),
        )
        color_accessor = document["accessors"][color_index]
        if (
            len(colors) != len(vertices)
            or (
                color_accessor["componentType"] == 5126
                and any(not 0 <= value <= 1 for color in colors for value in color)
            )
            or (
                color_accessor["componentType"] != 5126
                and color_accessor.get("normalized") is not True
            )
        ):
            raise ValueError("invalid comparator vertex colors")
    indices = accessor(
        primitive.get("indices"), {(5123, "SCALAR"): "<H", (5125, "SCALAR"): "<I"}, 600_000
    )
    if len(indices) % 3 or any(i >= len(vertices) for (i,) in indices):
        raise ValueError("bad triangle indices")
    for (i,), (j,), (k,) in zip(indices[::3], indices[1::3], indices[2::3], strict=True):
        a, b, c = vertices[i], vertices[j], vertices[k]
        x, y, z = (b[n] - a[n] for n in range(3))
        u, v, w = (c[n] - a[n] for n in range(3))
        if (y * w - z * v, z * u - x * w, x * v - y * u) == (0.0, 0.0, 0.0):
            raise ValueError("degenerate comparator triangle")
    return len(vertices), len(indices) // 3
