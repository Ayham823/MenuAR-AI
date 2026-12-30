import { afterEach, beforeEach, describe, expect, it, vi } from "../../../frontend/product/testing/unit";
import type { GuidanceConnection, GuidanceEvent } from "../../../frontend/product/src/contracts/types";
import { createMockServices } from "../../../frontend/product/src/services/mock";
import { SCENARIOS } from "../../../frontend/product/src/services/mock/guidance";
import { id } from "../../../frontend/product/src/services/mock/seed";

beforeEach(() => { localStorage.clear(); vi.useFakeTimers(); });
afterEach(() => vi.useRealTimers());

function open(scenario: string) {
  const services = createMockServices(), events: GuidanceEvent[] = [], links: GuidanceConnection[] = [];
  const sessionId = services.store.change((draft) => {
    const session = { ...draft.sessions[0]!, id: id(9000), scenario, status: "active" as const, acceptedCount: 0, rejectedCount: 0, jobId: null };
    draft.sessions.push(session);
    return session.id;
  });
  const connect = () => services.guidance.connect(sessionId, { event: (event) => events.push(event), connection: (state) => links.push(state) });
  const until = (test: (event: GuidanceEvent) => boolean, seconds = 240) => { for (let i = 0; i < seconds * 10; i++) { vi.advanceTimersByTime(100); const last = events.at(-1); if (last && test(last)) return last; } throw new Error(`Not reached in ${scenario}`); };
  return { services, events, links, connect, until, session: () => services.store.data.sessions.find((s) => s.id === sessionId)! };
}
const accepted = (event: GuidanceEvent) => event.viewpoints.filter((v) => v.state === "accepted").length;

describe.each(SCENARIOS.map((name) => [name]))("script %s", (name) => {
  it("ends, and every message keeps the contract", () => {
    const run = open(name);
    run.connect();
    const last = run.until((event) => event.action.startsWith("stop"));
    expect(last.action).toBe(name === "sparse" ? "stop_incomplete" : "stop_complete");
    expect(run.session().status).toBe(name === "sparse" ? "incomplete" : "completed");
    expect(accepted(last)).toBe({ smooth: 16, retakes: 16, offline: 16, extra: 18, sparse: 7 }[name]);
    run.events.forEach((event, i) => {
      if (i) expect(event.sequence).toBe(run.events[i - 1]!.sequence + 1);
      if (event.countdown !== null) expect(event.action).toBe("capture");
      if (event.pose.value === null) expect(event.pose.knowledge).toBe("unknown");
      else expect(event.pose.knowledge).toBe("estimated"); // A script never claims a measured pose.
      expect(event.viewpoints.filter((v) => v.state === "target").length).toBeLessThanOrEqual(1);
    });
  });
});

it("shows blur, low light and lost tracking in the retake script", () => {
  const run = open("retakes");
  run.connect();
  run.until((event) => event.action === "stop_complete");
  const codes = new Set(run.events.map((event) => event.code));
  for (const code of ["too_blurry", "improve_light", "tracking_lost"] as const) expect(codes.has(code), code).toBe(true);
  expect(run.session().rejectedCount).toBe(2);
});
it("asks for the back and one more side in the extra script", () => {
  const run = open("extra");
  run.connect();
  run.until((event) => event.action === "stop_complete");
  const codes = run.events.map((event) => event.code);
  expect(codes).toContain("capture_back");
  expect(codes).toContain("extra_view");
});
it("reports the dropped connection and carries on", () => {
  const run = open("offline");
  run.connect();
  run.until((event) => event.action === "stop_complete");
  expect(run.links).toEqual(["connecting", "live", "interrupted", "live"]);
});
it("waits while paused and takes no photo by itself in manual mode", () => {
  const run = open("smooth"), channel = run.connect();
  run.until((event) => accepted(event) === 1);
  channel.send({ type: "pause" });
  const count = run.events.length;
  vi.advanceTimersByTime(20_000);
  expect(run.events.length).toBe(count);
  channel.send({ type: "resume" });
  channel.send({ type: "set_mode", automatic: false });
  run.until((event) => event.action === "capture" && !event.photo);
  vi.advanceTimersByTime(20_000);
  expect(accepted(run.events.at(-1)!)).toBe(1);
  expect(run.events.at(-1)!.countdown).toBeNull();
  channel.send({ type: "shutter" });
  expect(accepted(run.events.at(-1)!)).toBe(2);
});
it("rejects a photo taken away from the target", () => {
  const run = open("smooth"), channel = run.connect();
  run.until((event) => event.action === "correct");
  channel.send({ type: "shutter" });
  expect(run.events.at(-1)).toMatchObject({ action: "retake", photo: { disposition: "rejected" } });
});
it("resumes with the accepted views after it was closed", () => {
  const run = open("smooth"), first = run.connect();
  run.until((event) => accepted(event) === 5);
  first.close();
  const count = run.events.length;
  vi.advanceTimersByTime(5_000);
  expect(run.events.length).toBe(count); // A closed channel is silent.
  run.connect();
  vi.advanceTimersByTime(200);
  expect(accepted(run.events.at(-1)!)).toBe(5);
});
