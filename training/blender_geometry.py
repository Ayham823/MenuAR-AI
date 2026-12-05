"""Project-authored Blender scene registry and independent metric geometry checks."""

from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import pairwise, product
from math import cos, radians, sin, sqrt
from random import Random

from ai.contracts.capture import ImageGrid
from ai.contracts.core import ArtifactRef
from ai.contracts.spatial import CameraPose, DepthKind, Frame, FrameKind, LengthUnit, Vec3
from training.blender_jobs import BlenderJob, RenderCamera
from training.dataset_ingest import Calibration
from training.records import canonical, require

REGISTRY_VERSION = "menuar-solid-scenes-v1"
PROFILE = "cycles-cpu-raster-rays-v1"
IMAGE_SIZE = 256
FOCAL_PX = 300.0
DISCLOSED_VIEWS = 6
HELD_VIEWS = 2
MAX_VIEWS = 32
GIB = 1024**3
MEMORY_LIMIT = 6 * GIB
OUTPUT_LIMIT = GIB
SCRATCH_LIMIT = 2 * GIB
DISK_RESERVE = 5 * GIB
VIEW_TIMEOUT = 300


@dataclass(frozen=True, slots=True)
class Box:
    low: Vec3
    high: Vec3
    instance: int


@dataclass(frozen=True, slots=True)
class Scene:
    family: str
    boxes: tuple[Box, ...]
    palette: tuple[Vec3, ...]
    roughness: float
    texture_scale: float
    key_watts: float
    fill_watts: float


SCENES = (
    Scene(
        "convex",
        (Box((-0.14, -0.09, -0.11), (0.14, 0.09, 0.11), 1),),
        ((0.65, 0.16, 0.035),),
        0.38,
        9.0,
        65.0,
        24.0,
    ),
    Scene(
        "thin",
        (Box((-0.19, -0.012, -0.13), (0.19, 0.012, 0.13), 1),),
        ((0.22, 0.53, 0.06),),
        0.64,
        14.0,
        66.0,
        25.0,
    ),
    Scene(
        "multiple",
        (
            Box((-0.24, -0.05, -0.12), (-0.04, 0.085, 0.07), 1),
            Box((0.035, -0.037, -0.08), (0.20, 0.056, 0.13), 2),
        ),
        ((0.67, 0.25, 0.015), (0.07, 0.42, 0.57)),
        0.47,
        12.0,
        72.0,
        27.0,
    ),
    Scene(
        "concave",
        (
            Box((-0.18, -0.054, -0.15), (0.18, 0.055, -0.02), 1),
            Box((-0.18, -0.054, -0.02), (-0.047, 0.055, 0.17), 1),
        ),
        ((0.56, 0.07, 0.19),),
        0.46,
        11.0,
        69.0,
        26.0,
    ),
)
_SCENES = {row.family: row for row in SCENES}


def scene_for(family: str) -> Scene:
    require(family in _SCENES, "blender_unknown_scene_family")
    return _SCENES[family]


def vec(x) -> Vec3:
    return (x[0], x[1], x[2])


def dot(a: Vec3, b: Vec3) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def cross(a: Vec3, b: Vec3) -> Vec3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a: Vec3) -> Vec3:
    length = sqrt(dot(a, a))
    return vec(tuple(x / length for x in a))


def bounds(scene: Scene) -> tuple[Vec3, Vec3]:
    return (
        vec(tuple(min(box.low[i] for box in scene.boxes) for i in range(3))),
        vec(tuple(max(box.high[i] for box in scene.boxes) for i in range(3))),
    )


def authored_volume(scene: Scene) -> float:
    # The authored cells have disjoint interiors, including the two touching L cells.
    for left, right in product(scene.boxes, repeat=2):
        if left is not right:
            require(
                any(
                    a <= b or d <= c
                    for a, b, c, d in zip(left.high, right.low, left.low, right.high, strict=True)
                ),
                "blender_overlapping_authored_cells",
            )
    return sum(
        (box.high[0] - box.low[0]) * (box.high[1] - box.low[1]) * (box.high[2] - box.low[2])
        for box in scene.boxes
    )


@dataclass(frozen=True, slots=True)
class Mesh:
    instance: int
    vertices: tuple[Vec3, ...]
    quads: tuple[tuple[int, int, int, int], ...]


def mesh_for(scene: Scene) -> tuple[Mesh, ...]:
    """Triangular-ready manifold boundaries of the authored orthogonal cells."""
    coordinates = tuple(
        sorted({point[ax] for box in scene.boxes for point in (box.low, box.high)})
        for ax in range(3)
    )
    intervals = tuple(tuple(pairwise(axis)) for axis in coordinates)
    occupied = {}
    for index in product(*(range(len(axis)) for axis in intervals)):
        center = tuple(sum(intervals[axis][index[axis]]) / 2 for axis in range(3))
        for box in scene.boxes:
            if all(lo < x < hi for x, lo, hi in zip(center, box.low, box.high, strict=True)):
                occupied[index] = box.instance
    result = []
    for instance in sorted(set(occupied.values())):
        vertices = {}
        quads = []
        for cell, owner in occupied.items():
            if owner != instance:
                continue
            for axis, side in product(range(3), (-1, 1)):
                step = list(cell)
                step[axis] += side
                if occupied.get(tuple(step)) == instance:
                    continue
                u, v = (axis + 1) % 3, (axis + 2) % 3
                ring = [(0, 0), (1, 0), (1, 1), (0, 1)]
                if side < 0:
                    ring.reverse()
                face = []
                for i, j in ring:
                    corner = list(cell)
                    corner[axis] += int(side > 0)
                    corner[u] += i
                    corner[v] += j
                    vertex = vec(tuple(c[k] for c, k in zip(coordinates, corner, strict=True)))
                    face.append(vertices.setdefault(vertex, len(vertices)))
                quads.append(tuple(face))
        result.append(Mesh(instance, tuple(vertices), tuple(quads)))
    return tuple(result)


def verify_mesh(scene: Scene, meshes: tuple[Mesh, ...], *, volume_tolerance=1e-10) -> dict:
    total = 0.0
    for mesh in meshes:
        edges = Counter()
        for face in mesh.quads:
            edges.update(zip(face, (*face[1:], face[0]), strict=True))
            a, b, c, d = (mesh.vertices[idx] for idx in face)
            total += (dot(a, cross(b, c)) + dot(a, cross(c, d))) / 6
        require(
            bool(edges) and all(n == edges.get((b, a)) == 1 for (a, b), n in edges.items()),
            "blender_mesh_open",
        )
    expected = authored_volume(scene)
    require(abs(total - expected) < volume_tolerance, "blender_mesh_volume_mismatch")
    low, high = bounds(scene)
    return {
        "bounds_m": (low, high),
        "dimensions_m": tuple(b - a for a, b in zip(low, high, strict=True)),
        "analytic_volume_m3": expected,
        "mesh_volume_m3": total,
    }


def _local_pin(label: str, payload: object) -> ArtifactRef:
    return ArtifactRef(label, sha256(canonical(payload)).hexdigest())


def calibration(camera: RenderCamera) -> Calibration:
    i = camera.intrinsics
    return Calibration(i.grid, i.fx_px, i.fy_px, i.cx_px, i.cy_px, camera.pose)


def build_job(family: str, seed: int, renderer: dict) -> BlenderJob:
    scene = scene_for(family)
    require(type(seed) is int and 0 <= seed < 2**32, "invalid_render_seed")
    rng = Random(seed)
    offset = rng.uniform(-12, 12)
    session = Frame(scene.family, FrameKind.SESSION, LengthUnit.METRE)
    cameras = []
    for index, angle in enumerate((0, 60, 120, 180, 240, 300, 30, 210)):
        name = f"{family}-v{index:02d}"
        azimuth = radians(angle + offset)
        elevation = radians((15, 36, 24, 42)[index % 4] + rng.uniform(-2, 2))
        radius = 0.82
        origin = (
            radius * sin(azimuth) * cos(elevation),
            radius * sin(elevation),
            radius * cos(azimuth) * cos(elevation),
        )
        forward = unit(vec(tuple(-axis for axis in origin)))
        right = unit(cross(forward, (0.0, 1.0, 0.0)))
        down = cross(forward, right)
        rotation = tuple(zip(right, down, forward, strict=True))
        pose = CameraPose(
            Frame(name, FrameKind.CAMERA, LengthUnit.METRE), session, rotation, origin
        )
        c = (IMAGE_SIZE - 1) / 2
        template = Calibration(ImageGrid(IMAGE_SIZE, IMAGE_SIZE), FOCAL_PX, FOCAL_PX, c, c, pose)
        intrinsics = template.intrinsics(_local_pin(name, asdict(template)))
        cameras.append(RenderCamera(name, intrinsics, pose, index >= DISCLOSED_VIEWS))
    return BlenderJob(
        scene.family,
        _local_pin(f"scene-{scene.family}", asdict(scene)),
        _local_pin(
            "authored-asset-ledger",
            {"version": REGISTRY_VERSION, "scenes": [asdict(s) for s in SCENES]},
        ),
        _local_pin("renderer-profile", renderer),
        seed,
        tuple(cameras),
        DepthKind.CAMERA_Z,
        VIEW_TIMEOUT,
        MEMORY_LIMIT,
        OUTPUT_LIMIT,
    )


def project(camera: RenderCamera, point: Vec3) -> Vec3:
    relative = vec(tuple(a - b for a, b in zip(point, camera.pose.translation, strict=True)))
    right, down, forward = tuple(zip(*camera.pose.rotation, strict=True))
    x, y, z = dot(right, relative), dot(down, relative), dot(forward, relative)
    require(z > 0, "blender_projection_behind_camera")
    i = camera.intrinsics
    return i.cx_px + i.fx_px * x / z, i.cy_px + i.fy_px * y / z, z


def projection_anchors(scene: Scene) -> tuple[Vec3, ...]:
    return tuple(vec(p) for p in product(*zip(*bounds(scene), strict=True)))


def ray_hit(scene: Scene, camera: RenderCamera, u: int, v: int) -> tuple[int, float]:
    # Unnormalized direction has local camera-z component 1, so the slab parameter is metric z.
    i = camera.intrinsics
    ray = ((u - i.cx_px) / i.fx_px, (v - i.cy_px) / i.fy_px, 1.0)
    direction = vec(tuple(dot(row, ray) for row in camera.pose.rotation))
    near, label = float("inf"), 0
    for box in scene.boxes:
        start, end = 0.0, near
        for origin, step, low, high in zip(
            camera.pose.translation, direction, box.low, box.high, strict=True
        ):
            if abs(step) < 1e-12:
                if not low <= origin <= high:
                    end = -1.0
                    break
            else:
                a, b = sorted(((low - origin) / step, (high - origin) / step))
                start, end = max(start, a), min(end, b)
        if 0 < start <= end and start < near:
            near, label = start, box.instance
    return (label, near) if label else (0, 0.0)
