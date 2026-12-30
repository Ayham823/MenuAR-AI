"""
FA-MONBV Research Lab
NBV-01: Mathematical and geometric validation.
"""

from pathlib import Path

import numpy as np
import pytest

from fa_monbv.simulation import reference_scene as ref


# ============================================================
# 1. Reference Scene Fixture
# ============================================================

@pytest.fixture(scope="module")
def scene():

    path = (
        Path(__file__).resolve().parents[1]
        / "workspace"
        / "assets"
        / ref.ASSET
    )

    if not path.is_file():
        pytest.skip(
            "Local CC0 asset missing. "
            "Run the scene experiment before acceptance."
        )

    return ref.build_reference(path)


# ============================================================
# 2. Rotation Matrix Validation
# ============================================================

def test_rotation_is_right_handed():

    rotation = ref.Y_TO_Z

    # R.T @ R = I

    np.testing.assert_allclose(
        rotation.T @ rotation,
        np.eye(3),
        atol=1e-12,
    )

    # det(R) = 1

    assert np.linalg.det(rotation) == pytest.approx(
        1.0
    )

    # Positive Y becomes positive Z

    np.testing.assert_allclose(
        rotation @ [0, 1, 0],
        [0, 0, 1],
    )


# ============================================================
# 3. Normalization and Inverse Transformation
# ============================================================

def test_proportions_and_inverse():

    vertices = np.array([
        [3, -5, 0],
        [7, -3, 1],
        [4, -4, 0.25],
    ])

    normalized, center, scale = ref.normalize(
        vertices
    )

    # Verify normalized dimensions

    np.testing.assert_allclose(
        np.ptp(normalized, axis=0),
        [1.0, 0.5, 0.25],
    )

    # Inverse transformation

    restored = normalized * scale + center

    np.testing.assert_allclose(
        restored,
        vertices,
    )

    # Invariance to translation and positive scaling

    transformed_vertices = 4 * vertices + 10

    transformed_normalized = ref.normalize(
        transformed_vertices
    )[0]

    np.testing.assert_allclose(
        transformed_normalized,
        normalized,
    )


# ============================================================
# 4. Invalid Geometric Inputs
# ============================================================

@pytest.mark.parametrize(
    "bad",
    [
        [],
        [[0, 0, 0]],
        [[0, 0, np.nan]],
        [[1, 2]],
    ],
)
def test_reject_invalid_vertices(bad):

    with pytest.raises(ValueError):

        ref.normalize(
            np.asarray(bad)
        )


# ============================================================
# 5. Camera Position Validation
# ============================================================

def test_two_fixed_poses():

    camera_a, camera_b = ref.camera_pair()

    for camera in (camera_a, camera_b):

        position = np.array(camera.position)

        # Camera distance from the origin must be 1

        assert np.linalg.norm(
            position
        ) == pytest.approx(1.0)

        # Camera must point toward the origin

        np.testing.assert_allclose(
            position + camera.forward,
            np.zeros(3),
            atol=1e-12,
        )

    # Dot product between both camera positions

    dot_product = np.dot(
        camera_a.position,
        camera_b.position,
    )

    assert dot_product == pytest.approx(0.25)


# ============================================================
# 6. Food Mesh and Component Validation
# ============================================================

def test_asset_mesh_and_transforms(scene):

    mesh = scene.mesh

    # Verify expected model geometry

    assert len(mesh.vertices) == 404

    assert len(mesh.faces) == 226

    assert set(scene.parts) == {
        "bun-top",
        "bun-bottom",
        "patty",
        "cheese",
    }

    # The bounding box must be centered at the origin

    np.testing.assert_allclose(
        mesh.bounds.mean(axis=0),
        np.zeros(3),
        atol=1e-8,
    )

    # Maximum dimension must equal 1

    assert mesh.extents.max() == pytest.approx(1.0)

    def height(part):

        start, stop = scene.parts[part]

        return mesh.triangles[
            start:stop, :, 2
        ].mean()

    # Verify component arrangement

    assert (
        height("bun-bottom")
        < height("patty")
        < height("bun-top")
    )

    assert (
        height("bun-bottom")
        < height("cheese")
        < height("bun-top")
    )


# ============================================================
# 7. Surface Sampling Validation
# ============================================================

def test_points_on_source_triangles(scene):

    ids = scene.face_ids

    assert scene.points.shape == (4096, 3)

    # All face IDs must refer to existing triangles

    assert (
        (ids >= 0)
        & (ids < len(scene.mesh.faces))
    ).all()

    normals = scene.mesh.face_normals[ids]

    # Unit normal vectors

    np.testing.assert_allclose(
        np.linalg.norm(normals, axis=1),
        1.0,
        atol=1e-10,
    )

    triangles = scene.mesh.triangles[ids]

    # --------------------------------------------------------
    # CORE MATHEMATICAL TEST
    # Every sampled point must lie on its triangle plane.
    #
    # (P - A) dot n = 0
    # --------------------------------------------------------

    offsets = scene.points - triangles[:, 0]

    plane_errors = (
        offsets * normals
    ).sum(axis=1)

    assert np.max(
        np.abs(plane_errors)
    ) < 1e-10

    # --------------------------------------------------------
    # CORE MATHEMATICAL TEST
    # Every sampled point must be inside its triangle.
    # --------------------------------------------------------

    for i in range(3):

        edge = (
            triangles[:, (i + 1) % 3]
            - triangles[:, i]
        )

        point_vector = (
            scene.points - triangles[:, i]
        )

        inside = np.cross(
            edge,
            point_vector,
        )

        orientation = (
            inside * normals
        ).sum(axis=1)

        assert np.all(
            orientation >= -1e-10
        )


# ============================================================
# 8. Reproducibility Validation
# ============================================================

def test_repeatable_sampling(scene):

    path = (
        Path(__file__).resolve().parents[1]
        / "workspace"
        / "assets"
        / ref.ASSET
    )

    repeated = ref.build_reference(path)

    # Same triangles must be selected

    np.testing.assert_array_equal(
        scene.face_ids,
        repeated.face_ids,
    )

    # Same surface points must be generated

    np.testing.assert_allclose(
        scene.points,
        repeated.points,
        rtol=0,
        atol=1e-12,
    )