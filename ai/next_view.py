"""Explainable scene-space coverage and uncertainty baseline for FA-MONBV inputs."""

from dataclasses import dataclass
from math import cos, radians, sin

import torch
from torch.nn import functional

from ai.contracts.core import ArtifactRef, Knowledge, Observation, require
from ai.contracts.decision import RankedView, ViewCandidate, ViewObjectives
from ai.contracts.spatial import CameraPose, Frame, FrameKind, LengthUnit
from ai.multiview import SparseCloud, _project, _projection, _tensor

METHOD = "sparse-overlap-coverage-uncertainty-v1"


@dataclass(frozen=True, slots=True)
class CoverageScore:
    candidate: ViewCandidate
    objectives: RankedView
    visible_support: int
    angular_gap: float
    weak_support: float
    heuristic_score: float | None


def _candidate(cloud, label, centre, site):
    forward = functional.normalize(centre - site, dim=0)
    right = functional.normalize(torch.linalg.cross(forward, _tensor((0, 1, 0))), dim=0)
    down = torch.linalg.cross(forward, right)
    rotation = torch.stack((right, down, forward), dim=1)
    return ViewCandidate(
        label,
        CameraPose(
            Frame(f"prospective-{label}", FrameKind.CAMERA, LengthUnit.SCENE),
            cloud.poses[0].session,
            tuple(map(tuple, rotation.tolist())),
            tuple(site.tolist()),
        ),
    )


def rank_views(cloud: SparseCloud, evidence: tuple[ArtifactRef, ...]) -> tuple[CoverageScore, ...]:
    """Rank six prospective positions from existing tracks with a conservative overlap check."""
    require(bool(evidence), "candidate estimates require evidence")
    require(len(cloud.tracks) >= 8, "insufficient sparse support")
    points = _tensor([t.point.position for t in cloud.tracks])
    centre = points.median(dim=0).values
    sites = _tensor([pose.translation for pose in cloud.poses])
    offsets = sites - centre
    directions = functional.normalize(offsets, dim=1)
    last = offsets[-1]
    require(float(torch.linalg.vector_norm(last[[0, 2]])) > 1e-6, "undefined capture orbit")
    uncertainty = _tensor(
        [min(1, 1 / (len(t.pixels) - 1) + max(t.point.reprojection_px) / 4) for t in cloud.tracks]
    )
    camera = cloud.images[-1].intrinsics
    summary = []
    for angle in (-60, -35, -18, 18, 35, 60):
        c, s = cos(radians(angle)), sin(radians(angle))
        direction = _tensor((c * last[0] + s * last[2], last[1], -s * last[0] + c * last[2]))
        site = centre + direction
        candidate = _candidate(cloud, f"{angle:+d}deg", centre, site)
        xy, depth = _project(_projection(candidate.pose), points)
        u = xy[:, 0] * camera.fx_px + camera.cx_px
        v = xy[:, 1] * camera.fy_px + camera.cy_px
        inside = (
            (depth > 0)
            & (u >= 0)
            & (u < camera.grid.width_px)
            & (v >= 0)
            & (v < camera.grid.height_px)
        )
        # Retain only the front sparse observation in each coarse projected cell.
        bins = {}
        for i in inside.nonzero().flatten().tolist():
            cell = int(u[i] * 24 / camera.grid.width_px), int(v[i] * 24 / camera.grid.height_px)
            if cell not in bins or depth[i] < depth[bins[cell]]:
                bins[cell] = i
        support = tuple(bins.values())
        gap = float(
            torch.acos((directions @ functional.normalize(direction, dim=0)).max().clamp(-1, 1))
        )
        coverage = min(1.0, gap / radians(65))
        weak = float(uncertainty[list(support)].mean()) if support else 0.0
        overlap = len(support) / min(len(cloud.tracks), 144)
        ranked = None
        if len(support) >= 8 and overlap >= 0.20:
            ranked = 0.55 * coverage + 0.35 * weak + 0.10 * min(1.0, overlap)
        unknown = Observation.unknown("unavailable from sparse geometry")
        objectives = ViewObjectives(
            Observation(Knowledge.ESTIMATED, weak, METHOD, evidence),
            unknown,
            unknown,
            Observation(Knowledge.ESTIMATED, coverage, METHOD, evidence),
            unknown,
            unknown,
        )
        summary.append(
            CoverageScore(
                candidate,
                RankedView(
                    candidate.identifier,
                    objectives,
                    Observation.unknown("full utility unavailable"),
                ),
                len(support),
                gap,
                weak,
                ranked,
            )
        )
    return tuple(
        sorted(
            summary,
            key=lambda row: (
                row.heuristic_score is None,
                -(row.heuristic_score or 0.0),
                row.candidate.identifier,
            ),
        )
    )
