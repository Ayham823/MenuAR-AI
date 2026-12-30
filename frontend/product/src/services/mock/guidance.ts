/**
 * Scripted capture guidance for demonstrations and tests.
 *
 * The order of viewpoints and every outcome below is fixed in advance. Nothing here reads a camera
 * frame, scores a view or chooses one: that is the job of the real guidance engine (E06), which
 * replaces this file through CaptureGuidanceService.
 */
import type { CaptureGuidanceService, GuidanceChannel, GuidanceCommand } from "../../contracts/services";
import type { CameraPose, DecisionAction, GuidanceCode, GuidanceConnection, GuidanceEvent, Id, Level, Viewpoint } from "../../contracts/types";
import { find, newId, type MockStore } from "./store";

export const SCENARIOS = ["smooth", "retakes", "extra", "offline", "sparse"] as const;
export type Scenario = (typeof SCENARIOS)[number];

type Point = Pick<Viewpoint, "id"> & Pick<CameraPose, "azimuthDeg" | "elevationDeg">;
const ring = (name: string, count: number, elevationDeg: number, offset = 0): Point[] =>
  Array.from({ length: count }, (_, i) => ({ id: `${name}-${offset + (i * 360) / count}`, azimuthDeg: offset + (i * 360) / count, elevationDeg }));
export const PLAN: readonly Point[] = [...ring("low", 12, 30), ...ring("high", 4, 60, 45)];
const EXTRA: readonly Point[] = [{ id: "extra-180", azimuthDeg: 180, elevationDeg: 18 }, { id: "extra-285", azimuthDeg: 285, elevationDeg: 18 }];

interface Trouble { code: GuidanceCode; kind: "wait" | "reject" | "drop" }
const TROUBLE: Record<Scenario, Record<string, Trouble>> = {
  smooth: { "low-90": { code: "hold_still", kind: "wait" } },
  retakes: { "low-60": { code: "too_blurry", kind: "reject" }, "low-150": { code: "improve_light", kind: "wait" }, "low-240": { code: "tracking_lost", kind: "wait" }, "high-45": { code: "too_blurry", kind: "reject" } },
  extra: {},
  offline: { "low-120": { code: "hold_still", kind: "drop" } },
  sparse: { "low-30": { code: "too_blurry", kind: "reject" }, "low-90": { code: "improve_light", kind: "wait" } },
};
/** The sparse script gives up after this many photos. */
const SPARSE_STOP = 7;

const turn = (from: number, to: number) => ((to - from + 540) % 360) - 180;
const toward = (from: number, to: number, step: number) => (Math.abs(to - from) <= step ? to : from + Math.sign(to - from) * step);

type Phase = "calibrate" | "move" | "wait" | "hold" | "judged" | "done";

export class ScriptedGuidance implements GuidanceChannel {
  private pose: CameraPose = { azimuthDeg: 330, elevationDeg: 44, distanceCm: 58 };
  private queue: Point[];
  private accepted: Set<string>;
  private rejected = new Set<string>();
  private solved = new Set<string>();
  private phase: Phase = "calibrate";
  private left = 1200;
  private automatic = true;
  private paused = false;
  private offline = 0;
  private sequence = 0;
  private photo: GuidanceEvent["photo"] = null;
  private timer: ReturnType<typeof setInterval>;
  private rejectedCount: number;

  constructor(
    private store: MockStore,
    private sessionId: Id,
    private listener: { event(event: GuidanceEvent): void; connection(state: GuidanceConnection): void },
  ) {
    const session = find(store.data.sessions, sessionId);
    this.scenario = (SCENARIOS as readonly string[]).includes(session.scenario) ? (session.scenario as Scenario) : "smooth";
    this.accepted = new Set(store.data.progress[sessionId] ?? []);
    this.rejectedCount = session.rejectedCount;
    this.queue = this.points().filter((point) => !this.accepted.has(point.id));
    if (this.accepted.size) this.pose = { azimuthDeg: this.queue[0]?.azimuthDeg ?? 0, elevationDeg: 34, distanceCm: 40 };
    listener.connection("connecting");
    this.timer = setInterval(() => this.tick(100), 100);
  }
  private scenario: Scenario;

  private points() {
    return this.scenario === "extra" ? [...PLAN, ...EXTRA] : PLAN;
  }

  send(command: GuidanceCommand) {
    if (command.type === "pause") this.paused = true;
    if (command.type === "resume") this.paused = false;
    if (command.type === "set_mode") this.automatic = command.automatic;
    if (command.type === "accept_light" && this.phase === "wait") this.left = 0;
    if (command.type === "shutter" && !this.paused && !this.offline) {
      if (this.phase === "hold") this.judge();
      else if (this.phase === "move" || this.phase === "wait") this.reject(this.steer() ?? "hold_still");
    }
    if (command.type !== "shutter") this.emit();
  }
  close() {
    clearInterval(this.timer);
    this.listener.connection("closed");
  }

  private tick(ms: number) {
    const step = ms * this.store.options.speed;
    if (this.sequence === 0) this.listener.connection("live");
    if (this.offline > 0) {
      this.offline -= step;
      if (this.offline <= 0) { this.offline = 0; this.listener.connection("live"); }
      else return;
    }
    if (this.paused || this.phase === "done") { if (this.sequence === 0) this.emit(); return; }
    this.left -= step;
    const target = this.queue[0];
    if (!target) return this.finish("stop_complete");
    if (this.phase === "calibrate" && this.left <= 0) this.phase = "move";
    else if (this.phase === "move") {
      const k = step / 1000;
      this.pose = {
        azimuthDeg: (this.pose.azimuthDeg + toward(0, turn(this.pose.azimuthDeg, target.azimuthDeg), 34 * k) + 360) % 360,
        elevationDeg: toward(this.pose.elevationDeg, target.elevationDeg, 22 * k),
        distanceCm: toward(this.pose.distanceCm, 40, 16 * k),
      };
      if (!this.steer()) this.arrive(target);
    } else if (this.phase === "wait" && this.left <= 0) { this.phase = "hold"; this.left = 1000; }
    else if (this.phase === "hold" && this.automatic && this.left <= 0) this.judge();
    else if (this.phase === "judged" && this.left <= 0) { this.photo = null; this.phase = "move"; }
    this.emit();
  }

  /** Words for the remaining distance to the scripted pose. */
  private steer(): GuidanceCode | null {
    const target = this.queue[0];
    if (!target) return null;
    const side = turn(this.pose.azimuthDeg, target.azimuthDeg), up = target.elevationDeg - this.pose.elevationDeg, far = this.pose.distanceCm - 40;
    if (Math.abs(far) > 6) return far > 0 ? "closer" : "farther";
    if (target.id.startsWith("extra") && Math.abs(side) > 20) return target.id === "extra-180" ? "capture_back" : "extra_view";
    if (Math.abs(side) > 1.5) return side > 0 ? "move_right" : "move_left";
    if (Math.abs(up) > 1.5) return up > 0 ? "raise" : "lower";
    return Math.abs(far) > 0.5 ? (far > 0 ? "closer" : "farther") : null;
  }

  private trouble(point: Point): Trouble | null {
    return this.solved.has(point.id) ? null : (TROUBLE[this.scenario][point.id] ?? null);
  }

  private arrive(point: Point) {
    const trouble = this.trouble(point);
    if (trouble?.kind === "drop") {
      this.solved.add(point.id);
      this.offline = 4000;
      this.listener.connection("interrupted");
    }
    if (trouble?.kind === "wait") {
      this.solved.add(point.id);
      this.phase = "wait";
      this.waiting = trouble.code;
      this.left = trouble.code === "hold_still" ? 900 : 2600;
    } else { this.phase = "hold"; this.left = 1000; }
  }
  private waiting: GuidanceCode = "hold_still";

  private judge() {
    const point = this.queue[0]!, trouble = this.trouble(point);
    if (trouble?.kind === "reject") { this.solved.add(point.id); return this.reject(trouble.code); }
    this.photo = { id: newId(), viewpointId: point.id, disposition: "accepted", code: null };
    this.accepted.add(point.id);
    this.rejected.delete(point.id);
    this.queue.shift();
    this.save();
    this.phase = "judged";
    this.left = 450;
    if (this.scenario === "sparse" && this.accepted.size >= SPARSE_STOP) return this.finish("stop_incomplete");
    this.emit();
  }
  private reject(code: GuidanceCode) {
    const point = this.queue[0]!;
    this.photo = { id: newId(), viewpointId: point.id, disposition: "rejected", code };
    this.rejected.add(point.id);
    this.rejectedCount++;
    this.save();
    this.phase = "judged";
    this.left = 1500;
    this.emit();
  }
  private save(status?: "completed" | "incomplete") {
    this.store.change((draft) => {
      const session = find(draft.sessions, this.sessionId);
      session.acceptedCount = this.accepted.size;
      session.rejectedCount = this.rejectedCount;
      session.plannedCount = this.points().length;
      session.updatedAt = new Date().toISOString();
      if (status) session.status = status;
      draft.progress[this.sessionId] = [...this.accepted];
    });
  }
  private finish(action: "stop_complete" | "stop_incomplete") {
    if (this.phase === "done") return;
    this.phase = "done";
    this.outcome = action;
    this.save(action === "stop_complete" ? "completed" : "incomplete");
    this.emit();
    clearInterval(this.timer);
  }
  private outcome: "stop_complete" | "stop_incomplete" = "stop_complete";

  private instruction(): [DecisionAction, GuidanceCode] {
    if (this.phase === "done") return [this.outcome, this.outcome === "stop_complete" ? "complete" : "not_enough_views"];
    if (this.phase === "calibrate") return ["calibrate", "show_marker"];
    if (this.phase === "judged") return this.photo?.disposition === "rejected" ? ["retake", this.photo.code ?? "hold_still"] : ["capture", "hold_still"];
    if (this.phase === "wait") return ["correct", this.waiting];
    if (this.phase === "hold") return ["capture", "hold_still"];
    return ["correct", this.steer() ?? "hold_still"];
  }

  private emit() {
    const [action, code] = this.instruction(), target = this.phase === "done" ? undefined : this.queue[0];
    const lost = code === "tracking_lost", far = Math.abs(this.pose.distanceCm - 40), high = target ? Math.abs(this.pose.elevationDeg - target.elevationDeg) : 0;
    const grade = (value: number, warn: number, bad: number): Level => (value > bad ? "bad" : value > warn ? "warn" : "ok");
    this.listener.event({
      sessionId: this.sessionId, sequence: ++this.sequence, action, code,
      pose: lost ? { value: null, knowledge: "unknown", reason: "Tracking lost" } : { value: { ...this.pose }, knowledge: "estimated", reason: "Scripted position" },
      target: target ? { azimuthDeg: target.azimuthDeg, elevationDeg: target.elevationDeg, distanceCm: 40, viewpointId: target.id } : null,
      viewpoints: this.points().filter((point) => !point.id.startsWith("extra") || this.accepted.size >= PLAN.length).map((point) => ({
        ...point,
        state: this.accepted.has(point.id) ? "accepted" : point.id === target?.id ? "target" : this.rejected.has(point.id) ? "rejected" : point.id.startsWith("extra") ? "extra" : "missing",
      })),
      distance: grade(far, 3, 9), height: grade(high, 4, 14),
      sharpness: code === "too_blurry" ? "bad" : code === "hold_still" && this.phase === "wait" ? "warn" : "ok",
      light: code === "improve_light" ? "bad" : "ok",
      countdown: this.phase === "hold" && this.automatic ? Math.max(0, this.left / 1000) : null,
      photo: this.photo,
    });
  }
}

export const mockGuidance = (store: MockStore): CaptureGuidanceService => ({
  connect: (sessionId, listener) => new ScriptedGuidance(store, sessionId, listener),
});
