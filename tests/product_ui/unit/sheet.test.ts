import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "../../../frontend/product/testing/unit";
import { detect, type Gray } from "../../../frontend/product/src/lib/sheet/detect";
import { CENTRES, cornersOf, decode, patternOf, SHEET } from "../../../frontend/product/src/lib/sheet/layout";
import { homography, map, type Point } from "../../../frontend/product/src/lib/sheet/plane";
import { Lens, poseOf, stationOf } from "../../../frontend/product/src/lib/sheet/pose";
import { apart, Tracker } from "../../../frontend/product/src/lib/sheet/tracker";

/** Drawn pictures of the sheet from exactly known places. No real photo is used here. */
const WIDTH = 540, HEIGHT = 720, FOCAL = 680, R = Math.PI / 180;
interface Shot { az: number; el: number; distance: number; focal?: number; only?: (id: number) => boolean; noise?: number }
function draw({ az, el, distance, focal = FOCAL, only = () => true, noise = 4 }: Shot): Gray {
  const at = [Math.cos(el * R) * Math.cos(az * R), Math.cos(el * R) * Math.sin(az * R), Math.sin(el * R)].map((v) => v * distance), f = at.map((v) => -v / distance), side = Math.hypot(f[0]!, f[1]!), right = [f[1]! / side, -f[0]! / side, 0];
  const down = [f[1]! * right[2]! - f[2]! * right[1]!, f[2]! * right[0]! - f[0]! * right[2]!, f[0]! * right[1]! - f[1]! * right[0]!];
  const project = ([x, y]: Point): Point => { const d = [x - at[0]!, y - at[1]!, -at[2]!], along = (v: number[]) => v.reduce((s, n, i) => s + n * d[i]!, 0), z = along(f); return [(focal * along(right)) / z + (WIDTH - 1) / 2, (focal * along(down)) / z + (HEIGHT - 1) / 2]; };
  const square: Point[] = [[-200, 140], [200, 140], [200, -140], [-200, -140]], back = homography(square.map(project), square)!, data = new Uint8Array(WIDTH * HEIGHT), under = new Int8Array(420 * 298);
  for (const [id, [cx, cy]] of CENTRES) if (id !== 49 && only(id)) for (let v = Math.floor(cy - 13); v <= cy + 13; v++) for (let u = Math.floor(cx - 13); u <= cx + 13; u++) under[(v + 149) * 420 + u + 210] = id;
  const ink = (x: number, y: number) => {
    if (Math.abs(x) > SHEET.width / 2 || Math.abs(y) > SHEET.height / 2) return 110;
    const id = under[(Math.floor(y) + 149) * 420 + Math.floor(x) + 210]!;
    if (id) { const [cx, cy] = CENTRES.get(id)!, u = (x - cx + 12.5) / (25 / 6), v = (cy + 12.5 - y) / (25 / 6); if (u >= 0 && v >= 0 && u < 6 && v < 6) { const c = u | 0, r = v | 0; return c > 0 && r > 0 && c < 5 && r < 5 && patternOf(id) & (1 << (15 - (4 * (r - 1) + c - 1))) ? 225 : 25; } }
    return 225;
  };
  let seed = 1;
  for (let y = 0; y < HEIGHT; y++) for (let x = 0; x < WIDTH; x++) { let sum = 0; for (const [dx, dy] of [[-0.33, -0.33], [0.33, -0.33], [0, 0], [-0.33, 0.33], [0.33, 0.33]] as const) sum += ink(...map(back, [x + dx, y + dy])); seed = (seed * 16807) % 2147483647; data[y * WIDTH + x] = sum / 5 + ((seed / 2147483647) * 2 - 1) * noise; }
  return { width: WIDTH, height: HEIGHT, data };
}
const size = { width: WIDTH, height: HEIGHT }, lens = { fx: FOCAL, fy: FOCAL, cx: (WIDTH - 1) / 2, cy: (HEIGHT - 1) / 2 };
const missed = (shot: Shot, station: { az: number; el: number } | null) => (station ? apart(shot, station) : 180);

describe("the printed sheet", () => {
  it("is the one of capture/sheet.py", () => {
    const made = JSON.parse(readFileSync(resolve(process.cwd(), "../../tests/product_ui/sheet/layout.json"), "utf8")) as { version: string; centres: Record<string, [number, number]>; bits: number[]; markerMm: number };
    expect(SHEET.version).toBe(made.version);
    expect(SHEET.marker).toBe(made.markerMm);
    expect([...CENTRES.keys()].sort((a, b) => a - b)).toEqual(Object.keys(made.centres).map(Number).sort((a, b) => a - b));
    for (const [id, [x, y]] of CENTRES) { expect(made.centres[id]![0]).toBeCloseTo(x, 6); expect(made.centres[id]![1]).toBeCloseTo(y, 6); }
    expect(made.bits.map((_, id) => patternOf(id))).toEqual(made.bits);
  });
  it("reads every marker in every turn, and forgives one wrong square", () => {
    for (let id = 0; id < 50; id++) { expect(decode(patternOf(id))).toEqual({ id, turns: 0 }); expect(decode(patternOf(id) ^ 4)).toEqual({ id, turns: 0 }); }
    expect(decode(0)).toBeNull();
    expect(cornersOf(49)).toEqual([[12.5, 12.5], [37.5, 12.5], [37.5, -12.5], [12.5, -12.5]]);
  });
});

describe("finding the camera", () => {
  it("matches the true place from all sides", () => {
    for (const shot of [{ az: 10, el: 35, distance: 450 }, { az: 130, el: 55, distance: 480 }, { az: 255, el: 28, distance: 520 }]) {
      const pose = poseOf(detect(draw(shot)), lens)!, station = stationOf(pose)!;
      expect(missed(shot, station)).toBeLessThan(0.5);
      expect(Math.abs(station.distance / shot.distance - 1)).toBeLessThan(0.01);
      expect(pose.rmsPx).toBeLessThan(0.5);
      expect(station.offAxis).toBeLessThan(1);
    }
  });
  it("still works with a few markers, and says that it is less sure", () => {
    const shot = { az: 40, el: 40, distance: 450 }, seen = detect(draw(shot)), three = [...seen.keys()].slice(0, 3), all = poseOf(seen, lens)!, few = poseOf(detect(draw({ ...shot, only: (id) => three.includes(id) })), lens)!;
    expect(few.markers).toBe(3);
    expect(missed(shot, stationOf(few))).toBeLessThan(10);
    expect(few.angleSd).toBeGreaterThan(all.angleSd);
    expect(poseOf(detect(draw({ ...shot, only: (id) => id === three[0] })), lens)).toBeNull();
    expect(detect(draw({ ...shot, only: () => false })).size).toBe(0);
  });
  it("drops a marker that does not lie on the sheet", () => {
    const seen = detect(draw({ az: 0, el: 50, distance: 450 })), moved = new Map(seen).set(3, seen.get(20)!);
    expect(seen.size).toBeGreaterThan(30);
    expect(poseOf(moved, lens)!.rmsPx).toBeGreaterThan(poseOf(seen, lens)!.rmsPx);
  });
  it("measures the lens from several directions, and not from one", () => {
    const own = new Lens(size), focal = 600;
    own.add(detect(draw({ az: 0, el: 40, distance: 430, focal })));
    expect(own.add(detect(draw({ az: 3, el: 40, distance: 430, focal })))).toBe(false); // The same view says nothing new.
    expect(own.focal).toBeNull();
    for (const az of [60, 120, 200]) own.add(detect(draw({ az, el: az === 120 ? 60 : 35, distance: 430, focal })));
    expect(Math.abs(own.focal! / focal - 1)).toBeLessThan(0.02);
    expect(own.error!).toBeLessThan(0.02);
  }, 20_000);
});

describe("following the camera", () => {
  const near = draw({ az: 20, el: 40, distance: 450 }), step = draw({ az: 24, el: 40, distance: 450 }), far = draw({ az: 200, el: 40, distance: 450 }), empty = draw({ az: 20, el: 40, distance: 450, only: () => false });
  it("gives a place with its source, or a reason and no place", () => {
    const tracker = new Tracker(), first = tracker.next(near, 0, 5000.4);
    expect(first.pose).toMatchObject({ knowledge: "estimated", measurementSource: "marker", coordinateFrame: "sheet_z_up_mm", timestamp: 5000, calibrationId: null, reason: null });
    expect(first.pose.azimuth!).toBeCloseTo(20, 0);
    expect(first.speed).toBeNull();
    expect(first.lens.source).toBe("assumed");
    expect(first.plate!.inside).toBe(true);
    const lost = tracker.next(empty, 100, 5100);
    expect(lost.pose).toMatchObject({ knowledge: "unknown", measurementSource: "none", azimuth: null, position: null, trackingConfidence: null, reason: "sheet_not_visible" });
    expect(tracker.next(near, 200, 5200).pose.reason).toBeNull();
  });
  it("sees movement", () => {
    const tracker = new Tracker();
    tracker.next(near, 0, 0);
    expect(tracker.next(near, 100, 0).speed).toBe(0);
    expect(tracker.next(step, 200, 0).speed!).toBeGreaterThan(0.1);
  });
  it("does not believe one jump, but two pictures that agree", () => {
    const tracker = new Tracker();
    tracker.next(near, 0, 0);
    expect(tracker.next(far, 100, 0).pose.reason).toBe("place_jumped");
    expect(tracker.next(near, 200, 0).pose.reason).toBeNull();
    expect(tracker.next(far, 300, 0).pose.reason).toBe("place_jumped");
    expect(tracker.next(far, 400, 0).pose.azimuth!).toBeCloseTo(200, 0);
  });
  it("uses the lens and the marker places of the server, scaled to its own picture", () => {
    const tracker = new Tracker(), corners = Object.fromEntries([...CENTRES.keys()].map((id) => [id, cornersOf(id).map(([x, y]) => [x + 5, y, 0])]));
    tracker.calibration = { calibrationId: "lens-1", imageSize: [WIDTH * 2, HEIGHT * 2], fx: FOCAL * 2, fy: FOCAL * 2, cx: WIDTH - 0.5, cy: HEIGHT - 0.5, distortion: [0, 0, 0, 0, 0], lensKnowledge: "measured", layoutKnowledge: "measured", markerCorners: corners as never };
    const { pose, lens: used } = tracker.next(near, 0, 0);
    expect(used).toEqual({ focal: FOCAL, source: "server" });
    expect(pose).toMatchObject({ knowledge: "measured", calibrationId: "lens-1" });
    expect(pose.position![0]).toBeCloseTo(Math.cos(40 * R) * Math.cos(20 * R) * 450 + 5, -1);
    tracker.calibration = null;
    expect(tracker.next(near, 2000, 0).pose).toMatchObject({ knowledge: "estimated", calibrationId: null });
  });
});
