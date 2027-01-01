/** Follows the camera from picture to picture. It says where the phone is, or that it does not know. It never says where the phone should go. */
import type { Calibration, SheetPose, Vector } from "../../contracts/e06";
import { detect, type Gray, type Seen } from "./detect";
import { Lens, poseOf, PRINTED, stationOf, type LensModel, type Places, type Pose, type Size } from "./pose";
import { homography, map, type Point } from "./plane";

export interface Tracked {
  pose: SheetPose;
  /** Share of the picture's long side that the markers moved in one second. Null without two pictures to compare. */
  speed: number | null;
  /** How the free middle of the sheet, where the plate stands, lies in the picture. Null without a known place. */
  plate: { share: number; inside: boolean } | null;
  /** Mean brightness, 0 to 255. */
  light: number;
  /** Focal length in pixels of this picture, and where it comes from. */
  lens: { focal: number; source: "server" | "estimated" | "assumed" };
  /** Milliseconds spent on this picture. */
  ms: number;
}

/** Degrees between two directions of the camera. */
export function apart(a: { az: number; el: number }, b: { az: number; el: number }): number {
  const r = Math.PI / 180;
  return Math.acos(Math.min(1, Math.max(-1, Math.sin(a.el * r) * Math.sin(b.el * r) + Math.cos(a.el * r) * Math.cos(b.el * r) * Math.cos((a.az - b.az) * r)))) / r;
}
/** Chance that the direction is right within ten degrees, when its error is normal with this standard deviation. */
export const confidenceOf = (angleSd: number, ambiguous: boolean) => (1 - Math.exp(-100 / (2 * Math.max(0.5, angleSd) ** 2))) * (ambiguous ? 0.5 : 1);

/** A phone seen in the owner's photos had 1.23 and 1.29 times the short side. Ten percent off changes the direction little and the distance by ten percent. */
const USUAL = 1.25;
/** Nobody walks around a table this fast, in degrees in one second. */
const FASTEST = 150, SLACK = 12;
/** Where the food is expected: a circle around the middle of the sheet, radius in millimetres. The owner's slice was 178 long, and 71 of 90 walk photos cut it off. */
export const PLATE = 90;

export class Tracker {
  #lenses = new Map<string, Lens>();
  #last: { time: number; seen: Seen; station: { az: number; el: number } | null } | null = null;
  #odd: { time: number; station: { az: number; el: number } } | null = null;
  #places: Places = PRINTED;
  #calibration: Calibration | null = null;
  get calibration() { return this.#calibration; }
  set calibration(given: Calibration | null) {
    this.#calibration = given;
    this.#places = given?.markerCorners ? new Map([...PRINTED, ...Object.entries(given.markerCorners).map(([id, corners]) => [Number(id), corners] as const)]) : PRINTED;
  }

  #lens(size: Size): { model: LensModel; source: Tracked["lens"]["source"]; own: Lens } {
    const name = `${size.width}x${size.height}`, own = this.#lenses.get(name) ?? new Lens(size), given = this.#calibration;
    this.#lenses.set(name, own);
    const k = given && size.width / given.imageSize[0];
    if (given && k && Math.abs(size.height / given.imageSize[1] / k - 1) < 0.02) return { own, source: "server", model: { fx: given.fx * k, fy: given.fy * k, cx: (given.cx + 0.5) * k - 0.5, cy: (given.cy + 0.5) * k - 0.5, distortion: given.distortion } };
    const sure = own.model && own.error !== null && own.error < 0.05;
    const focal = USUAL * Math.min(size.width, size.height);
    return { own, source: sure ? "estimated" : "assumed", model: sure ? own.model! : { fx: focal, fy: focal, cx: (size.width - 1) / 2, cy: (size.height - 1) / 2 } };
  }

  /** `time` counts milliseconds and only grows. `clock` is the server's time of the same moment. */
  next(gray: Gray, time: number, clock: number): Tracked {
    const begun = performance.now(), size = { width: gray.width, height: gray.height }, seen = detect(gray), { model, source, own } = this.#lens(size);
    const found = poseOf(seen, model, this.#places), station = found && stationOf(found), before = this.#last, pause = before ? time - before.time : Infinity;
    let reason: string | null = found && station ? null : seen.size ? "too_few_markers" : "sheet_not_visible";
    if (!reason && station) {
      const far = (other: { time: number; station: { az: number; el: number } }) => apart(station, other.station) > SLACK + (FASTEST * (time - other.time)) / 1000;
      // One picture that disagrees with the last place may be a misreading. Two that agree with each other are a fact.
      if (before?.station && pause < 1000 && far({ time: before.time, station: before.station }) && !(this.#odd && time - this.#odd.time < 1000 && !far(this.#odd))) { this.#odd = { time, station }; reason = "place_jumped"; } else this.#odd = null;
    }
    const speed = before && pause < 1000 ? speedOf(before.seen, seen, size, pause) : null;
    // A moving picture is a poor ruler for the lens.
    if (!reason && source !== "server" && (speed ?? 1) < 0.25) own.add(seen);
    this.#last = { time, seen, station: reason ? (pause < 1000 ? before?.station ?? null : null) : station };
    return {
      pose: reason ? unknownPose(reason, clock, seen.size) : known(found!, station!, clock, source === "server" ? this.#calibration : null),
      speed, plate: reason ? null : plateOf(seen, size, this.#places), light: lightOf(gray), lens: { focal: model.fx, source }, ms: performance.now() - begun,
    };
  }
}

export const unknownPose = (reason: string, timestamp: number, markers: number | null = null): SheetPose => ({ knowledge: "unknown", measurementSource: "none", coordinateFrame: null, position: null, orientation: null, captureCentre: null, azimuth: null, elevation: null, distance: null, timestamp: Math.round(timestamp), calibrationId: null, trackingConfidence: null, markers, reprojectionError: null, uncertainty: { angleDeg: null, distance: null }, reason });
function known(found: Pose, { position, az, el, distance }: NonNullable<ReturnType<typeof stationOf>>, clock: number, calibration: Calibration | null): SheetPose {
  const { R } = found;
  return {
    knowledge: calibration?.lensKnowledge === "measured" && calibration.layoutKnowledge === "measured" ? "measured" : "estimated", measurementSource: "marker", coordinateFrame: "sheet_z_up_mm", position, orientation: [0, 3, 6].map((i) => [R[i], R[i + 1], R[i + 2]] as Vector) as [Vector, Vector, Vector], captureCentre: [0, 0, 0],
    azimuth: az, elevation: el, distance, timestamp: Math.round(clock), calibrationId: calibration?.calibrationId ?? null, trackingConfidence: confidenceOf(found.angleSd, found.ambiguous), markers: found.markers, reprojectionError: found.rmsPx,
    uncertainty: { angleDeg: found.angleSd, distance: Number.isFinite(found.distanceSd) ? found.distanceSd : null }, reason: null,
  };
}
/** Middle movement of the corners that both pictures show. */
function speedOf(before: Seen, now: Seen, size: Size, ms: number): number | null {
  const steps = [...now].flatMap(([id, quad]) => before.get(id)?.map((p, i) => Math.hypot(p[0] - quad[i]![0], p[1] - quad[i]![1])) ?? []).sort((a, b) => a - b);
  return steps.length && ms > 0 ? (steps[steps.length >> 1]! / Math.max(size.width, size.height)) * (1000 / ms) : null;
}
function plateOf(seen: Seen, { width, height }: Size, places: Places): Tracked["plate"] {
  const ids = [...seen.keys()].filter((id) => places.has(id)), h = homography(ids.flatMap((id) => places.get(id)!.map(([x, y]): Point => [x, y])), ids.flatMap((id) => seen.get(id)!));
  if (!h) return null;
  const rim = Array.from({ length: 12 }, (_, i) => map(h, [PLATE * Math.cos((i * Math.PI) / 6), PLATE * Math.sin((i * Math.PI) / 6)]));
  const xs = rim.map((p) => p[0]), ys = rim.map((p) => p[1]), left = Math.min(...xs), right = Math.max(...xs), top = Math.min(...ys), bottom = Math.max(...ys);
  return { share: Math.max((right - left) / width, (bottom - top) / height), inside: left >= 0 && top >= 0 && right < width && bottom < height };
}
function lightOf({ data }: Gray): number {
  let sum = 0, count = 0;
  for (let i = 0; i < data.length; i += 97) { sum += data[i]!; count++; }
  return sum / count;
}
