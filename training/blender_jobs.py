"""Declarative Blender job interface. Submission and rendering are separate operations."""

from dataclasses import dataclass
from typing import Protocol

from ai.contracts.core import ArtifactRef
from ai.contracts.spatial import CameraPose, DepthKind, PinholeIntrinsics
from training.rdls import identifier
from training.records import require

BLENDER_JOB_SCHEMA = "stage14.blender_job"


@dataclass(frozen=True, slots=True)
class RenderCamera:
    camera_id: str
    intrinsics: PinholeIntrinsics
    pose: CameraPose
    held: bool

    def __post_init__(self) -> None:
        identifier(self.camera_id)

    def viewpoint(self):
        return self.pose.rotation, self.pose.translation


@dataclass(frozen=True, slots=True)
class BlenderJob:
    scene_family: str
    scene: ArtifactRef
    asset_ledger: ArtifactRef
    renderer_profile: ArtifactRef
    seed: int
    cameras: tuple[RenderCamera, ...]
    depth_kind: DepthKind
    timeout_seconds_per_view: int
    memory_bytes: int
    output_bytes: int

    def __post_init__(self) -> None:
        identifier(self.scene_family)
        require(type(self.seed) is int and 0 <= self.seed < 2**32, "invalid_render_seed")
        require(isinstance(self.depth_kind, DepthKind), "invalid_render_depth_kind")
        require(
            2 <= len(self.cameras) <= 24
            and len({camera.camera_id for camera in self.cameras}) == len(self.cameras)
            and len({camera.viewpoint() for camera in self.cameras}) == len(self.cameras)
            and {camera.held for camera in self.cameras} == {False, True}
            and len({camera.pose.session for camera in self.cameras}) == 1
            and all(
                camera.intrinsics.grid == self.cameras[0].intrinsics.grid for camera in self.cameras
            ),
            "invalid_render_camera_sets",
        )
        require(
            1 <= self.timeout_seconds_per_view <= 3600
            and 1 <= self.memory_bytes <= 64 * 1024**3
            and 1 <= self.output_bytes <= 32 * 1024**3,
            "invalid_render_limits",
        )


@dataclass(frozen=True, slots=True)
class RenderView:
    camera_id: str
    rgb: ArtifactRef
    depth: ArtifactRef
    validity_mask: ArtifactRef
    visible_mask: ArtifactRef


@dataclass(frozen=True, slots=True)
class BlenderResult:
    job: ArtifactRef
    views: tuple[RenderView, ...]
    geometry: ArtifactRef
    diagnostics: ArtifactRef


class BlenderRenderer(Protocol):
    def render(self, job: BlenderJob) -> BlenderResult: ...
