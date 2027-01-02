/** Counts and times of one capture on this phone, for the report a person can download. It holds no picture, no name and no capture id. */
import type { Capability } from "./capability";
import { LIMITS, type Instruction } from "./follow";
import type { Tracked } from "./sheet/tracker";

const MOST = 4000;
/** Middle value, 95th percentile and number of values. */
export function summary(values: readonly number[]) {
  const sorted = [...values].sort((a, b) => a - b), at = (share: number) => Math.round(sorted[Math.min(sorted.length - 1, Math.ceil(share * sorted.length) - 1)]! * 10) / 10;
  return sorted.length ? { count: sorted.length, middle: at(0.5), p95: at(0.95), most: at(1) } : null;
}
const count = <K extends string>(all: Partial<Record<K, number>>, key: K) => { all[key] = (all[key] ?? 0) + 1; };

type List = "work" | "age" | "angle" | "misfit" | "markers" | "found" | "arrival" | "error" | "photo" | "research";
export class Meter {
  #begun = performance.now();
  #last: number | null = null;
  #watched = 0;
  #frames = 0;
  #shown = 0;
  #shownLast = 0;
  #acceptedAt: number | null = null;
  #lostAt: number | null = null;
  #target: { id: string; time: number } | null = null;
  #lists: Record<List, number[]> = { work: [], age: [], angle: [], misfit: [], markers: [], found: [], arrival: [], error: [], photo: [], research: [] };
  #reasons: Record<string, number> = {};
  #said: Partial<Record<Instruction, number>> = {};
  #photos: Record<string, number> = {};
  #events: Record<string, number> = {};
  #lens: Tracked["lens"] | null = null;
  #add(name: List, value: number | null) { if (value !== null && Number.isFinite(value)) { const list = this.#lists[name]; list.push(value); if (list.length > MOST) list.shift(); } }

  /** One answer of the tracker. `age` is the time from the camera picture to this moment. */
  frame({ pose, ms, lens }: Tracked, age: number, time = performance.now()) {
    if (this.#last !== null && time - this.#last < 2000) this.#watched += time - this.#last;
    this.#last = time;
    this.#frames++;
    this.#lens = lens;
    this.#add("work", ms); this.#add("age", age); this.#add("markers", pose.markers);
    if (pose.reason) { count(this.#reasons, pose.reason); this.#lostAt ??= time; return; }
    if (this.#lostAt !== null) { if (time - this.#lostAt > LIMITS.lostMs) this.#add("found", time - this.#lostAt); this.#lostAt = null; }
    this.#add("angle", pose.uncertainty.angleDeg); this.#add("misfit", pose.reprojectionError);
  }
  /** The browser's own count of camera pictures it has shown. It begins again with every new stream. */
  shown(total: number) { this.#shown += total >= this.#shownLast ? total - this.#shownLast : total; this.#shownLast = total; }
  say(instruction: Instruction) { count(this.#said, instruction); }
  target(id: string | null, time = performance.now()) { if (id === (this.#target?.id ?? null)) return; this.#target = id ? { id, time } : null; if (id && this.#acceptedAt !== null) { this.#add("research", time - this.#acceptedAt); this.#acceptedAt = null; } }
  /** The automatic or pressed photo. `error` is how far from the target it was taken, in degrees. */
  photo(outcome: "accepted" | "refused" | "not_sent", how: "automatic" | "pressed", ms: number, error: number | null, time = performance.now()) {
    count(this.#photos, `${how}_${outcome}`);
    this.#add("photo", ms);
    if (outcome === "accepted") this.#acceptedAt = time;
    if (outcome === "accepted" && error !== null) { this.#add("error", error); if (this.#target) this.#add("arrival", time - this.#target.time); }
  }
  event(name: string) { count(this.#events, name); }

  report(device: { capability: Capability; camera: object | null }, motion: object | null = null) {
    const l = this.#lists, { userAgent, language, hardwareConcurrency } = navigator;
    return {
      format: "menuar.phone-report.v1", written: new Date().toISOString(),
      meaning: "Counts and times measured on this device. Positions are estimates from the printed sheet. No picture, name, address or capture number is included.",
      device: { userAgent, language, processors: hardwareConcurrency ?? null, screen: { width: screen.width, height: screen.height, ratio: devicePixelRatio, orientation: screen.orientation?.type ?? null }, ...device },
      minutes: Math.round((performance.now() - this.#begun) / 600) / 100,
      tracking: {
        cameraPictures: this.#shown || null, picturesNotRead: this.#shown ? Math.max(0, this.#shown - this.#frames) : null, pictures: this.#frames, perSecond: this.#watched ? Math.round((this.#frames * 10_000) / this.#watched) / 10 : null, withPlace: this.#frames - Object.values(this.#reasons).reduce((a, b) => a + b, 0), withoutPlace: this.#reasons,
        readingMs: summary(l.work), cameraToAnswerMs: summary(l.age), markers: summary(l.markers), directionUncertaintyDeg: summary(l.angle), misfitPx: summary(l.misfit), secondsWithoutPlace: summary(l.found.map((ms) => ms / 1000)), lens: this.#lens && { focalPx: Math.round(this.#lens.focal), source: this.#lens.source },
      },
      guidance: { instructions: this.#said, secondsToTarget: summary(l.arrival.map((ms) => ms / 1000)), degreesFromTargetAtPhoto: summary(l.error), secondsFromPhotoToNextView: summary(l.research.map((ms) => ms / 1000)) },
      photos: { ...this.#photos, savingMs: summary(l.photo) },
      events: this.#events, motionSensors: motion,
    };
  }
}
