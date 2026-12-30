"""NBV-03. Offline reference only. Never import this in a policy."""
import numpy as np
from trimesh.ray.ray_triangle import RayMeshIntersector

from fa_monbv.geometry.views import candidates, pose, project
from fa_monbv.mathematics.coverage import coverage, reference_gain


def protocol():
    grid = candidates(32, high=80, rings=4)
    return np.vstack([grid, [0., 90.]])


def sample_weights(mesh, face_ids):
    """Correct exact duplicate triangles after area-proportional sampling."""
    _, vertex = np.unique(mesh.vertices, axis=0, return_inverse=True)
    keys = np.sort(vertex.ravel()[mesh.faces], axis=1)
    _, group, counts = np.unique(
        keys, axis=0, return_inverse=True, return_counts=True
    )
    return 1.0 / counts[group.ravel()[face_ids]]


def trace(scene, az, el, radius=1.0, hfov=70.0, eps=1e-6):
    if not np.isfinite(eps) or eps <= 0:
        raise ValueError("Invalid tolerance")
    c, r = pose(az, el, radius)
    _, frame = project(scene.points, c, r, hfov=hfov)
    visible = np.zeros_like(frame)
    ids = np.flatnonzero(frame)
    if not ids.size:
        return frame, visible

    p = scene.points[ids]
    delta = p - c
    direction = delta / np.linalg.norm(delta, axis=1, keepdims=True)
    hits, ray, _ = RayMeshIntersector(scene.mesh).intersects_location(
        np.broadcast_to(c, p.shape), direction, multiple_hits=False
    )
    if not np.array_equal(np.sort(ray), np.arange(len(ids))) or not np.isfinite(hits).all():
        raise RuntimeError("Unresolved surface rays")
    visible[ids[ray]] = np.linalg.norm(hits - p[ray], axis=1) <= eps
    return frame, visible


def fixed_target(masks):
    if masks.ndim != 2 or masks.dtype != np.bool_ or not masks.any():
        raise ValueError("Expected a nonempty reachable surface")
    return masks.any(axis=0)


def measure(seen, view, omega, weights):
    if not (seen.shape == view.shape == omega.shape == weights.shape):
        raise ValueError("Shape mismatch")
    if omega.dtype != np.bool_ or omega.ndim != 1 or not omega.any():
        raise ValueError("Invalid target")
    a, b, w = seen[omega], view[omega], weights[omega]
    before = coverage(a, w)
    gain = reference_gain(a, b, w)
    after = coverage(a | b, w)
    return before, gain, after


def audit_step(choose, poses, history, masks, weights):
    """A policy sees public poses and accepted indices only."""
    public = tuple((float(az), float(el)) for az, el in poses)
    history = tuple(history)
    n = len(public)
    if any(type(i) is not int or not 0 <= i < n for i in history):
        raise ValueError("Invalid history")
    j = choose(public, history)
    if type(j) is not int or not 0 <= j < n or len(masks) != n:
        raise ValueError("Invalid view or reference")
    omega = fixed_target(masks)
    seen = masks[list(history)].any(axis=0)
    return j, measure(seen, masks[j], omega, weights)