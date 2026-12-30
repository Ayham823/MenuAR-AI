/** Engine texts come from configs/engines, so this page never repeats or changes them. */
import type { EngineOption, Features, WalkPlan } from "../contracts/services";
import type { CaptureSession } from "../contracts/types";

export interface EngineText { title: string; summary: string; limits: string; minutes: number }
const read = <T,>(files: Record<string, unknown>) => Object.fromEntries(Object.entries(files).map(([path, value]) => [path.replace(/^.*\/|\.json$/g, ""), value as T]));
const TITLE = read<string>(import.meta.glob("../../../../configs/engines/*.json", { eager: true, import: "title" }));
const SUMMARY = read<string>(import.meta.glob("../../../../configs/engines/*.json", { eager: true, import: "summary" }));
const LIMITS = read<string>(import.meta.glob("../../../../configs/engines/*.json", { eager: true, import: "limits" }));
const SECONDS = read<number>(import.meta.glob("../../../../configs/engines/*.json", { eager: true, import: "timeout_seconds" }));
export const engineText = (id: string): EngineText | undefined => (id in TITLE ? { title: TITLE[id]!, summary: SUMMARY[id]!, limits: LIMITS[id]!, minutes: SECONDS[id]! / 60 } : undefined);
export const engineTitle = (id: string) => TITLE[id] ?? id;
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
/** How long one round takes when every photo counts. */
export const walkSeconds = (plan: WalkPlan, photos: number) => Math.round(plan.secondsBetweenPhotos * photos);
