"""
FA-MONBV Research Lab
NBV-01: Reference Scene and 3D Geometry.

This module contains reference simulation data.

Never pass the complete ReferenceScene directly
to a viewpoint selection algorithm.
"""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
import trimesh as tm


# ============================================================
# 1. Experiment Configuration
# ============================================================

ASSET = "burger_cheese.glb"

SHA256 = (
    "d35653dac1b85c132870452bd44c30e53f"
    "cfa085d73523095d04fd75e4eb3bc3"
)

SOURCE = (
    "https://raw.githubusercontent.com/"
    "Papyszoo/CC0-Public-Domain-Models/"
    "main/packs/kenney-food-kit/models/"
    "burger_cheese/burger_cheese.glb"
)

FAMILY = "kenney-food-kit/burger_cheese"

SEED = 42

SAMPLES = 4096


# ============================================================
# 2. Coordinate System Transformation
# ============================================================

# CORE GEOMETRY
# Rotation around the X-axis by +90 degrees.
#
# Original coordinates: (x, y, z)
# Research coordinates: (x, -z, y)

Y_TO_Z = np.array([
    [1.0, 0.0,  0.0],
    [0.0, 0.0, -1.0],
    [0.0, 1.0,  0.0],
])


# ============================================================
# 3. Camera Representation
# ============================================================

@dataclass(frozen=True)
class Camera:
    """A fixed camera position and viewing direction."""

    name: str

    position: tuple[float, float, float]

    forward: tuple[float, float, float]


# ============================================================
# 4. Initial Camera Positions
# ============================================================

def camera_pair() -> tuple[Camera, Camera]:
    """
    Create two fixed cameras.

    Camera A:
        Azimuth = 0 degrees
        Elevation = 30 degrees

    Camera B:
        Azimuth = 90 degrees
        Elevation = 30 degrees

    Both cameras have unit distance from the origin.
    """

    # CORE MATHEMATICAL EQUATION
    # cos(30 degrees) = sqrt(3) / 2

    a = float(np.sqrt(3) / 2)

    camera_a = Camera(
        name="A",
        position=(a, 0.0, 0.5),
        forward=(-a, 0.0, -0.5),
    )

    camera_b = Camera(
        name="B",
        position=(0.0, a, 0.5),
        forward=(0.0, -a, -0.5),
    )

    return camera_a, camera_b


# ============================================================
# 5. Reference Scene Representation
# ============================================================

@dataclass
class ReferenceScene:
    """
    Complete geometry used by simulation and evaluation.

    This structure contains privileged reference information.
    """

    mesh: tm.Trimesh

    parts: dict[str, tuple[int, int]]

    center: np.ndarray

    scale: float

    points: np.ndarray

    face_ids: np.ndarray


# ============================================================
# 6. Geometric Normalization
# ============================================================

def normalize(
    vertices: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, float]:
    """
    Center the mesh at the origin and normalize its size.

    Returns:
        Normalized vertices.
        Original bounding-box center after axis conversion.
        Original maximum extent.
    """

    vertices = np.asarray(vertices, dtype=float)

    # Validate geometric input

    if (
        vertices.ndim != 2
        or vertices.shape[1] != 3
        or len(vertices) == 0
        or not np.isfinite(vertices).all()
    ):
        raise ValueError(
            "Expected a finite, nonempty N x 3 vertex array."
        )

    # CORE GEOMETRY
    # Calculate the bounding box

    minimum = vertices.min(axis=0)

    maximum = vertices.max(axis=0)

    # CORE MATHEMATICAL EQUATION
    # C = (P_min + P_max) / 2

    center = (minimum + maximum) / 2

    # CORE MATHEMATICAL EQUATION
    # s = max(P_max - P_min)

    dimensions = maximum - minimum

    scale = float(dimensions.max())

    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Invalid mesh extent.")

    # CORE MATHEMATICAL EQUATION
    # P_normalized = (P - C) / s

    normalized_vertices = (
        vertices - center
    ) / scale

    return normalized_vertices, center, scale


# ============================================================
# 7. Build Reference Scene
# ============================================================

def build_reference(
    path: Path,
    *,
    seed: int = SEED,
    count: int = SAMPLES,
) -> ReferenceScene:
    """
    Load the verified food asset.

    Apply component transformations.
    Convert the coordinate system.
    Normalize the mesh.
    Sample the surface.

    Reference geometry includes hidden and internal surfaces.
    """

    path = Path(path)

    # --------------------------------------------------------
    # 7.1 Validate input
    # --------------------------------------------------------

    if count <= 0:
        raise ValueError(
            "Sample count must be positive."
        )

    if sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError(
            "Unexpected GLB content. "
            "Check the reference asset."
        )

    # --------------------------------------------------------
    # 7.2 Load existing 3D model
    # --------------------------------------------------------

    scene = tm.load_scene(
        path,
        process=False,
    )

    parts = {}

    meshes = []

    start = 0

    # --------------------------------------------------------
    # 7.3 Extract food components
    # --------------------------------------------------------

    for node in sorted(scene.graph.nodes_geometry):

        pose, geometry = scene.graph[node]

        part = scene.geometry[geometry].copy()

        # CORE GEOMETRY
        # Transform local coordinates into world coordinates

        part.apply_transform(pose)

        # Convert textures for visualization

        if part.visual.kind == "texture":
            part.visual = part.visual.to_color()

        # Preserve component-to-face relationships

        end = start + len(part.faces)

        parts[node] = (start, end)

        start = end

        meshes.append(part)

    # --------------------------------------------------------
    # 7.4 Combine food components
    # --------------------------------------------------------

    mesh = tm.util.concatenate(meshes)

    # --------------------------------------------------------
    # 7.5 Convert coordinate system
    # --------------------------------------------------------

    # CORE MATHEMATICAL EQUATION
    # P_rotated = P @ R.T

    rotated_vertices = mesh.vertices @ Y_TO_Z.T

    # --------------------------------------------------------
    # 7.6 Normalize the geometry
    # --------------------------------------------------------

    xyz, center, scale = normalize(
        rotated_vertices
    )

    mesh.vertices = xyz

    # --------------------------------------------------------
    # 7.7 Validate triangle areas
    # --------------------------------------------------------

    if (
        len(mesh.faces) == 0
        or not np.isfinite(mesh.area_faces).all()
        or (mesh.area_faces <= 0).any()
    ):
        raise ValueError("Invalid triangles.")

    # --------------------------------------------------------
    # 7.8 Surface Sampling
    # --------------------------------------------------------

    # REFERENCE DATA ONLY
    #
    # P(F_i) = Area(F_i) / Total Area
    #
    # Sampling includes internal and hidden surfaces.

    points, ids = tm.sample.sample_surface(
        mesh,
        count,
        seed=seed,
    )

    # --------------------------------------------------------
    # 7.9 Return complete reference scene
    # --------------------------------------------------------

    return ReferenceScene(
        mesh=mesh,
        parts=parts,
        center=center,
        scale=scale,
        points=points,
        face_ids=ids,
    )