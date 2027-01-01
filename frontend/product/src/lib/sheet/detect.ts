/**
 * Finds the markers of the printed sheet in one grey picture. Pixel centres have whole coordinates, as in OpenCV.
 * Written for this one sheet: a marker counts only when it also lies where the sheet says.
 */
import { CENTRES, cornersOf, decode, SHEET } from "./layout";
import { homography, map, type Point } from "./plane";

export interface Gray { width: number; height: number; data: Uint8Array | Uint8ClampedArray }
/** Marker number to its four corners in the picture, from the printed top left clockwise. */
export type Seen = Map<number, Point[]>;

const MIN_SIDE = 11, DARKER = 7, MIN_CONTRAST = 25, OFF_MM = 8;

export function grayOf(image: { width: number; height: number; data: Uint8ClampedArray }): Gray {
  const { width, height, data } = image, out = new Uint8Array(width * height);
  for (let i = 0, j = 0; i < out.length; i++, j += 4) out[i] = (data[j]! * 77 + data[j + 1]! * 150 + data[j + 2]! * 29) >> 8;
  return { width, height, data: out };
}

/** 1 where a pixel is darker than its surroundings. The edge of the picture stays 0, so that tracing needs no bounds check. */
function darkMap({ width, height, data }: Gray): Uint8Array {
  const reach = Math.max(7, Math.round(Math.max(width, height) / 80)), columns = new Int32Array(width), out = new Uint8Array(width * height);
  let rows = 0;
  const addRow = (y: number, sign: number) => { for (let x = 0, i = y * width; x < width; x++, i++) columns[x] = columns[x]! + sign * data[i]!; rows += sign; };
  for (let y = 0; y < Math.min(height, reach + 1); y++) addRow(y, 1);
  for (let y = 1; y < height - 1; y++) {
    if (y + reach < height) addRow(y + reach, 1);
    if (y - reach - 1 >= 0) addRow(y - reach - 1, -1);
    let sum = 0, wide = 0;
    for (let x = 0; x < Math.min(width, reach + 1); x++) { sum += columns[x]!; wide++; }
    for (let x = 1, i = y * width + 1; x < width - 1; x++, i++) {
      if (x + reach < width) { sum += columns[x + reach]!; wide++; }
      if (x - reach - 1 >= 0) { sum -= columns[x - reach - 1]!; wide--; }
      if ((data[i]! + DARKER) * (rows * wide) < sum) out[i] = 1;
    }
  }
  return out;
}

/** Follows the edge of a dark shape once around. `dark` gets a 2 wherever an edge has been followed. */
function trace(dark: Uint8Array, step: readonly number[], start: number, limit: number): number[] | null {
  const path: number[] = [];
  let at = start, from = 4; // The pixel to the left is light.
  do {
    path.push(at);
    dark[at] = 2;
    let turn = 1;
    while (turn <= 8 && !dark[at + step[(from + turn) % 8]!]) turn++;
    if (turn > 8) return null;
    const way = (from + turn) % 8;
    at += step[way]!;
    from = (way + 4) % 8;
  } while (at !== start && path.length < limit);
  return at === start ? path : null;
}

/** The four corners of a path that looks like a seen square, or null. */
function quadOf(path: number[], width: number): Point[] | null {
  const n = path.length, xs = path.map((p) => p % width), ys = path.map((p) => Math.floor(p / width)), cx = xs.reduce((s, v) => s + v, 0) / n, cy = ys.reduce((s, v) => s + v, 0) / n;
  const far = (score: (x: number, y: number) => number) => { let best = 0, top = -Infinity; for (let i = 0; i < n; i++) { const s = score(xs[i]!, ys[i]!); if (s > top) { top = s; best = i; } } return best; };
  const a = far((x, y) => (x - cx) ** 2 + (y - cy) ** 2), c = far((x, y) => (x - xs[a]!) ** 2 + (y - ys[a]!) ** 2), side = (x: number, y: number) => (xs[c]! - xs[a]!) * (y - ys[a]!) - (ys[c]! - ys[a]!) * (x - xs[a]!), b = far(side), d = far((x, y) => -side(x, y));
  const quad = [a, d, c, b].map((i): Point => [xs[i]!, ys[i]!]); // Clockwise on the screen, where y grows downwards.
  const edges = quad.map((p, i) => { const q = quad[(i + 1) % 4]!, length = Math.hypot(q[0] - p[0], q[1] - p[1]); return { p, length, x: (q[0] - p[0]) / length, y: (q[1] - p[1]) / length }; });
  const longest = Math.max(...edges.map((e) => e.length));
  if (!(Math.min(...edges.map((e) => e.length)) >= Math.max(MIN_SIDE * 0.6, longest * 0.12)) || longest < MIN_SIDE) return null;
  const slack = 1.5 + 0.04 * longest;
  for (let i = 0; i < n; i++) { let near = Infinity; for (const e of edges) near = Math.min(near, Math.abs((xs[i]! - e.p[0]) * e.y - (ys[i]! - e.p[1]) * e.x)); if (near > slack) return null; }
  for (let i = 0; i < 4; i++) { const e = edges[i]!, f = edges[(i + 1) % 4]!; if (e.x * f.y - e.y * f.x < 0.1) return null; }
  return quad;
}

function at({ width, height, data }: Gray, x: number, y: number): number {
  if (!(x >= 0 && y >= 0 && x < width - 1 && y < height - 1)) return -1;
  const x0 = Math.floor(x), y0 = Math.floor(y), fx = x - x0, fy = y - y0, i = y0 * width + x0;
  return (data[i]! * (1 - fx) + data[i + 1]! * fx) * (1 - fy) + (data[i + width]! * (1 - fx) + data[i + width + 1]! * fx) * fy;
}

/** Fits a line to each side of the black square from its grey edge, and takes the corners from where the lines meet. */
function sharpen(gray: Gray, quad: Point[], by: number): Point[] | null {
  const lines: { x: number; y: number; nx: number; ny: number }[] = [];
  for (let i = 0; i < 4; i++) {
    const p = quad[i]!, q = quad[(i + 1) % 4]!, length = Math.hypot(q[0] - p[0], q[1] - p[1]), nx = (q[1] - p[1]) / length, ny = -(q[0] - p[0]) / length; // Outwards.
    const before = quad[(i + 3) % 4]!, after = quad[(i + 2) % 4]!, depth = (Math.abs((before[0] - p[0]) * nx + (before[1] - p[1]) * ny) + Math.abs((after[0] - q[0]) * nx + (after[1] - q[1]) * ny)) / 2;
    const reach = Math.min(3 + 3 * by, Math.max(2, depth * 0.11)), count = Math.min(24, Math.max(6, Math.round(length / 2.5))), found: [number, number][] = [];
    for (let k = 0; k < count; k++) {
      const along = 0.12 + (0.76 * k) / (count - 1), x = p[0] + (q[0] - p[0]) * along, y = p[1] + (q[1] - p[1]) * along;
      const steps = Math.round(reach * 2), values: number[] = [];
      for (let k2 = -steps; k2 <= steps; k2++) values.push(at(gray, x + (nx * k2 * reach) / steps, y + (ny * k2 * reach) / steps));
      if (values.some((v) => v < 0)) continue;
      const ink = (values[0]! + values[1]!) / 2, paper = (values.at(-1)! + values.at(-2)!) / 2;
      if (paper - ink < MIN_CONTRAST * 0.6) continue;
      // The place of a step with the same area: noise on either side cancels out.
      const lit = values.reduce((sum, v, j) => sum + (j === 0 || j === values.length - 1 ? 0.5 : 1) * (v - ink), 0) / (paper - ink), s = reach - (lit * reach) / steps;
      if (Math.abs(s) < reach) found.push([x + nx * s, y + ny * s]);
    }
    let line: (typeof lines)[number] | null = null, kept = found;
    for (let round = 0; round < 3; round++) {
      if (kept.length < 4) return null;
      const mx = kept.reduce((s, v) => s + v[0], 0) / kept.length, my = kept.reduce((s, v) => s + v[1], 0) / kept.length;
      let xx = 0, xy = 0, yy = 0;
      for (const [x, y] of kept) { xx += (x - mx) ** 2; xy += (x - mx) * (y - my); yy += (y - my) ** 2; }
      const angle = Math.atan2(2 * xy, xx - yy) / 2, now = { x: mx, y: my, nx: -Math.sin(angle), ny: Math.cos(angle) }, off = (v: [number, number]) => Math.abs((v[0] - mx) * now.nx + (v[1] - my) * now.ny);
      line = now;
      const middle = kept.map(off).sort((a, b) => a - b)[kept.length >> 1]!, next = kept.filter((v) => off(v) <= Math.max(0.15, 3 * middle));
      if (next.length === kept.length) break;
      kept = next;
    }
    lines.push(line!);
  }
  const out: Point[] = [];
  for (let i = 0; i < 4; i++) {
    const a = lines[(i + 3) % 4]!, b = lines[i]!, det = a.nx * b.ny - a.ny * b.nx, ca = a.nx * a.x + a.ny * a.y, cb = b.nx * b.x + b.ny * b.y;
    const x = (ca * b.ny - cb * a.ny) / det, y = (a.nx * cb - b.nx * ca) / det;
    if (!(Math.hypot(x - quad[i]![0], y - quad[i]![1]) < 4 + 2 * by)) return null;
    out.push([x, y]);
  }
  return out;
}

const UNIT: Point[] = [[0, 0], [6, 0], [6, 6], [0, 6]];
/** Reads the six by six squares. The outer ring must be black. */
function read(gray: Gray, quad: Point[]): { id: number; turns: number } | null {
  const h = homography(UNIT, quad);
  if (!h) return null;
  const cells: number[] = [];
  for (let r = 0; r < 6; r++) for (let c = 0; c < 6; c++) { let sum = 0; for (const [dx, dy] of [[0.5, 0.5], [0.3, 0.3], [0.7, 0.3], [0.3, 0.7], [0.7, 0.7]] as const) { const value = at(gray, ...map(h, [c + dx, r + dy])); if (value < 0) return null; sum += value; } cells.push(sum / 5); }
  const ring = cells.filter((_, i) => i < 6 || i >= 30 || i % 6 === 0 || i % 6 === 5), ink = ring.reduce((s, v) => s + v, 0) / ring.length, paper = Math.max(...cells);
  if (paper - ink < MIN_CONTRAST) return null;
  const middle = (paper + ink) / 2;
  if (ring.filter((v) => v > middle).length > 1) return null;
  let bits = 0;
  for (let r = 1; r < 5; r++) for (let c = 1; c < 5; c++) bits = (bits << 1) | Number(cells[r * 6 + c]! > middle);
  return decode(bits);
}

/** Keeps the markers that lie together as printed. A wrong one fits no others. */
function onSheet(found: Seen): Seen {
  const ids = [...found.keys()];
  if (ids.length < 2) return new Map();
  const error = (h: number[], id: number) => { const plane = cornersOf(id); return Math.max(...found.get(id)!.map((p, i) => { const q = map(h, p); return Math.hypot(q[0] - plane[i]![0], q[1] - plane[i]![1]); })); };
  const fit = (some: number[]) => homography(some.flatMap((id) => found.get(id)!), some.flatMap(cornersOf));
  const gap = (a: number, b: number) => { const p = CENTRES.get(a)!, q = CENTRES.get(b)!; return Math.hypot(p[0] - q[0], p[1] - q[1]); };
  const pairs = ids.flatMap((a, i) => ids.slice(i + 1).map((b) => [a, b] as const)).sort((p, q) => gap(...q) - gap(...p)).slice(0, 60);
  let best: number[] = [];
  for (const pair of pairs) { const h = fit([...pair]); if (!h) continue; const good = ids.filter((id) => error(h, id) < OFF_MM * 2); if (good.length > best.length) best = good; if (best.length === ids.length) break; }
  const h = best.length >= 2 ? fit(best) : null;
  return new Map(h ? ids.filter((id) => error(h, id) < OFF_MM).map((id) => [id, found.get(id)!]) : []);
}

/** Every block of `by` x `by` pixels as one. */
function smaller(gray: Gray, by: number): Gray {
  if (by === 1) return gray;
  const width = Math.floor(gray.width / by), height = Math.floor(gray.height / by), data = new Uint8Array(width * height);
  for (let y = 0, out = 0; y < height; y++) for (let x = 0; x < width; x++, out++) {
    let sum = 0;
    for (let r = 0; r < by; r++) for (let c = 0, i = (y * by + r) * gray.width + x * by; c < by; c++) sum += gray.data[i + c]!;
    data[out] = sum / (by * by);
  }
  return { width, height, data };
}

/** Shapes are searched in a picture of about `LOOK` pixels, corners are measured in the full one. */
const LOOK = 640;
export function detect(gray: Gray, by = Math.max(1, Math.round(Math.max(gray.width, gray.height) / LOOK))): Seen {
  const small = smaller(gray, by), { width, height } = small, dark = darkMap(small), found: Seen = new Map(), twice = new Set<number>(), limit = (width + height) * 2, step = [1, 1 + width, width, width - 1, -1, -1 - width, -width, 1 - width];
  for (let y = 1; y < height - 1; y++) for (let x = 1, i = y * width + 1; x < width - 1; x++, i++) {
    if (dark[i] !== 1 || dark[i - 1]) continue;
    const path = trace(dark, step, i, limit);
    if (!path || path.length < MIN_SIDE * 3) continue;
    const rough = quadOf(path, width)?.map(([u, v]): Point => [(u + 0.5) * by - 0.5, (v + 0.5) * by - 0.5]), quad = rough && sharpen(gray, rough, by), mark = quad && read(gray, quad);
    if (!mark || !CENTRES.has(mark.id)) continue;
    if (found.has(mark.id)) twice.add(mark.id);
    found.set(mark.id, quad.map((_, k) => quad[(k + mark.turns) % 4]!));
  }
  for (const id of twice) found.delete(id);
  return onSheet(found);
}
export const enough = (seen: Seen) => seen.size >= SHEET.minMarkers;
