/** Engine texts come from configs/engines, so this page never repeats or changes them. */
import * as surface from "../../../../configs/engines/colmap-surface-v2.json";
import * as outline from "../../../../configs/engines/outline-hull-v1.json";
import * as orbit from "../../../../configs/engines/plate-orbit-v1.json";
import type { EngineOption, Features } from "../contracts/services";
import type { CaptureSession } from "../contracts/types";

export interface EngineText { title: string; summary: string; limits: string; minutes: number }
const TEXT: Record<string, EngineText> = {
  [outline.id]: { title: outline.title, summary: outline.summary, limits: outline.limits, minutes: outline.timeout_seconds / 60 },
  [surface.id]: { title: surface.title, summary: surface.summary, limits: surface.limits, minutes: surface.timeout_seconds / 60 },
  [orbit.id]: { title: orbit.title, summary: orbit.summary, limits: orbit.limits, minutes: orbit.timeout_seconds / 60 },
};
export const engineText = (id: string): EngineText | undefined => TEXT[id];
export const engineTitle = (id: string) => TEXT[id]?.title ?? id;
export const engineOf = (features: Features, session: Pick<CaptureSession, "scenario">): EngineOption | undefined => features.engines.find((engine) => engine.id === session.scenario);

/** The server ends every capture as `incomplete`, because it cannot judge coverage. Enough photos still means it can be built. */
export function canBuild(features: Features, session: CaptureSession): boolean {
  return session.acceptedCount >= (engineOf(features, session)?.minimum ?? 1);
}
export type SessionState = CaptureSession["status"] | "ready";
export const sessionState = (features: Features, session: CaptureSession): SessionState => (session.status === "incomplete" && engineOf(features, session) && canBuild(features, session) ? "ready" : session.status);
/** Where the next photo belongs when an engine needs a fixed order: round and place in it, from 1. */
export function nextInRound(engine: EngineOption | undefined, taken: number): { round: number; place: number; of: number } | null {
  let left = taken;
  for (const [index, of] of (engine?.rounds ?? []).entries()) { if (left < of) return { round: index + 1, place: left + 1, of }; left -= of; }
  return null;
}
