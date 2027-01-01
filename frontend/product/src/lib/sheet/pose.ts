/**
 * Where the camera stands, from the markers in one picture. Camera axes as in OpenCV: x right, y down, z forward.
 * Lens and marker places can come from outside. Without them the lens is estimated from several pictures of the same camera and the printed places are used.
 */
import { CENTRES, cornersOf, SHEET } from "./layout";
import { homography, solve, type Point } from "./plane";
import type { Seen } from "./detect";

export interface Size { width: number; height: number }
/** Names and meaning as in the Calibration of integration/e06/contract.py. */
export interface LensModel { fx: number; fy: number; cx: number; cy: number; distortion?: readonly number[] }
export type Corner = readonly [number, number, number];
/** Corners of every marker in sheet millimetres, in printed order. */
export type Places = ReadonlyMap<number, readonly Corner[]>;
export const PRINTED: Places = new Map([...CENTRES.keys()].map((id) => [id, cornersOf(id).map(([x, y]): Corner => [x, y, 0])]));

interface Place { R: number[]; t: [number, number, number] }
export interface Pose extends Place {
  rmsPx: number; markers: number;
  /** True when a second, clearly different place explains the picture almost as well. */
  ambiguous: boolean;
  /** One standard deviation of the direction in degrees, and of the distance in millimetres, from how much the markers disagree with each other. */
  angleSd: number; distanceSd: number;
}
/** Same words and axes as integration/e06/frames.py: degrees and millimetres, azimuth from +x towards +y. */
export interface Station { position: [number, number, number]; az: number; el: number; distance: number; offAxis: number }

const unit = (v: number[]) => { const n = Math.hypot(...v); return v.map((x) => x / n); };
const cross = (a: number[], b: number[]) => [a[1]! * b[2]! - a[2]! * b[1]!, a[2]! * b[0]! - a[0]! * b[2]!, a[0]! * b[1]! - a[1]! * b[0]!];
const centred = (size: Size, focal: number): LensModel => ({ fx: focal, fy: focal, cx: (size.width - 1) / 2, cy: (size.height - 1) / 2 });

/** A pixel as a direction: what a lens without distortion and with focal length 1 would show. */
function straight([u, v]: Point, lens: LensModel): [number, number] {
  const x0 = (u - lens.cx) / lens.fx, y0 = (v - lens.cy) / lens.fy, [k1 = 0, k2 = 0, p1 = 0, p2 = 0, k3 = 0] = lens.distortion ?? [];
  let x = x0, y = y0;
  if (k1 || k2 || p1 || p2 || k3) for (let i = 0; i < 8; i++) { const r = x * x + y * y, k = 1 + r * (k1 + r * (k2 + r * k3)), dx = 2 * p1 * x * y + p2 * (r + 2 * x * x), dy = p1 * (r + 2 * y * y) + 2 * p2 * x * y; x = (x0 - dx) / k; y = (y0 - dy) / k; }
  return [x, y];
}
function pairsOf(seen: Seen, lens: LensModel, places: Places) {
  const solid: Corner[] = [], rays: [number, number][] = [];
  for (const [id, quad] of seen) { const corners = places.get(id); if (corners) { solid.push(...corners); rays.push(...quad.map((p) => straight(p, lens))); } }
  return { solid, rays };
}
type Pairs = ReturnType<typeof pairsOf>;

function firstPlace({ solid, rays }: Pairs): Place | null {
  const h = homography(solid.map(([x, y]): Point => [x, y]), rays);
  if (!h) return null;
  const a = [h[0]!, h[3]!, h[6]!], b = [h[1]!, h[4]!, h[7]!], k = (h[8]! < 0 ? -2 : 2) / (Math.hypot(...a) + Math.hypot(...b));
  const r1 = unit(a), r3 = unit(cross(r1, b)), r2 = cross(r3, r1), s = Math.sign(k);
  return { R: [s * r1[0]!, s * r2[0]!, r3[0]!, s * r1[1]!, s * r2[1]!, r3[1]!, s * r1[2]!, s * r2[2]!, r3[2]!], t: [h[2]! * k, h[5]! * k, h[8]! * k] };
}
/** A turn `w` (radians) applied after R. */
function turn(R: number[], w: number[]): number[] {
  const angle = Math.hypot(...w), [x, y, z] = angle > 1e-12 ? w.map((v) => v / angle) as [number, number, number] : [0, 0, 1], c = Math.cos(angle), s = Math.sin(angle), d = 1 - c;
  const m = [c + x * x * d, x * y * d - z * s, x * z * d + y * s, y * x * d + z * s, c + y * y * d, y * z * d - x * s, z * x * d - y * s, z * y * d + x * s, c + z * z * d];
  return [0, 1, 2].flatMap((r) => [0, 1, 2].map((k) => m[r * 3]! * R[k]! + m[r * 3 + 1]! * R[3 + k]! + m[r * 3 + 2]! * R[6 + k]!));
}
function costOf({ solid, rays }: Pairs, { R, t }: Place): number {
  let sum = 0;
  for (let i = 0; i < solid.length; i++) {
    const [x, y, z] = solid[i]!, Z = R[6]! * x + R[7]! * y + R[8]! * z + t[2];
    if (Z < 1) return Infinity;
    sum += ((R[0]! * x + R[1]! * y + R[2]! * z + t[0]) / Z - rays[i]![0]) ** 2 + ((R[3]! * x + R[4]! * y + R[5]! * z + t[1]) / Z - rays[i]![1]) ** 2;
  }
  return sum;
}
/** Levenberg-Marquardt over the six numbers of a place. The cost is in squared ray units. */
function refine(pairs: Pairs, start: Place): (Place & { cost: number }) | null {
  let pose = start, cost = costOf(pairs, start), damp = 1e-3;
  for (let round = 0; round < 25 && Number.isFinite(cost); round++) {
    const a = Array.from({ length: 6 }, () => new Array<number>(6).fill(0)), b = new Array<number>(6).fill(0), { R, t } = pose;
    pairs.solid.forEach(([x, y, z], i) => {
      const px = R[0]! * x + R[1]! * y + R[2]! * z, py = R[3]! * x + R[4]! * y + R[5]! * z, pz = R[6]! * x + R[7]! * y + R[8]! * z, Z = pz + t[2], u = (px + t[0]) / Z, v = (py + t[1]) / Z, g = 1 / Z;
      // Three turns about x, y and z, then the shift.
      const rows = [[-g * u * py, g * (pz + u * px), -g * py, g, 0, -g * u], [-g * (pz + v * py), g * v * px, g * px, 0, g, -g * v]], gaps = [pairs.rays[i]![0] - u, pairs.rays[i]![1] - v];
      for (let k = 0; k < 2; k++) for (let r = 0; r < 6; r++) { b[r]! += rows[k]![r]! * gaps[k]!; for (let c = 0; c < 6; c++) a[r]![c]! += rows[k]![r]! * rows[k]![c]!; }
    });
    const step = solve(a.map((row, r) => row.map((v, c) => (r === c ? v * (1 + damp) : v))), [...b]);
    if (!step) break;
    const next: Place = { R: turn(R, step.slice(0, 3)), t: [t[0] + step[3]!, t[1] + step[4]!, t[2] + step[5]!] }, now = costOf(pairs, next);
    if (now < cost) { const gain = cost - now; pose = next; cost = now; damp /= 5; if (gain < 1e-7 * cost) break; } else { damp *= 8; if (damp > 1e6) break; }
  }
  return Number.isFinite(cost) ? { ...pose, cost } : null;
}
/** The same sheet tipped the other way about the line of sight: the usual second answer for a flat target. */
function tipped(pairs: Pairs, { R, t }: Place): Place {
  const n = pairs.solid.length, mid = [0, 1, 2].map((k) => pairs.solid.reduce((s, p) => s + p[k]!, 0) / n), at = [0, 1, 2].map((r) => R[r * 3]! * mid[0]! + R[r * 3 + 1]! * mid[1]! + R[r * 3 + 2]! * mid[2]! + t[r]!);
  const sight = unit(at), normal = [R[2]!, R[5]!, R[8]!], axis = cross(normal, sight), sin = Math.hypot(...axis), dot = normal.reduce((s, v, i) => s + v * sight[i]!, 0);
  const angle = 2 * Math.atan2(sin, dot) - (dot < 0 ? 2 * Math.PI : 0), next = sin > 1e-9 ? turn(R, axis.map((v) => (v / sin) * angle)) : R;
  return { R: next, t: [0, 1, 2].map((r) => at[r]! - next[r * 3]! * mid[0]! - next[r * 3 + 1]! * mid[1]! - next[r * 3 + 2]! * mid[2]!) as [number, number, number] };
}
const facing = (R: number[], t: readonly number[]) => [0, 1, 2].map((c) => -(R[c]! * t[0]! + R[3 + c]! * t[1]! + R[6 + c]! * t[2]!)) as [number, number, number];

/**
 * The markers disagree about five times less than the place is wrong, because a page that lies crooked moves all of its markers together.
 * Measured on 2027-01-01 on 101 photos of one printed sheet (two taped A4 pages) against the finished builds: the middle error was 5.6 and
 * the 90th percentile 10 to 12 times the bare spread, which fits a normal error of five times it. Another sheet may differ.
 * With places solved from the same photos the middle error was 0.5 and at most 2.1 degrees, and three times the spread covers it.
 */
const TOGETHER = 5, SOLVED = 3;
/**
 * How sure the place is. Corners of one marker err together, because paper bends and pages are taped, so every marker counts as one witness.
 * `pairs` holds four corners for each marker, in order.
 */
function spread(pairs: Pairs, { R, t }: Place, times: number): { angleSd: number; distanceSd: number } {
  const a = Array.from({ length: 6 }, () => new Array<number>(6).fill(0)), votes: number[][] = [];
  pairs.solid.forEach(([x, y, z], i) => {
    const px = R[0]! * x + R[1]! * y + R[2]! * z, py = R[3]! * x + R[4]! * y + R[5]! * z, pz = R[6]! * x + R[7]! * y + R[8]! * z, g = 1 / (pz + t[2]), u = (px + t[0]) * g, v = (py + t[1]) * g;
    const rows = [[-g * u * py, g * (pz + u * px), -g * py, g, 0, -g * u], [-g * (pz + v * py), g * v * px, g * px, 0, g, -g * v]], gaps = [pairs.rays[i]![0] - u, pairs.rays[i]![1] - v];
    if (i % 4 === 0) votes.push(new Array<number>(6).fill(0));
    for (let k = 0; k < 2; k++) for (let r = 0; r < 6; r++) { votes.at(-1)![r]! += rows[k]![r]! * gaps[k]!; for (let c = 0; c < 6; c++) a[r]![c]! += rows[k]![r]! * rows[k]![c]!; }
  });
  const at = facing(R, t), distance = Math.hypot(...at), out = at.map((v) => v / distance), n = votes.length;
  let along = 0, across = 0;
  for (const vote of votes) {
    const d = solve(a.map((row) => [...row]), [...vote]);
    if (!d) return { angleSd: 90, distanceSd: Infinity };
    // The camera moves by -R'(dt + t x w) when the place changes by (w, dt).
    const s = [0, 1, 2].map((k) => d[3 + k]! + cross([...t], d)[k]!), move = [0, 1, 2].map((c) => -(R[c]! * s[0]! + R[3 + c]! * s[1]! + R[6 + c]! * s[2]!)), far = move.reduce((sum, v, k) => sum + v * out[k]!, 0);
    along += far * far; across += move.reduce((sum, v) => sum + v * v, 0) - far * far;
  }
  const few = times ** 2 * (n / Math.max(0.5, n - 1.5));
  // Good agreement alone does not prove that the sheet lies as printed.
  return { angleSd: Math.min(90, Math.max(times === TOGETHER ? 1 : 0.5, (Math.sqrt((across / 2) * few) / distance) * (180 / Math.PI))), distanceSd: Math.sqrt(along * few) };
}

export const LEAST = 2;
export function poseOf(seen: Seen, lens: LensModel, places: Places = PRINTED): Pose | null {
  const pairs = pairsOf(seen, lens, places), markers = pairs.solid.length / 4, first = markers >= LEAST ? firstPlace(pairs) : null, one = first && refine(pairs, first);
  if (!one) return null;
  const two = refine(pairs, tipped(pairs, one)), px = (cost: number) => Math.sqrt(cost / pairs.solid.length) * Math.sqrt(lens.fx * lens.fy), above = (p: Place) => facing(p.R, p.t)[2] > 0;
  const both = [one, ...(two ? [two] : [])].filter(above).sort((a, b) => a.cost - b.cost), best = both[0];
  if (!best) return null;
  const other = both[1], apart = other ? [2, 5, 8].reduce((s, k) => s + best.R[k]! * other.R[k]!, 0) : 1;
  return { ...spread(pairs, best, places === PRINTED ? TOGETHER : SOLVED), R: best.R, t: best.t, markers, rmsPx: px(best.cost), ambiguous: !!other && apart < Math.cos((8 * Math.PI) / 180) && px(other.cost) < 1.5 * px(best.cost) + 0.2 };
}
/** Seen from `centre`, in millimetres of the sheet. */
export function stationOf({ R, t }: Pick<Pose, "R" | "t">, centre: Corner = [0, 0, 0]): Station | null {
  const position = facing(R, t), at = position.map((v, i) => v - centre[i]!), distance = Math.hypot(...at), deg = 180 / Math.PI;
  if (!(distance > 0) || at[2]! < 0) return null;
  const ahead = -(R[6]! * at[0]! + R[7]! * at[1]! + R[8]! * at[2]!) / distance;
  return { position, az: ((Math.atan2(at[1]!, at[0]!) * deg) % 360 + 360) % 360, el: Math.atan2(at[2]!, Math.hypot(at[0]!, at[1]!)) * deg, distance, offAxis: Math.acos(Math.min(1, Math.max(-1, ahead))) * deg };
}

const KEEP = 10, FIRST = 3, APART = 12;
/** Estimates the focal length while the person moves, from pictures taken from clearly different directions. */
export class Lens {
  readonly size: Size;
  focal: number | null = null;
  /** Standard error of the focal length, as a share of it. */
  error: number | null = null;
  #views: { seen: Seen; way: number[] }[] = [];
  constructor(size: Size) { this.size = size; }
  get views() { return this.#views.length; }
  get model(): LensModel | null { return this.focal ? centred(this.size, this.focal) : null; }

  /** True when the picture was new enough to estimate again. */
  add(seen: Seen): boolean {
    if (seen.size < SHEET.minMarkers) return false;
    const pose = poseOf(seen, this.model ?? centred(this.size, 1.25 * Math.min(this.size.width, this.size.height)));
    if (!pose) return false;
    const way = unit(facing(pose.R, pose.t));
    if (this.#views.some((view) => view.way.reduce((s, v, i) => s + v * way[i]!, 0) > Math.cos((APART * Math.PI) / 180))) return false;
    this.#views.push({ seen, way });
    if (this.#views.length > KEEP) this.#views.shift();
    if (this.#views.length >= FIRST) this.#measure();
    return true;
  }
  #measure() {
    const short = Math.min(this.size.width, this.size.height);
    const cost = (log: number) => { const lens = centred(this.size, Math.exp(log)); return this.#views.reduce((sum, { seen }) => { const pairs = pairsOf(seen, lens, PRINTED), first = firstPlace(pairs), best = first && refine(pairs, first); return sum + (best ? best.cost * lens.fx ** 2 : 1e9); }, 0); };
    let low = Math.log(0.6 * short), high = Math.log(3 * short), best = low;
    for (let round = 0; round < 3; round++) { // A coarse look first: far from the answer the curve may have a second valley.
      let top = Infinity; const width = (high - low) / 8;
      for (let k = 0; k <= 8; k++) { const c = cost(low + k * width); if (c < top) { top = c; best = low + k * width; } }
      low = best - width; high = best + width;
    }
    const h = Math.max(0.01, (high - low) / 2), c0 = cost(best), c1 = cost(best - h), c2 = cost(best + h), bend = (c1 + c2 - 2 * c0) / (h * h);
    if (!(bend > 0)) return;
    const count = this.#views.reduce((s, view) => s + view.seen.size * 4, 0), noise = Math.max(0.1 ** 2, c0 / (2 * count));
    this.focal = Math.exp(best + Math.max(-h, Math.min(h, (c1 - c2) / (2 * h) / bend)));
    this.error = Math.sqrt((2 * noise) / bend);
  }
}
