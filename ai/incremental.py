"""Bounded CPU camera registration, track growth and local bundle refinement."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import cos, dist, radians, sin

import torch
from torch.nn import functional

from ai.contracts.core import ContractError, require
from ai.multiview import (
    MAX_FEATURES,
    CloudTrack,
    SparseCloud,
    _distinct,
    _features,
    _match,
    _pose,
    _projection,
    _resection,
    _resection_error,
    _robust,
    _tensor,
    _threshold,
    _verified_tracks,
    reconstruct_pair,
)

MAX_VIEWS = 8
MAX_TRACKS = 512
FEATURE_PROFILE = "harris-normalized-gradient-small-affine-v1"


@dataclass(frozen=True, slots=True)
class Increment:
    cloud: SparseCloud
    pose_candidates: int
    extended_tracks: int
    new_tracks: int
    rejected_observations: int
    bundle_cost_before: float | None
    bundle_cost_after: float | None


def describe(image):
    """Use lightly smoothed local gradients and a bounded bank of patch warps."""
    pixels, _ = _features(image)
    if not pixels:
        return pixels, torch.empty((5, 0, 81))
    gray = functional.avg_pool2d(image.detach().float()[None, None], 3, 1, 1)
    dx = (gray[:, :, 1:-1, 2:] - gray[:, :, 1:-1, :-2]).squeeze()
    dy = (gray[:, :, 2:, 1:-1] - gray[:, :, :-2, 1:-1]).squeeze()
    planes = functional.pad(torch.stack((gray[0, 0, 1:-1, 1:-1], dx, dy))[None], (1,) * 4)
    steps = torch.arange(-4, 5, dtype=torch.float32)
    y, x = torch.meshgrid(steps, steps, indexing="ij")
    grid = torch.stack((x, y), dim=-1).reshape(81, 2)
    locations = torch.tensor(pixels, dtype=torch.float32)
    w, h = image.shape[1], image.shape[0]
    norms = torch.tensor((w - 1, h - 1), dtype=torch.float32)
    variants = []
    for angle, zoom in ((0, 1), (-15, 1), (15, 1), (0, 0.8), (0, 1.25)):
        c, s = cos(radians(angle)), sin(radians(angle))
        turn = torch.tensor(((c, -s), (s, c)), dtype=torch.float32)
        sample = locations[:, None] + (grid @ turn.T) * zoom
        patch = functional.grid_sample(
            planes, (2 * sample / norms - 1)[None], align_corners=True, padding_mode="border"
        )[0].transpose(0, 1)
        intensity = patch[:, 0] - patch[:, 0].mean(dim=1, keepdim=True)
        gradient = (patch[:, 1:].transpose(1, 2) @ turn).flatten(1)
        descriptor = torch.cat(
            (functional.normalize(intensity, dim=1), functional.normalize(gradient, dim=1)), dim=1
        )
        variants.append(functional.normalize(descriptor, dim=1))
    return pixels, torch.stack(variants)


def match_descriptors(first, second):
    left, a = first
    right, b = second
    if min(len(left), len(right)) < 2:
        return ()
    scores = torch.minimum(
        torch.cdist(a[:1], b).square().amin(0), torch.cdist(a, b[:1]).square().amin(0)
    )
    return _match(scores, left, right)


def _fit_track(images, poses, views, pixels, threshold):
    fit = _verified_tracks(
        tuple(images[k] for k in views),
        tuple(poses[k] for k in views),
        tuple((pixel,) for pixel in pixels),
        threshold,
    ).get(0)
    if fit is None:
        return None
    implicit = tuple(range(len(views)))
    return CloudTrack(pixels, fit.point, () if views == implicit else views)


def _bundle_camera(cloud, image, camera, assignments, threshold):
    """Jointly update the latest pose and a small point window, holding older cameras fixed."""
    window = assignments[:20]
    if len(window) < 6:
        return camera, None, None
    world = _tensor([cloud.tracks[i].point.position for i, _ in window])
    camera_ids, point_ids, targets, focals = [], [], [], []
    for index, (track_index, newest) in enumerate(window):
        track = cloud.tracks[track_index]
        for k, xy in zip((*track.views, len(cloud.images)), (*track.pixels, newest), strict=True):
            view = (*cloud.images, image)[k]
            camera_ids.append(k)
            point_ids.append(index)
            targets.append(view.intrinsics.unproject_z(*xy, 1)[:2])
            focals.append((view.intrinsics.fx_px, view.intrinsics.fy_px))
    fixed = torch.stack([_projection(pose) for pose in cloud.poses])
    target, focal = _tensor(targets), _tensor(focals)

    def moved(params):
        x, y, z = params[:3]
        zero = x * 0
        twist = torch.stack((zero, -z, y, z, zero, -x, -y, x, zero)).reshape(3, 3)
        turn = torch.linalg.matrix_exp(twist)
        return torch.column_stack((turn @ camera[:, :3], turn @ camera[:, 3] + params[3:6]))

    def residual(params):
        cameras = torch.cat((fixed, moved(params)[None]))[camera_ids]
        points = (world + params[6:].reshape_as(world))[point_ids]
        projected = (cameras[:, :, :3] @ points[:, :, None]).squeeze(2) + cameras[:, :, 3]
        xy = projected[:, :2] / projected[:, 2:3].clamp_min(1e-6)
        return ((xy - target) * focal).flatten()

    def cost(res):
        absolute = res.abs()
        return float(
            torch.where(
                absolute <= threshold, res.square(), threshold * (2 * absolute - threshold)
            ).mean()
        )

    params = _tensor([0.0] * (6 + 3 * len(window)))
    initial = best = cost(residual(params))
    if initial <= 1e-14:
        return camera, initial, initial
    for _ in range(3):
        error = residual(params)
        jacobian = torch.autograd.functional.jacobian(residual, params, vectorize=True)
        weights = (threshold / error.abs().clamp_min(threshold)).sqrt()
        design = jacobian * weights[:, None]
        normal = design.T @ design + torch.eye(len(params), dtype=design.dtype) * 0.01
        step, info = torch.linalg.solve_ex(normal, -design.T @ (weights * error))
        if int(info) or not bool(torch.isfinite(step).all()):
            break
        trial = params + step.clamp(-0.04, 0.04)
        score = cost(residual(trial))
        if score >= best or not bool(torch.isfinite(trial).all()):
            break
        params, best = trial, score
    return moved(params), initial, best


def extend_cloud(
    cloud, image, observations, *, novel=(), threshold_px=2.0, seed=0, adjust=True
) -> Increment:
    """Register one new view and accept only tracks which reproject in every cited view."""
    _threshold(threshold_px)
    n = len(cloud.images)
    require(2 <= n < MAX_VIEWS, "increment requires a bounded prior cloud")
    images = (*cloud.images, image)
    _distinct(images)
    require(6 <= len(observations) <= MAX_FEATURES, "increment requires 6–256 track matches")
    require(len(novel) <= MAX_FEATURES, "too many novel tracks")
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
    inliers = tuple(observations[i] for i in accepted.nonzero().flatten().tolist())

    def validate(matrix):
        pose = _pose(image, cloud.poses[0].session, matrix[:, :3], matrix[:, 3])
        poses = (*cloud.poses, pose)
        updates = {}
        for i, pixel in inliers:
            prior = cloud.tracks[i]
            fit = _fit_track(images, poses, (*prior.views, n), (*prior.pixels, pixel), threshold_px)
            if fit:
                updates[i] = fit
        return poses, updates

    poses, updates = validate(camera)
    require(
        all(dist(poses[-1].translation, old.translation) > 1e-3 for old in cloud.poses),
        "increment has no distinct camera centre",
    )
    require(len(updates) >= 6, "increment failed multi-view verification")
    before = after = None
    if adjust:
        matrix, before, after = _bundle_camera(
            cloud, image, camera, tuple(row for row in inliers if row[0] in updates), threshold_px
        )
        if before is not None and after < before:
            moved_poses, moved_updates = validate(matrix)

            def residual(items):
                return sum(error**2 for i in updates for error in items[i].point.reprojection_px)

            if (
                updates.keys() <= moved_updates.keys()
                and residual(moved_updates) < residual(updates)
                and all(
                    dist(moved_poses[-1].translation, old.translation) > 1e-3 for old in cloud.poses
                )
            ):
                poses, updates = moved_poses, moved_updates
            else:
                after = before

    tracks = [updates.get(i, t) for i, t in enumerate(cloud.tracks)]
    occupied = {(k, xy) for t in tracks for k, xy in zip(t.views, t.pixels, strict=True)}
    occupied.update((n, xy) for xy in current)
    rejected = len(observations) - len(updates)
    for pixel, previous in novel:
        views, xy = zip(*previous, (n, pixel), strict=True)
        require(
            len(views) >= 2
            and tuple(sorted(set(views))) == views
            and all(type(i) is int and 0 <= i <= n for i in views),
            "invalid novel track support",
        )
        support = set(zip(views, xy, strict=True))
        fit = None
        if len(tracks) < MAX_TRACKS and not support & occupied:
            fit = _fit_track(images, poses, views, xy, threshold_px)
        if fit is None:
            rejected += 1
        else:
            tracks.append(fit)
            occupied.update(support)
    return Increment(
        SparseCloud(images, poses, tuple(tracks)),
        len(observations),
        len(updates),
        len(tracks) - len(cloud.tracks),
        rejected,
        before,
        after,
    )


def reconstruct_sequence(images, rasters, *, session_id, threshold_px=2.0, rejected=None):
    """Start with an overlapping pair; grow from matches across all preceding views."""
    require(2 <= len(images) == len(rasters) <= MAX_VIEWS, "expected two to eight calibrated views")
    _distinct(images)
    for image, raster in zip(images, rasters, strict=True):
        grid = image.intrinsics.grid
        require(
            raster.shape == (grid.height_px, grid.width_px), "image and calibration grids differ"
        )
    descriptors = tuple(describe(raster) for raster in rasters)
    cloud = reconstruct_pair(
        *images[:2],
        match_descriptors(*descriptors[:2]),
        session_id=session_id,
        threshold_px=threshold_px,
    )
    snapshots = [Increment(cloud, 0, 0, len(cloud.tracks), 0, None, None)]
    active = [0, 1]
    for n in range(2, len(images)):
        tracks = {
            (k, xy): i
            for i, track in enumerate(cloud.tracks)
            for k, xy in zip(track.views, track.pixels, strict=True)
        }
        known = defaultdict(Counter)
        novel = defaultdict(list)
        for k, original in enumerate(active):
            for earlier, current in match_descriptors(descriptors[original], descriptors[n]):
                index = tracks.get((k, earlier))
                if index is None:
                    novel[current].append((k, earlier))
                else:
                    known[current][index] += 1
        winners = []
        conflicts = 0
        for pixel, votes in known.items():
            ranked = votes.most_common(2)
            if len(ranked) == 2 and ranked[0][1] == ranked[1][1]:
                conflicts += 1
            else:
                index, count = ranked[0]
                winners.append((count, index, pixel))
        chosen = {}
        for _, index, pixel in sorted(winners, key=lambda row: (-row[0], row[1], row[2])):
            if index in chosen:
                conflicts += 1
            else:
                chosen[index] = pixel
        try:
            result = extend_cloud(
                cloud,
                images[n],
                tuple(chosen.items()),
                novel=tuple(
                    (pixel, tuple(values)) for pixel, values in novel.items() if pixel not in known
                ),
                threshold_px=threshold_px,
                seed=n,
            )
        except ContractError as error:
            if rejected is None:
                raise
            rejected.append({"image_id": images[n].identifier, "reason": str(error)})
            continue
        snapshots.append(
            Increment(
                result.cloud,
                result.pose_candidates,
                result.extended_tracks,
                result.new_tracks,
                result.rejected_observations + conflicts,
                result.bundle_cost_before,
                result.bundle_cost_after,
            )
        )
        cloud = result.cloud
        active.append(n)
    return tuple(snapshots)
