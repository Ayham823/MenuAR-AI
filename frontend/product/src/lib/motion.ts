/**
 * Compares how far the phone turned by its own motion sensors with how far it turned by the printed sheet.
 * This measures what tracking without the sheet could rest on. It never gives a place, and nothing on the page follows it.
 */
import type { Vector } from "../contracts/e06";
import { summary } from "./meter";

export type Turn = readonly [Vector, Vector, Vector];
const R = Math.PI / 180;
/** Rows of the rotation that the W3C device orientation angles stand for (Z, then X, then Y). */
export function turnOf(alpha: number, beta: number, gamma: number): Turn {
  const [a, b, g] = [alpha * R, beta * R, gamma * R], cA = Math.cos(a), sA = Math.sin(a), cB = Math.cos(b), sB = Math.sin(b), cG = Math.cos(g), sG = Math.sin(g);
  return [[cA * cG - sA * sB * sG, -cB * sA, cA * sG + cG * sA * sB], [cG * sA + cA * sB * sG, cA * cB, sA * sG - cA * cG * sB], [-cB * sG, sB, cB * cG]];
}
/** Degrees of the one turn that leads from `a` to `b`. It is the same in every frame, so phone and sheet need no common axes. */
export function turned(a: Turn, b: Turn): number {
  const trace = a.reduce((sum, row, i) => sum + row.reduce((part, value, j) => part + value * b[i]![j]!, 0), 0);
  return Math.acos(Math.min(1, Math.max(-1, (trace - 1) / 2))) / R;
}

const SPANS = [10, 30, 60, 180] as const;
type Asks = { requestPermission?: () => Promise<string> };
export class TurnCheck {
  #now: { turn: Turn; time: number } | null = null;
  #from: { sensors: Turn; sheet: Turn; time: number } | null = null;
  #apart = new Map<number, number[]>();
  #stop: (() => void) | null = null;
  events = 0;

  /** Must run inside a tap: an iPhone asks the person first. */
  async start(scope: Window & typeof globalThis = window): Promise<boolean> {
    const kind = (scope as { DeviceOrientationEvent?: Asks }).DeviceOrientationEvent;
    if (!kind || (kind.requestPermission && (await kind.requestPermission().catch(() => "denied")) !== "granted")) return false;
    const hear = ({ alpha, beta, gamma }: DeviceOrientationEvent) => { if (alpha !== null && beta !== null && gamma !== null) this.sensors(turnOf(alpha, beta, gamma), performance.now()); };
    scope.addEventListener("deviceorientation", hear);
    this.#stop = () => scope.removeEventListener("deviceorientation", hear);
    return true;
  }
  stop() { this.#stop?.(); this.#stop = null; }
  sensors(turn: Turn, time: number) { this.events++; this.#now = { turn, time }; }
  /** A sure place of the still phone. While it moves, the two clocks would differ by more than the sensors do. */
  sheet(turn: Turn, time: number) {
    const now = this.#now;
    if (!now || Math.abs(now.time - time) > 200) return;
    if (!this.#from) { this.#from = { sensors: now.turn, sheet: turn, time }; return; }
    const seconds = (time - this.#from.time) / 1000, span = SPANS.find((limit) => seconds <= limit) ?? Infinity;
    const list = this.#apart.get(span) ?? [];
    list.push(Math.abs(turned(this.#from.sensors, now.turn) - turned(this.#from.sheet, turn)));
    this.#apart.set(span, list);
  }
  report() {
    return {
      meaning: "Degrees between the turn from the motion sensors and the turn from the sheet since the start, while the phone was still. Turning only: the sensors give no place. The real difference can be larger, because only the size of the turn is compared.",
      events: this.events, degreesApart: Object.fromEntries([...this.#apart].sort(([a], [b]) => a - b).map(([span, list]) => [span === Infinity ? "later" : `within${span}s`, summary(list)])),
    };
  }
}
