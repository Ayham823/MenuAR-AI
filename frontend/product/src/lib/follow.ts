/**
 * Turns one research target and the measured place of the phone into one instruction, and decides whether the phone has arrived.
 * Plain geometry. No view is chosen, ranked or scored here: without a valid decision there is no direction to go.
 */
import type { Calibration, Decision, Research } from "../contracts/e06";
import type { Tracked } from "./sheet/tracker";

/** All in one place, so that a test on a real phone can change them. */
export const LIMITS = {
  /** Degrees between the phone and the target. The server refuses more than ten. */
  arriveDeg: 7, leaveDeg: 9,
  /** Share of the asked distance. Only used when research names one. */
  arriveShare: 0.12, leaveShare: 0.16,
  /** Below this the place is too unsure to claim an arrival. */
  confidence: 0.5,
  /** Share of the picture that may pass in a second, and how long the phone must be that still. */
  still: 0.06, stillMs: 500,
  /** Between two automatic photos. */
  pauseMs: 1500,
  /** The plate's share of the picture. */
  smallPlate: 0.3, largePlate: 0.9,
  dark: 45, bright: 235,
  /** Without a place for this long, tracking counts as lost. */
  lostMs: 800,
} as const;

export type Instruction =
  | "waiting" | "unavailable" | "other_frame" | "find_sheet" | "unsure" | "dark" | "bright"
  | "right" | "right_little" | "left" | "left_little" | "raise" | "lower"
  | "closer" | "farther" | "back_off" | "whole_dish" | "hold_still" | "reached";
export type Tone = "ready" | "adjust" | "invalid" | "unknown";
export const TONE: Record<Instruction, Tone> = { waiting: "unknown", unavailable: "unknown", other_frame: "unknown", find_sheet: "invalid", unsure: "adjust", dark: "invalid", bright: "invalid", right: "adjust", right_little: "adjust", left: "adjust", left_little: "adjust", raise: "adjust", lower: "adjust", closer: "adjust", back_off: "adjust", farther: "invalid", whole_dish: "invalid", hold_still: "adjust", reached: "ready" };

/** What the capture looks like now, as the last guidance event told it. */
export interface Now { stateRevision: number; capturesSha256: string; clock: number }
/** Why a decision may not be followed, with the words of integration/e06/execution.py. The server checks the same again. */
export function refusal(decision: Decision, calibration: Calibration | null, now: Now): string | null {
  if (decision.stateRevision !== now.stateRevision || decision.capturesSha256 !== now.capturesSha256) return "photos_changed";
  if (decision.calibrationId !== (calibration?.calibrationId ?? null)) return "calibration_changed";
  if (now.clock >= decision.validUntil) return "too_old";
  return null;
}
/** The decision the phone may follow at this moment. */
export const followed = (research: Research | null | undefined, now: Now) => { const found = research?.decision; return found && found.action === "MOVE_TO_TARGET" && !refusal(found, research.calibration, now) ? found : null; };

export interface Offset { /** Degrees along the circle around the food. To the person's right is positive. */ turn: number; /** Degrees up. */ rise: number; /** Degrees between both directions. */ total: number }
/** Share by which the phone is too far away (positive) or too near. Null when research named no distance. */
export const distanceOff = (target: { distance: number | null }, place: { distance: number | null }) => (target.distance && place.distance ? place.distance / target.distance - 1 : null);
export function offsetTo(target: { azimuth: number; elevation: number }, place: { azimuth: number; elevation: number }): Offset {
  const r = Math.PI / 180, turn = ((target.azimuth - place.azimuth + 540) % 360) - 180, rise = target.elevation - place.elevation;
  const cosine = Math.sin(target.elevation * r) * Math.sin(place.elevation * r) + Math.cos(target.elevation * r) * Math.cos(place.elevation * r) * Math.cos(turn * r);
  return { turn, rise, total: Math.acos(Math.min(1, Math.max(-1, cosine))) / r };
}

/** Exactly one instruction. `before` keeps the words from jumping between two directions that are about equally far. */
export function instructionFor({ decision, unavailable, tracked, lost, arrived, still, before }: { decision: Decision | null; unavailable: boolean; tracked: Tracked | null; lost: boolean; arrived: boolean; still: boolean; before: Instruction | null }): Instruction {
  if (!decision?.targetPose) return unavailable ? "unavailable" : "waiting";
  if (decision.targetPose.coordinateFrame !== "sheet_z_up_mm") return "other_frame";
  if (tracked && tracked.light < LIMITS.dark) return "dark";
  if (tracked && tracked.light > LIMITS.bright) return "bright";
  const pose = tracked?.pose;
  if (!pose || pose.azimuth === null || pose.elevation === null) return lost || !before ? "find_sheet" : before === "reached" ? "hold_still" : before;
  if (!arrived) {
    const off = offsetTo(decision.targetPose, { azimuth: pose.azimuth, elevation: pose.elevation }), flat = Math.cos((Math.min(Math.max(pose.elevation, 0), 90) * Math.PI) / 180);
    if (off.total <= LIMITS.arriveDeg) {
      const far = distanceOff(decision.targetPose, pose);
      return far !== null && Math.abs(far) > LIMITS.arriveShare ? (far > 0 ? "closer" : "back_off") : "unsure"; // Near enough, but the place is not sure enough to say so.
    }
    const across = Math.abs(off.turn) * flat, up = Math.abs(off.rise), rising = before === "raise" || before === "lower";
    // Nearly above the food the way around it means little, so the height comes first.
    if (up > LIMITS.arriveDeg / 2 && (up * (rising ? 1.4 : 1) > across * (rising ? 1 : 1.4) || across < LIMITS.arriveDeg / 2)) return off.rise > 0 ? "raise" : "lower";
    const little = Math.abs(off.turn) * flat < 20;
    return off.turn > 0 ? (little ? "right_little" : "right") : little ? "left_little" : "left";
  }
  if (tracked.plate && !tracked.plate.inside) return tracked.plate.share > LIMITS.largePlate ? "farther" : "whole_dish";
  if (tracked.plate && tracked.plate.share < LIMITS.smallPlate) return "closer";
  return still ? "reached" : "hold_still";
}

/** Remembers the short past that an arrival needs: how long the phone was still, and when its place was last known. */
export class Follower {
  #stillSince: number | null = null;
  #seenAt: number | null = null;
  #target: string | null = null;
  arrived = false;
  instruction: Instruction | null = null;
  offset: Offset | null = null;
  still = false;
  lost = true;

  /** `time` counts milliseconds. Returns the one instruction for this moment. */
  next(research: Research | null | undefined, now: Now, tracked: Tracked | null, time: number): Instruction {
    const decision = followed(research, now), target = decision?.targetPose, pose = tracked?.pose, known = pose && pose.azimuth !== null && pose.elevation !== null;
    if ((decision?.decisionId ?? null) !== this.#target) { this.#target = decision?.decisionId ?? null; this.arrived = false; this.instruction = null; }
    if (known) this.#seenAt = time;
    this.lost = this.#seenAt === null || time - this.#seenAt > LIMITS.lostMs;
    if (known && tracked.speed !== null && tracked.speed <= LIMITS.still) this.#stillSince ??= time; else this.#stillSince = null;
    this.still = this.#stillSince !== null && time - this.#stillSince >= LIMITS.stillMs;
    this.offset = target && known && target.coordinateFrame === pose.coordinateFrame ? offsetTo(target, { azimuth: pose.azimuth!, elevation: pose.elevation! }) : null;
    const far = this.offset && distanceOff(target!, pose!);
    if (this.offset) this.arrived = Math.abs(far ?? 0) <= (this.arrived ? LIMITS.leaveShare : LIMITS.arriveShare) && this.offset.total <= (this.arrived ? LIMITS.leaveDeg : LIMITS.arriveDeg) && (pose!.trackingConfidence ?? 0) >= LIMITS.confidence;
    else if (this.lost) this.arrived = false;
    return (this.instruction = instructionFor({ decision, unavailable: Boolean(research?.unavailable), tracked, lost: this.lost, arrived: this.arrived && Boolean(known), still: this.still, before: this.instruction }));
  }
}

/** Everything that must hold before the phone takes a photo by itself. Null means go. */
export type Hold = "off" | "no_consent" | "no_decision" | "busy" | "pausing" | "closed" | "not_ready";
export function holdOf({ automatic, consent, open, busy, decision, instruction, sinceLast }: { automatic: boolean; consent: boolean; open: boolean; busy: boolean; decision: Decision | null; instruction: Instruction | null; sinceLast: number }): Hold | null {
  if (!automatic) return "off";
  if (!consent) return "no_consent";
  if (!open) return "closed";
  if (!decision) return "no_decision";
  if (busy) return "busy";
  if (sinceLast < LIMITS.pauseMs) return "pausing";
  return instruction === "reached" ? null : "not_ready";
}
