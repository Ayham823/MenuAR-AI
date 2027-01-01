"""Shared E06 contract, version 1.0: what product, bridge and research provider say to each other.

    .venv/Scripts/python.exe -B integration/e06/contract.py        rewrites contract.schema.json

Units and axes, the same everywhere:

- ``sheet_z_up_mm``: millimetres, origin at the middle of the printed sheet, x right, y towards the
  top of the page, z up. ``display_z_up``: the same axes under a built model, its unit is no length.
- Camera axes as in OpenCV: x right, y down, z forward. ``orientation`` holds the three rows of R in
  ``X_cam = R (X - position)``, so it turns the frame into the camera.
- ``azimuth`` 0 to 360 degrees from +x towards +y, ``elevation`` 0 to 90 degrees above the table,
  ``distance`` in the unit of the frame. All three are of the camera, seen from ``captureCentre``.
- Times are Unix milliseconds of the product server's clock. Pixels are those of the named image.
- Unknown is null. Where a ``reason`` exists it says why. A zero is a measured zero.

A stored decision never changes. What happens to it is a list of ``DecisionEvent``.
"""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA = "1.0"
Name = Annotated[str, Field(pattern="^[A-Za-z0-9_.:-]{1,80}$")]
Digest = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]
Millis = Annotated[int, Field(ge=0)]
Share = Annotated[float, Field(ge=0, le=1)]
Positive = Annotated[float, Field(gt=0)]
Azimuth = Annotated[float, Field(ge=0, lt=360)]
Elevation = Annotated[float, Field(ge=0, le=90)]
Vector = tuple[float, float, float]
Frame = Literal["sheet_z_up_mm", "display_z_up"]
Knowledge = Literal["measured", "estimated", "reconstructed", "unknown"]
Tracking = Literal[
    "MARKER_BASED", "MARKERLESS", "RELATIVE_TRACKING", "NATIVE_AR", "MANUAL_FALLBACK",
    "TRACKING_UNAVAILABLE",
]  # fmt: skip
Status = Literal[
    "CAPTURING", "CAPTURE_PAUSED", "RESEARCH_COMPLETE", "USER_FINISHED", "USER_CANCELLED",
    "OPERATIONAL_LIMIT_REACHED", "DEVICE_UNAVAILABLE", "PROVIDER_UNAVAILABLE",
]  # fmt: skip
Mode = Literal[
    "MANUAL", "GUIDED_MANUAL", "GUIDED_AUTOMATIC", "CONTINUOUS_WALK", "RESEARCH_EXPERIMENTAL"
]
State = Literal[
    "REQUESTED", "RECEIVED", "VALIDATED", "ACTIVE", "REACHED", "EXECUTED", "ACKNOWLEDGED",
    "REJECTED", "EXPIRED", "SUPERSEDED", "CANCELLED", "TRACKING_LOST", "PROVIDER_UNAVAILABLE",
]  # fmt: skip

OPEN = ("REQUESTED", "RECEIVED", "VALIDATED", "ACTIVE", "REACHED", "TRACKING_LOST")
_END = ("REJECTED", "EXPIRED", "SUPERSEDED", "CANCELLED")
NEXT: dict[str, tuple[str, ...]] = {
    "REQUESTED": ("RECEIVED", "PROVIDER_UNAVAILABLE", *_END),
    "RECEIVED": ("VALIDATED", *_END),
    "VALIDATED": ("ACTIVE", *_END),
    "ACTIVE": ("REACHED", "TRACKING_LOST", *_END),
    "REACHED": ("EXECUTED", "ACTIVE", "TRACKING_LOST", *_END),
    "TRACKING_LOST": ("ACTIVE", *_END),
    "EXECUTED": ("ACKNOWLEDGED",),
}


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


class Uncertainty(Model):
    """One standard deviation, or null when nobody measured it."""

    angleDeg: float | None = Field(None, ge=0)
    distance: float | None = Field(None, ge=0)


class Calibration(Model):
    """Lens and sheet. A new ``calibrationId`` means: older targets need a new decision.

    ``markerCorners`` are in ``sheet_z_up_mm``: top left, then clockwise as printed, by marker number.
    For a picture of another size with the same field of view, scale fx, fy, cx and cy with it.
    """

    calibrationId: Name
    sheet: Name | None = None
    imageSize: tuple[int, int]
    fx: Positive
    fy: Positive
    cx: float
    cy: float
    distortion: tuple[float, float, float, float, float] = (0, 0, 0, 0, 0)
    lensKnowledge: Knowledge
    layoutKnowledge: Knowledge  # measured: marker places solved from this session's own photos
    markerCorners: dict[str, tuple[Vector, Vector, Vector, Vector]] | None = None
    reprojectionErrorPx: float | None = Field(None, ge=0)
    metricVerified: bool = False  # only after a person checked the print with a ruler
    createdAt: Millis


class CameraPose(Model):
    knowledge: Knowledge
    measurementSource: Literal["marker", "markerless", "native_ar", "reconstruction", "none"]
    coordinateFrame: Frame | None = None
    position: Vector | None = None
    orientation: tuple[Vector, Vector, Vector] | None = None
    captureCentre: Vector | None = None
    azimuth: Azimuth | None = None
    elevation: Elevation | None = None
    distance: Positive | None = None
    timestamp: Millis
    calibrationId: Name | None = None
    trackingConfidence: Share | None = None
    markers: int | None = Field(None, ge=0)
    reprojectionError: float | None = Field(None, ge=0)
    uncertainty: Uncertainty = Uncertainty()
    reason: Name | None = None

    @model_validator(mode="after")
    def whole(self):
        place = (self.coordinateFrame, self.position, self.orientation, self.azimuth,
                 self.elevation, self.distance, self.captureCentre)  # fmt: skip
        if self.knowledge == "unknown":
            if any(v is not None for v in place) or self.reason is None:
                raise ValueError("An unknown pose has a reason and no place")
        elif any(v is None for v in place) or self.measurementSource == "none":
            raise ValueError("A known pose needs its frame, place and source")
        if (self.measurementSource == "reconstruction") != (self.knowledge == "reconstructed"):
            raise ValueError("Only a finished build gives a reconstructed pose")
        return self


class Box(Model):
    """Pixels: left, top, width, height."""

    x: float
    y: float
    width: Positive
    height: Positive


class Dimensions(Model):
    knowledge: Knowledge
    unit: Literal["mm", "display"]
    length: Positive | None = None
    width: Positive | None = None
    height: Positive | None = None


class FoodObservation(Model):
    foodId: Name
    category: str | None = None
    imageId: Name | None = None
    boundingBox: Box | None = None
    segmentationMask: Digest | None = None  # of the stored PNG; the mask itself stays private
    visibleComponents: list[str] | None = None
    center: Vector | None = None  # in ``centerFrame``
    centerFrame: Frame | None = None
    measuredDimensions: Dimensions | None = None
    observedHeight: Positive | None = None
    shapeDescriptors: dict[str, float] | None = None
    textureDescriptors: dict[str, float] | None = None
    confidence: Share | None = None
    timestamp: Millis


class PartialGeometry(Model):
    coordinateFrame: Frame
    source: Name
    points: int = Field(ge=0)
    sha256: Digest


class FrameQuality(Model):
    imageId: Name
    sharpness: float | None = None
    motion: float | None = Field(None, ge=0)  # pixels between two tracking frames
    exposure: Literal["under", "good", "over"] | None = None
    clipping: bool | None = None  # the food touches the edge of the photo
    visibility: Share | None = None
    occlusion: Share | None = None
    duplication: bool | None = None
    trackingConfidence: Share | None = None
    captureType: Literal["complete", "close_up"] = "complete"
    accepted: bool
    rejectionReasons: list[Name] = []
    warnings: list[Name] = []
    processingTime: float = Field(ge=0)  # milliseconds

    @model_validator(mode="after")
    def honest(self):
        if self.accepted == bool(self.rejectionReasons):
            raise ValueError("A rejected photo has reasons and an accepted one has none")
        if self.accepted and self.clipping and self.captureType == "complete":
            raise ValueError("Cut-off food is no complete view")
        return self


class Range(Model):
    low: float
    high: float

    @model_validator(mode="after")
    def ordered(self):
        if self.low > self.high:
            raise ValueError("low is above high")
        return self


class PhysicalConstraints(Model):
    """What camera, table and room allow. Limits only: it never names a better view."""

    coordinateFrame: Frame
    observableWorkspace: list[Vector] | None = None
    distanceLimits: Range | None = None
    elevationLimits: Range | None = None
    blockedAzimuths: list[Range] = []  # low to high anticlockwise; split one that crosses 0
    cameraCapabilities: dict[str, float] | None = None
    detectedObstacles: list[Name] | None = None
    measuredRestrictions: list[Name] = []
    operationalLimits: dict[str, float] = {}
    confidence: Share | None = None
    timestamp: Millis


class Capture(Model):
    captureId: Name
    sha256: Digest
    decisionId: Name | None = None
    pose: CameraPose


class OperationalStatus(Model):
    status: Status
    mode: Mode
    tracking: Tracking
    acceptedCount: int = Field(ge=0)
    rejectedCount: int = Field(ge=0)
    elapsedMs: Millis | None = None


class Defect(Model):
    kind: Name
    location: Vector | None = None  # in the evidence's frame
    extent: Positive | None = None
    confidence: Share | None = None


class ReconstructionEvidence(Model):
    modelId: Name
    engineVersion: Name
    coordinateFrame: Frame
    geometryMeasurements: dict[str, float]
    silhouetteMeasurements: dict[str, float]
    textureMeasurements: dict[str, float] = {}
    observedDefects: list[Defect]
    confidence: Share | None = None
    verificationStatus: Literal["accepted", "rejected", "not_checked"]
    sourceCaptureIds: list[Name]


class Observation(Model):
    schemaVersion: Literal["1.0"] = SCHEMA
    sessionId: Name
    observationId: Name
    stateRevision: int = Field(ge=0)  # grows with every accepted or deleted photo
    capturesSha256: Digest
    timestamp: Millis
    cameraPose: CameraPose
    calibration: Calibration | None = None
    foodObservation: FoodObservation | None = None
    partialGeometry: PartialGeometry | None = None
    frameQuality: FrameQuality | None = None
    physicalConstraints: PhysicalConstraints | None = None
    acceptedCaptures: list[Capture] = Field(max_length=250)
    operationalStatus: OperationalStatus
    reconstructionEvidence: ReconstructionEvidence | None = None

    @model_validator(mode="after")
    def counted(self):
        if self.capturesSha256 != captures_sha256(c.sha256 for c in self.acceptedCaptures):
            raise ValueError("capturesSha256 does not belong to the accepted captures")
        return self


class TargetPose(Model):
    """A direction. ``distance`` stays null when research gave none."""

    coordinateFrame: Frame
    azimuth: Azimuth
    elevation: Elevation
    distance: Positive | None = None


class Decision(Model):
    """Only values that the provider sent. What it cannot send stays null."""

    schemaVersion: Literal["1.0"] = SCHEMA
    sessionId: Name
    decisionId: Name
    observationId: Name
    stateRevision: int = Field(ge=0)
    capturesSha256: Digest
    calibrationId: Name | None = None
    provider: Name
    researchVersion: Name
    strategy: Name
    action: Literal["MOVE_TO_TARGET", "STOP"]
    targetPose: TargetPose | None = None
    targetId: Name | None = None  # of the view in the provider's own set
    score: float | None = None  # of this strategy; no coverage, no percentage
    coverageEstimate: float | None = None
    unseenRegions: list[Vector] | None = None
    expectedGain: float | None = None
    budgetStatus: dict[str, float] | None = None
    stoppingReason: str | None = None
    explanation: str | None = None
    issuedAt: Millis
    validUntil: Millis

    @model_validator(mode="after")
    def complete(self):
        if (self.action == "MOVE_TO_TARGET") != (self.targetPose is not None):
            raise ValueError("A move has a target and a stop has none")
        if self.action == "STOP" and not self.stoppingReason:
            raise ValueError("A stop needs the provider's reason")
        if self.validUntil <= self.issuedAt:
            raise ValueError("A decision must be valid for some time")
        return self


class DecisionEvent(Model):
    sessionId: Name
    decisionId: Name
    state: State
    timestamp: Millis
    reason: Name | None = None
    captureId: Name | None = None
    pose: CameraPose | None = None


class Capabilities(Model):
    provider: Name
    researchVersion: Name
    strategies: list[Name]
    candidateSource: Name  # who makes the set of views: never the product
    stopping: bool = False
    budget: bool = False
    coverage: bool = False
    multiObjective: bool = False
    neural: bool = False
    hybrid: bool = False
    multiStep: bool = False
    corrective: bool = False
    constraints: bool = False  # false: the product checks a target and sends a refusal back


class Contract(Model):
    """Holder for the schema file, so that every type is in one place."""

    observation: Observation
    decision: Decision
    event: DecisionEvent
    capabilities: Capabilities


def captures_sha256(digests) -> str:
    """Over the accepted photo digests in order, one per line."""
    return sha256("\n".join(digests).encode()).hexdigest()


def schema() -> str:
    value = Contract.model_json_schema()
    value["x-decision-transitions"] = NEXT
    return json.dumps(value, indent=1, sort_keys=True) + "\n"


if __name__ == "__main__":
    Path(__file__).with_name("contract.schema.json").write_text(schema(), "utf-8", newline="\n")
