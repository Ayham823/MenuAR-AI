/** The parts of integration/e06/contract.py (version 1.0) that the phone reads or sends. tests/product_ui/unit/follow.test.ts checks the names against contract.schema.json. */
export type Knowledge = "measured" | "estimated" | "reconstructed" | "unknown";
export type Frame = "sheet_z_up_mm" | "display_z_up";
export type Vector = [number, number, number];
/** What a browser can offer today. Native tracking needs an app. */
export type TrackingMode = "MARKER_BASED" | "MARKERLESS" | "RELATIVE_TRACKING" | "NATIVE_AR" | "MANUAL_FALLBACK" | "TRACKING_UNAVAILABLE";

export interface SheetPose {
  knowledge: Knowledge;
  measurementSource: "marker" | "none";
  coordinateFrame: Frame | null;
  position: Vector | null;
  orientation: [Vector, Vector, Vector] | null;
  captureCentre: Vector | null;
  azimuth: number | null;
  elevation: number | null;
  distance: number | null;
  /** Unix milliseconds of the server's clock. */
  timestamp: number;
  calibrationId: string | null;
  trackingConfidence: number | null;
  markers: number | null;
  reprojectionError: number | null;
  uncertainty: { angleDeg: number | null; distance: number | null };
  reason: string | null;
}
export interface Calibration {
  calibrationId: string;
  imageSize: [number, number];
  fx: number; fy: number; cx: number; cy: number;
  distortion: number[];
  lensKnowledge: Knowledge;
  layoutKnowledge: Knowledge;
  /** Where the markers really lie, by number. Null while only the printed places are known. */
  markerCorners?: Record<string, [Vector, Vector, Vector, Vector]> | null;
}
export interface Decision {
  sessionId: string;
  decisionId: string;
  stateRevision: number;
  capturesSha256: string;
  calibrationId: string | null;
  researchVersion: string;
  strategy: string;
  action: "MOVE_TO_TARGET" | "STOP";
  targetPose: { coordinateFrame: Frame; azimuth: number; elevation: number; distance: number | null } | null;
  /** The next five are shown as research sent them and never worked out here. Today's release sends none of them. */
  coverageEstimate: number | null;
  unseenRegions?: Vector[] | null;
  expectedGain?: number | null;
  stoppingReason?: string | null;
  explanation?: string | null;
  issuedAt: number;
  validUntil: number;
}
export type DecisionState = "ACTIVE" | "REACHED" | "TRACKING_LOST";
/** `research` in a guidance event. Null when the server runs without research. */
export interface Research {
  state: DecisionState | null;
  decision: Decision | null;
  /** Why research gave no decision. */
  unavailable: string | null;
  calibration: Calibration | null;
}
/** Names of contract.py for a capture's state as the product sees it. */
export type OperationalStatus = "CAPTURING" | "CAPTURE_PAUSED" | "RESEARCH_COMPLETE" | "USER_FINISHED" | "USER_CANCELLED" | "OPERATIONAL_LIMIT_REACHED" | "DEVICE_UNAVAILABLE" | "PROVIDER_UNAVAILABLE";
export type ExperimentMode = "MANUAL" | "GUIDED_MANUAL" | "GUIDED_AUTOMATIC" | "CONTINUOUS_WALK" | "RESEARCH_EXPERIMENTAL";
/** What the phone tells about itself once the person agreed to the experiment record. */
export type Experiment = { consent: true; mode: ExperimentMode; tracking: TrackingMode; device: Record<string, number | boolean | string> } | { consent: false };
export type ExperimentRecord =
  | ({ kind: "pose"; at: number } & Pick<SheetPose, "knowledge" | "coordinateFrame" | "azimuth" | "elevation" | "distance" | "trackingConfidence" | "markers" | "reprojectionError" | "calibrationId" | "reason">)
  | { kind: "instruction" | "camera"; at: number; code: string };
export interface DecisionReport { decisionId: string; event: DecisionState | "CANCELLED"; pose?: SheetPose }
export interface DecisionAnswer { decisionId: string; accepted: boolean; state: string; reason: string | null }
