import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "../../../frontend/product/testing/unit";
import type { Decision, Research } from "../../../frontend/product/src/contracts/e06";
import { findCapability } from "../../../frontend/product/src/lib/capability";
import { distanceOff, Follower, followed, holdOf, LIMITS, offsetTo, refusal, type Now } from "../../../frontend/product/src/lib/follow";
import { Meter, summary } from "../../../frontend/product/src/lib/meter";
import { TurnCheck, turned, turnOf } from "../../../frontend/product/src/lib/motion";
import { unknownPose, type Tracked } from "../../../frontend/product/src/lib/sheet/tracker";

/** FIXTURES: made-up decisions and places. None of them is an answer of FA-MONBV. */
const now: Now = { stateRevision: 3, capturesSha256: "a", clock: 1000 };
const decision = (azimuth: number, elevation: number, more: Partial<Decision> = {}): Decision => ({ sessionId: "s", decisionId: `to-${azimuth}-${elevation}`, stateRevision: 3, capturesSha256: "a", calibrationId: null, researchVersion: "fixture", strategy: "fixture", action: "MOVE_TO_TARGET", targetPose: { coordinateFrame: "sheet_z_up_mm", azimuth, elevation, distance: null }, coverageEstimate: null, issuedAt: 0, validUntil: 5000, ...more });
const research = (found: Decision | null, more: Partial<Research> = {}): Research => ({ state: found ? "ACTIVE" : null, decision: found, unavailable: null, calibration: null, ...more });
const seen = (azimuth: number, elevation: number, more: Partial<Tracked> = {}, confidence = 0.99): Tracked => ({ pose: { ...unknownPose("x", 0), knowledge: "estimated", measurementSource: "marker", coordinateFrame: "sheet_z_up_mm", azimuth, elevation, distance: 400, trackingConfidence: confidence, reason: null }, speed: 0, plate: { share: 0.5, inside: true }, light: 120, lens: { focal: 900, source: "assumed" }, ms: 5, ...more });
const nothing = (): Tracked => ({ ...seen(0, 0), pose: unknownPose("sheet_not_visible", 0), speed: null, plate: null });

describe("the way to the target", () => {
  it("is measured around the circle, on the short side", () => {
    expect(offsetTo({ azimuth: 10, elevation: 40 }, { azimuth: 350, elevation: 40 }).turn).toBe(20);
    expect(offsetTo({ azimuth: 350, elevation: 40 }, { azimuth: 10, elevation: 40 }).turn).toBe(-20);
    expect(offsetTo({ azimuth: 90, elevation: 0 }, { azimuth: 0, elevation: 0 }).total).toBeCloseTo(90);
    expect(offsetTo({ azimuth: 180, elevation: 88 }, { azimuth: 0, elevation: 88 }).total).toBeCloseTo(4); // Above the food the way around means little.
  });
  it("is one instruction at a time", () => {
    const say = (target: Decision, at: Tracked) => new Follower().next(research(target), now, at, 0);
    expect(say(decision(90, 40), seen(0, 40))).toBe("right");
    expect(say(decision(15, 40), seen(0, 40))).toBe("right_little");
    expect(say(decision(0, 40), seen(90, 40))).toBe("left");
    expect(say(decision(345, 40), seen(0, 40))).toBe("left_little");
    expect(say(decision(0, 70), seen(0, 30))).toBe("raise");
    expect(say(decision(0, 20), seen(0, 60))).toBe("lower");
    expect(say(decision(0, 40), seen(0, 40, {}, 0.2))).toBe("unsure");
    expect(say(decision(0, 40), seen(0, 40, { plate: { share: 1.2, inside: false } }))).toBe("farther");
    expect(say(decision(0, 40), seen(0, 40, { plate: { share: 0.5, inside: false } }))).toBe("whole_dish");
    expect(say(decision(0, 40), seen(0, 40, { plate: { share: 0.1, inside: true } }))).toBe("closer");
    expect(say(decision(90, 40), seen(0, 40, { light: 10 }))).toBe("dark");
    expect(say(decision(90, 40), nothing())).toBe("find_sheet");
    expect(say(decision(90, 40, { targetPose: { coordinateFrame: "display_z_up", azimuth: 90, elevation: 40, distance: null } }), seen(0, 40))).toBe("other_frame");
  });
  it("leads to a distance only when research names one", () => {
    const far = (distance: number | null, more = {}) => decision(0, 40, { decisionId: `far-${distance}`, targetPose: { coordinateFrame: "sheet_z_up_mm", azimuth: 0, elevation: 40, distance }, ...more }), say = (target: Decision) => { const follower = new Follower(); follower.next(research(target), now, seen(0, 40), 0); return follower.next(research(target), now, seen(0, 40), 600); }; // The phone is 400 mm away.
    expect(say(far(null))).toBe("reached");
    expect(say(far(420))).toBe("reached");
    expect(say(far(300))).toBe("closer");
    expect(say(far(600))).toBe("back_off");
    expect(distanceOff({ distance: null }, { distance: 400 })).toBeNull();
    expect(distanceOff({ distance: 400 }, { distance: 440 })).toBeCloseTo(0.1);
  });
  it("names no direction without a decision", () => {
    const follower = new Follower();
    expect(follower.next(null, now, seen(0, 40), 0)).toBe("waiting");
    expect(follower.next(research(null, { unavailable: "no_pose" }), now, seen(0, 40), 1)).toBe("unavailable");
    expect(follower.offset).toBeNull();
  });
  it("arrives only when the phone is there and still, and leaves with some slack", () => {
    const follower = new Follower(), goal = research(decision(30, 40)), at = (time: number, azimuth: number, more: Partial<Tracked> = {}) => follower.next(goal, now, seen(azimuth, 40, more), time);
    expect(at(0, 0)).toBe("right");
    expect(at(100, 26, { speed: 0.4 })).toBe("hold_still");
    expect(at(200, 27)).toBe("hold_still");
    expect(at(200 + LIMITS.stillMs, 27)).toBe("reached");
    expect(at(900, 19.5)).toBe("reached"); // 8 degrees: still there.
    expect(at(1000, 15)).toBe("right_little");
  });
  it("keeps quiet for a moment when the sheet is hidden, but never takes that for an arrival", () => {
    const follower = new Follower(), goal = research(decision(0, 40));
    follower.next(goal, now, seen(0, 40), 0);
    expect(follower.next(goal, now, seen(0, 40), 600)).toBe("reached");
    expect(follower.next(goal, now, nothing(), 700)).toBe("hold_still");
    expect(follower.lost).toBe(false);
    expect(follower.next(goal, now, null, 700 + LIMITS.lostMs)).toBe("find_sheet");
    expect(follower.lost).toBe(true);
    expect(follower.arrived).toBe(false);
  });
  it("starts again with a new decision", () => {
    const follower = new Follower();
    follower.next(research(decision(0, 40)), now, seen(0, 40), 0);
    expect(follower.next(research(decision(0, 40)), now, seen(0, 40), 600)).toBe("reached");
    expect(follower.next(research(decision(120, 40)), now, seen(0, 40), 700)).toBe("right");
  });
});

describe("old decisions", () => {
  it("are refused with the words of the bridge", () => {
    const fine = decision(0, 40);
    expect(refusal(fine, null, now)).toBeNull();
    expect(refusal(fine, null, { ...now, stateRevision: 4 })).toBe("photos_changed");
    expect(refusal(fine, null, { ...now, capturesSha256: "b" })).toBe("photos_changed");
    expect(refusal(fine, null, { ...now, clock: 5000 })).toBe("too_old");
    expect(refusal(fine, { calibrationId: "c" } as never, now)).toBe("calibration_changed");
    expect(followed(research({ ...fine, action: "STOP", targetPose: null }), now)).toBeNull();
    const rules = readFileSync(resolve(process.cwd(), "../../integration/e06/execution.py"), "utf8");
    for (const word of ["photos_changed", "calibration_changed", "too_old"]) expect(rules).toContain(`"${word}"`);
  });
});

describe("the automatic shutter", () => {
  const ready = { automatic: true, consent: true, open: true, busy: false, decision: decision(0, 40), instruction: "reached" as const, sinceLast: 9999 };
  it("needs every condition", () => {
    expect(holdOf(ready)).toBeNull();
    expect(holdOf({ ...ready, automatic: false })).toBe("off");
    expect(holdOf({ ...ready, consent: false })).toBe("no_consent");
    expect(holdOf({ ...ready, open: false })).toBe("closed");
    expect(holdOf({ ...ready, decision: null })).toBe("no_decision");
    expect(holdOf({ ...ready, busy: true })).toBe("busy");
    expect(holdOf({ ...ready, sinceLast: 100 })).toBe("pausing");
    for (const instruction of ["hold_still", "whole_dish", "farther", "right", "unsure", "find_sheet"] as const) expect(holdOf({ ...ready, instruction })).toBe("not_ready");
  });
});

describe("the contract", () => {
  const schema = JSON.parse(readFileSync(resolve(process.cwd(), "../../integration/e06/contract.schema.json"), "utf8")) as { $defs: Record<string, { properties: Record<string, unknown>; required?: string[] }> };
  it("knows every field of a place that the phone sends, and nothing else", () => {
    expect(Object.keys(unknownPose("x", 1)).sort()).toEqual(Object.keys(schema.$defs.CameraPose!.properties).sort());
  });
  it("has the fields that the page reads", () => {
    for (const name of ["decisionId", "stateRevision", "capturesSha256", "calibrationId", "action", "targetPose", "coverageEstimate", "unseenRegions", "expectedGain", "stoppingReason", "explanation", "issuedAt", "validUntil"]) expect(schema.$defs.Decision!.properties).toHaveProperty(name);
    for (const name of ["calibrationId", "imageSize", "fx", "fy", "cx", "cy", "distortion", "lensKnowledge", "layoutKnowledge", "markerCorners"]) expect(schema.$defs.Calibration!.properties).toHaveProperty(name);
  });
});

describe("the motion sensors", () => {
  it("are only compared with the sheet, by the size of the turn", () => {
    expect(turned(turnOf(0, 0, 0), turnOf(0, 0, 0))).toBeCloseTo(0);
    expect(turned(turnOf(10, 60, 5), turnOf(100, 60, 5))).toBeCloseTo(90);
    expect(turned(turnOf(0, 20, 0), turnOf(0, 50, 0))).toBeCloseTo(30);
    const check = new TurnCheck();
    check.sheet(turnOf(0, 0, 0), 0); // Nothing heard from the sensors yet.
    for (const [time, sensors, sheet] of [[0, 0, 40], [5000, 30, 72], [20_000, 30, 75]] as const) { check.sensors(turnOf(sensors, 50, 0), time); check.sheet(turnOf(sheet, 0, 0), time + 50); }
    const { degreesApart } = check.report();
    const size = turned(turnOf(0, 50, 0), turnOf(30, 50, 0));
    expect(degreesApart.within10s!.most).toBeCloseTo(Math.abs(size - 32), 1);
    expect(degreesApart.within30s!.most).toBeCloseTo(Math.abs(size - 35), 1);
  });
  it("say when the phone refuses them", async () => {
    expect(await new TurnCheck().start({} as never)).toBe(false);
    expect(await new TurnCheck().start({ DeviceOrientationEvent: { requestPermission: async () => "denied" } } as never)).toBe(false);
  });
});

describe("the phone report", () => {
  const capability = { secure: true, camera: true, worker: true, videoFrames: true, webxr: false, motion: "none" as const, wakeLock: false, modes: ["MARKER_BASED" as const] };
  it("sums up what was measured and leaves the rest empty", () => {
    expect(summary([])).toBeNull();
    expect(summary([1, 2, 3, 4])).toEqual({ count: 4, middle: 2, p95: 4, most: 4 });
    const meter = new Meter();
    expect(meter.report({ capability, camera: null }).tracking.readingMs).toBeNull();
    meter.target("d", 0);
    for (let i = 0; i <= 10; i++) meter.frame(i >= 3 && i < 6 ? nothing() : seen(0, 40), 20, i * 500);
    meter.photo("accepted", "automatic", 300, 4, 6000);
    meter.shown(8); meter.shown(20); meter.shown(3); // The stream began again.
    meter.target("e", 7500);
    const made = meter.report({ capability, camera: null });
    expect(made.tracking).toMatchObject({ cameraPictures: 23, picturesNotRead: 12 });
    expect(made.guidance.secondsFromPhotoToNextView).toMatchObject({ count: 1, middle: 1.5 });
    expect(made.tracking).toMatchObject({ pictures: 11, perSecond: 2.2, withPlace: 8, withoutPlace: { sheet_not_visible: 3 }, secondsWithoutPlace: { count: 1, middle: 1.5 } });
    expect(made.guidance).toMatchObject({ secondsToTarget: { middle: 6 }, degreesFromTargetAtPhoto: { middle: 4 } });
    expect(made.photos).toMatchObject({ automatic_accepted: 1 });
  });
  it("asks the browser instead of guessing", async () => {
    const scope = (navigator: object, more: object = {}) => ({ navigator, isSecureContext: true, Worker: class {}, ...more }) as never;
    expect((await findCapability(scope({}))).modes).toEqual(["TRACKING_UNAVAILABLE"]);
    const phone = await findCapability(scope({ mediaDevices: { getUserMedia() {} } }, { DeviceMotionEvent: { requestPermission() {} } }));
    expect(phone).toMatchObject({ webxr: false, motion: "needs_permission", modes: ["MARKER_BASED", "MANUAL_FALLBACK"] });
    expect((await findCapability(scope({ xr: { isSessionSupported: async () => { throw new Error("no"); } } }))).webxr).toBeNull();
  });
});
