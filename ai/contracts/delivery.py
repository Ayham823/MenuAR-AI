"""Mesh, material and AR export manifests for provisional delivery boundaries."""

from dataclasses import dataclass
from enum import StrEnum

from ai.contracts.core import ArtifactRef, Observation, number, require, text
from ai.contracts.reconstruction import MetricAssessment, MetricStatus, PreviewPhase, QualityReport


@dataclass(frozen=True, slots=True)
class FinalizationInput:
    metric: MetricAssessment
    quality: QualityReport
    completion_evidence: ArtifactRef

    def __post_init__(self) -> None:
        require(self.metric.state == self.quality.state, "finalization reports must share a state")
        require(self.metric.state.phase is PreviewPhase.PREVIEW, "finalization requires a preview")


@dataclass(frozen=True, slots=True)
class MaterialRef:
    name: str
    pbr_definition: ArtifactRef
    textures: tuple[ArtifactRef, ...]
    uv_layout: Observation[ArtifactRef]
    color_calibration: Observation[ArtifactRef]

    def __post_init__(self) -> None:
        text(self.name, "material name")


@dataclass(frozen=True, slots=True)
class MeshManifest:
    source: FinalizationInput
    mesh: ArtifactRef
    materials: tuple[MaterialRef, ...]
    region_lineage: ArtifactRef
    export_validation: Observation[ArtifactRef]


class ExportFormat(StrEnum):
    GLB = "glb"
    GLTF = "gltf"
    USDZ = "usdz"


class ARTarget(StrEnum):
    WEB_3D = "web_3d"
    WEB_XR = "web_xr"
    IOS_QUICK_LOOK = "ios_quick_look"
    ANDROID_SCENE_VIEWER = "android_scene_viewer"


@dataclass(frozen=True, slots=True)
class ARAsset:
    target: ARTarget
    format: ExportFormat
    asset: ArtifactRef
    axis_conversion: ArtifactRef
    metres_per_asset_unit: Observation[float]

    def __post_init__(self) -> None:
        require(
            isinstance(self.target, ARTarget) and isinstance(self.format, ExportFormat),
            "invalid AR target or export format",
        )
        require(
            (self.target is ARTarget.IOS_QUICK_LOOK) == (self.format is ExportFormat.USDZ),
            "Quick Look requires USDZ and other targets require GLB or glTF",
        )
        if self.metres_per_asset_unit.value is not None:
            number(self.metres_per_asset_unit.value, "metres per asset unit", minimum=0)
            require(self.metres_per_asset_unit.value > 0, "asset conversion must be positive")


@dataclass(frozen=True, slots=True)
class DeviceCheck:
    target: ARTarget
    asset: ArtifactRef
    device_profile: str
    scale_error_fraction: float
    placement_error_m: float
    drift_m: float
    acceptance_evidence: ArtifactRef
    passed: bool

    def __post_init__(self) -> None:
        require(
            isinstance(self.target, ARTarget) and self.target is not ARTarget.WEB_3D,
            "device checks apply to a native or WebXR path",
        )
        text(self.device_profile, "device profile")
        number(self.scale_error_fraction, "scale error magnitude", minimum=0)
        number(self.placement_error_m, "placement error", minimum=0)
        number(self.drift_m, "drift", minimum=0)
        require(type(self.passed) is bool, "device check outcome must be Boolean")


@dataclass(frozen=True, slots=True)
class ARManifest:
    mesh: MeshManifest
    assets: tuple[ARAsset, ...]
    device_checks: tuple[DeviceCheck, ...]

    def __post_init__(self) -> None:
        by_target = {asset.target: asset for asset in self.assets}
        require(len(by_target) == len(self.assets), "duplicate export target")
        require(ARTarget.WEB_3D in by_target, "a web 3D fallback is required")
        for check in self.device_checks:
            asset = by_target.get(check.target)
            require(
                asset is not None and asset.asset == check.asset,
                "device check uses an unrelated asset",
            )

    def has_true_scale_evidence(self, target: ARTarget, device_profile: str) -> bool:
        return (
            self.mesh.source.metric.status is MetricStatus.VERIFIED
            and self.mesh.export_validation.value is not None
            and any(
                asset.target is target and asset.metres_per_asset_unit.value is not None
                for asset in self.assets
            )
            and any(
                check.target is target and check.device_profile == device_profile and check.passed
                for check in self.device_checks
            )
        )
