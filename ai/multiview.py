"""Bounded calibrated feature matching and sparse scene-space reconstruction."""

from dataclasses import dataclass
from math import isfinite
from random import Random

import torch
from torch.nn import functional

from ai.contracts.core import ArtifactRef, require
from ai.contracts.spatial import CameraPose, Frame, FrameKind, LengthUnit, PinholeIntrinsics
from ai.sparse_geometry import SparsePoint

Pixel = tuple[float, float]
MAX_FEATURES = 256
MIN_PARALLAX_COS = 0.99985


@dataclass(frozen=True, slots=True)
class CalibratedImage:
    identifier: str
    source: ArtifactRef
    intrinsics: PinholeIntrinsics

    def normalized(self, pixels):
        grid = self.intrinsics.grid
        valid = all(
            isfinite(x) and isfinite(y) and 0 <= x < grid.width_px and 0 <= y < grid.height_px
            for x, y in pixels
        )
        require(valid, "feature outside calibrated image")
        return _tensor([self.intrinsics.unproject_z(x, y, 1.0)[:2] for x, y in pixels])


@dataclass(frozen=True, slots=True)
class CloudTrack:
    pixels: tuple[Pixel, ...]
    point: SparsePoint


@dataclass(frozen=True, slots=True)
class SparseCloud:
    images: tuple[CalibratedImage, ...]
    poses: tuple[CameraPose, ...]
    tracks: tuple[CloudTrack, ...]

    def ply(self) -> bytes:
        header = (
            "ply\nformat ascii 1.0\ncomment MenuAR calibrated sparse scene units\n"
            f"element vertex {len(self.tracks)}\n"
            "property double x\nproperty double y\nproperty double z\nend_header\n"
        )
        rows = (" ".join(format(x, ".12g") for x in t.point.position) for t in self.tracks)
        return (header + "\n".join(rows) + "\n").encode("ascii")


def _tensor(values):
    return torch.tensor(values, dtype=torch.float64, device="cpu")


def _features(image):
    require(
        isinstance(image, torch.Tensor)
        and image.device.type == "cpu"
        and image.ndim == 2
        and all(24 <= n <= 1024 for n in image.shape),
        "expected a bounded grayscale CPU raster",
    )
    gray = image.detach().float()
    require(
        bool(torch.isfinite(gray).all() & (gray >= 0).all() & (gray <= 1).all()),
        "expected finite intensities in [0, 1]",
    )
    dx = gray[1:-1, 2:] - gray[1:-1, :-2]
    dy = gray[2:, 1:-1] - gray[:-2, 1:-1]
    xx, yy, xy = functional.avg_pool2d(
        torch.stack((dx.square(), dy.square(), dx * dy)), 3, stride=1, padding=1
    )
    response = xx * yy - xy.square() - 0.04 * (xx + yy).square()
    maxima = functional.max_pool2d(response[None], 7, stride=1, padding=3)[0]
    selection = ((response == maxima) & (response > 1e-7))[3:-3, 3:-3]
    locations = selection.nonzero()
    if not len(locations):
        return (), torch.empty((0, 81))
    y, x = locations.T + 3
    order = response[y, x].argsort(descending=True, stable=True)[:MAX_FEATURES]
    y, x = y[order] + 1, x[order] + 1
    offsets = torch.arange(-4, 5)
    blocks = gray[y[:, None, None] + offsets[:, None], x[:, None, None] + offsets].flatten(1)
    centered = blocks - blocks.mean(dim=1, keepdim=True)
    descriptors = functional.normalize(centered, dim=1)
    return tuple((float(u), float(v)) for u, v in zip(x, y, strict=True)), descriptors


def match_features(first, second) -> tuple[tuple[Pixel, Pixel], ...]:
    """Match distinct Harris corners by mutual normalized patch distance and ambiguity."""
    left, a = _features(first)
    right, b = _features(second)
    if min(len(left), len(right)) < 2:
        return ()
    scores = torch.cdist(a, b).square()
    distances, indexes = scores.topk(2, dim=1, largest=False)
    back = scores.argmin(dim=0)
    return tuple(
        (left[i], right[j])
        for i, j in enumerate(indexes[:, 0].tolist())
        if float(distances[i, 0]) < 0.64 * float(distances[i, 1]) and int(back[j]) == i
    )


def _homogeneous(points):
    return functional.pad(points, (0, 1), value=1)


def _null_vector(design, rank):
    _, values, right = torch.linalg.svd(design, full_matrices=design.shape[0] < design.shape[1])
    if float(values[rank - 1]) <= 1e-9 * float(values[0]):
        return None
    return right[-1]


def _robust(data, sample_size, fit, errors, limit, seed):
    rng = Random(seed)
    best, score = None, (0, float("-inf"))
    for _ in range(128):
        indexes = rng.sample(range(len(data[0])), sample_size)
        model = fit(*[row[indexes] for row in data])
        if model is None:
            continue
        residual = errors(model, *data)
        accepted = residual <= limit
        score_now = int(accepted.sum()), -float(residual[accepted].sum())
        if score_now > score:
            best, score = accepted, score_now
    require(
        best is not None and score[0] >= max(sample_size, (len(data[0]) + 1) // 2),
        "insufficient geometrically consistent observations",
    )
    refined = fit(*[row[best] for row in data])
    require(refined is not None, "degenerate inlier geometry")
    accepted = errors(refined, *data) <= limit
    require(
        int(accepted.sum()) >= max(sample_size, (len(data[0]) + 1) // 2),
        "consensus did not survive refinement",
    )
    return refined, accepted


def _essential(a, b):
    design = (b[:, :, None] * a[:, None, :]).reshape(-1, 9)
    vector = _null_vector(design, 8)
    if vector is None:
        return None
    u, singular, vh = torch.linalg.svd(vector.reshape(3, 3))
    singular[:2] = singular[:2].mean()
    singular[2] = 0
    return u @ torch.diag(singular) @ vh


def _epipolar(e, a, b):
    right = a @ e.T
    left = b @ e
    den = right[:, :2].square().sum(1) + left[:, :2].square().sum(1)
    return ((b * right).sum(1)).abs() / den.clamp_min(1e-15).sqrt()


def _projection(pose):
    rotation = _tensor(pose.rotation).T
    return torch.column_stack((rotation, -rotation @ _tensor(pose.translation)))


def _project(camera, points):
    result = _homogeneous(points) @ camera.T
    return result[:, :2] / result[:, 2:3], result[:, 2]


def _triangulated(cameras, pixels):
    rows = [xy[:, :, None] * cam[2] - cam[:2] for cam, xy in zip(cameras, pixels, strict=True)]
    _, _, vh = torch.linalg.svd(torch.cat(rows, dim=1), full_matrices=False)
    x = vh[:, -1]
    return x[:, :3] / x[:, 3:4]


def _pose(image, frame, world_to_camera, shift):
    orientation = world_to_camera.T
    return CameraPose(
        Frame(image.identifier, FrameKind.CAMERA, LengthUnit.SCENE),
        frame,
        tuple(map(tuple, orientation.tolist())),
        tuple((-orientation @ shift).tolist()),
    )


def _recover_pair(e, a, b, right, first):
    u, _, vh = torch.linalg.svd(e)
    u[:, -1] *= torch.linalg.det(u)
    vh[-1] *= torch.linalg.det(vh)
    turn = _tensor(((0, -1, 0), (1, 0, 0), (0, 0, 1)))
    left_camera = _projection(first)
    candidates = []
    for rotation in (u @ turn @ vh, u @ turn.T @ vh):
        for shift in (u[:, 2], -u[:, 2]):
            pose = _pose(right, first.session, rotation @ _tensor(first.rotation).T, shift)
            camera = _projection(pose)
            x = _triangulated((left_camera, camera), (a[:, :2], b[:, :2]))
            positive = (_project(left_camera, x)[1] > 0) & (_project(camera, x)[1] > 0)
            candidates.append((int(positive.sum()), pose))
    candidates.sort(key=lambda row: row[0], reverse=True)
    count, pose = candidates[0]
    require(count > len(a) // 2 and count > candidates[1][0], "ambiguous relative camera pose")
    return pose


def _verified_tracks(images, poses, pixels, threshold):
    normal = tuple(image.normalized(xy) for image, xy in zip(images, pixels, strict=True))
    cameras = tuple(_projection(pose) for pose in poses)
    points = _triangulated(cameras, normal)
    rays = [functional.normalize(points - _tensor(pose.translation), dim=1) for pose in poses]
    accepted = (rays[0] * rays[1]).sum(1) < MIN_PARALLAX_COS
    errors = []
    for image, cam, expected in zip(images, cameras, normal, strict=True):
        coordinates, depth = _project(cam, points)
        scale = _tensor((image.intrinsics.fx_px, image.intrinsics.fy_px))
        err = torch.linalg.vector_norm((coordinates - expected) * scale, dim=1)
        accepted &= (depth > 0) & (err <= threshold)
        errors.append(err)
    originals = tuple(image.source for image in images)
    calibration = tuple(image.intrinsics.calibration for image in images)
    return {
        i: CloudTrack(
            tuple(view[i] for view in pixels),
            SparsePoint(
                poses[0].session,
                tuple(points[i].tolist()),
                originals,
                calibration,
                tuple(float(err[i]) for err in errors),
            ),
        )
        for i in accepted.nonzero().flatten().tolist()
    }


def _distinct(images):
    require(len({x.identifier for x in images}) == len(images), "duplicate image identifier")
    require(len({x.source.sha256 for x in images}) == len(images), "duplicate image content")


def _threshold(value):
    require(isfinite(value) and 0 < value <= 4, "invalid reprojection threshold")


def reconstruct_pair(
    first, second, matches, *, session_id: str, threshold_px: float = 2.0, seed: int = 0
) -> SparseCloud:
    """Recover a calibrated pose and cloud with a unit first baseline and arbitrary scale."""
    _threshold(threshold_px)
    _distinct((first, second))
    require(8 <= len(matches) <= MAX_FEATURES, "pair requires 8–256 independent matches")
    left, right = zip(*matches, strict=True)
    require(len(set(left)) == len(left) and len(set(right)) == len(right), "duplicate matches")
    a, b = _homogeneous(first.normalized(left)), _homogeneous(second.normalized(right))
    focal = max(
        first.intrinsics.fx_px,
        first.intrinsics.fy_px,
        second.intrinsics.fx_px,
        second.intrinsics.fy_px,
    )
    e, accepted = _robust((a, b), 8, _essential, _epipolar, threshold_px / focal, seed)
    frame = Frame(session_id, FrameKind.SESSION, LengthUnit.SCENE)
    # The first camera looks along session -Z with +Y up. A half turn preserves handedness.
    anchor = _pose(first, frame, _tensor(((1, 0, 0), (0, -1, 0), (0, 0, -1))), _tensor((0, 0, 0)))
    pose = _recover_pair(e, a[accepted], b[accepted], second, anchor)
    indexes = accepted.nonzero().flatten().tolist()
    pixels = tuple(tuple(view[i] for i in indexes) for view in (left, right))
    tracks = _verified_tracks((first, second), (anchor, pose), pixels, threshold_px)
    require(len(tracks) >= 8, "insufficient positive-depth tracks with usable parallax")
    return SparseCloud((first, second), (anchor, pose), tuple(tracks.values()))


def _resection(points, pixels):
    xyz = _homogeneous(points)
    zeros = torch.zeros_like(xyz)
    row_x = torch.column_stack((xyz, zeros, -xyz * pixels[:, 0:1]))
    row_y = torch.column_stack((zeros, xyz, -xyz * pixels[:, 1:2]))
    vector = _null_vector(torch.cat((row_x, row_y)), 11)
    if vector is None:
        return None
    p = vector.reshape(3, 4)
    p = p * torch.linalg.det(p[:, :3]).sign()
    u, scale, vh = torch.linalg.svd(p[:, :3])
    if float(scale.min()) < 1e-9:
        return None
    return torch.column_stack((u @ vh, p[:, 3] / scale.mean()))


def _resection_error(camera, points, expected):
    pixels, depth = _project(camera, points)
    return torch.where(depth > 0, torch.linalg.vector_norm(pixels - expected, dim=1), torch.inf)


def refine_cloud(cloud, image, observations, *, threshold_px: float = 2.0, seed: int = 0):
    """Register one additional view, refining only tracks verified in all three images."""
    _threshold(threshold_px)
    require(len(cloud.images) == 2, "increment requires a two-view base cloud")
    images = (*cloud.images, image)
    _distinct(images)
    require(6 <= len(observations) <= MAX_FEATURES, "increment requires 6–256 track matches")
    indices, current = zip(*observations, strict=True)
    require(
        len(set(indices)) == len(indices)
        and len(set(current)) == len(current)
        and all(type(i) is int and 0 <= i < len(cloud.tracks) for i in indices),
        "increment requires distinct existing tracks and pixels",
    )
    world = _tensor([cloud.tracks[i].point.position for i in indices])
    normalized = image.normalized(current)
    focal = max(image.intrinsics.fx_px, image.intrinsics.fy_px)
    camera, accepted = _robust(
        (world, normalized), 6, _resection, _resection_error, threshold_px / focal, seed
    )
    pose = _pose(image, cloud.poses[0].session, camera[:, :3], camera[:, 3])
    poses = (*cloud.poses, pose)
    selected = accepted.nonzero().flatten().tolist()
    seen = [indices[x] for x in selected]
    pixels = (
        tuple(cloud.tracks[k].pixels[0] for k in seen),
        tuple(cloud.tracks[k].pixels[1] for k in seen),
        tuple(current[x] for x in selected),
    )
    verified = _verified_tracks(images, poses, pixels, threshold_px)
    require(len(verified) >= 6, "increment failed three-view verification")
    tracks = list(cloud.tracks)
    for offset, track in verified.items():
        tracks[seen[offset]] = track
    return SparseCloud(images, poses, tuple(tracks))
