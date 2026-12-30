import type { CaptureSession, Dish, ModelVersion, ReconstructionJob } from "../contracts/types";
import { engineText } from "./engines";

export interface Build { job: ReconstructionJob; dish: string; session: CaptureSession | null; model: ModelVersion | null; engine: string | null; ms: number | null }
export interface EngineRow { engine: string | null; builds: number; finished: number; failed: number; cancelled: number; moving: number; approved: number; rejected: number; typicalMs: number | null }

/** Joins what the server lists. Nothing is estimated: a missing link stays null. */
export function joinBuilds(jobs: ReconstructionJob[], sessions: CaptureSession[], models: ModelVersion[], dishes: Dish[]): Build[] {
  return jobs.map((job) => {
    const session = sessions.find((item) => item.id === job.sessionId) ?? null, model = models.find((item) => item.id === job.modelId) ?? null;
    return { job, session, model, dish: dishes.find((item) => item.id === job.dishId)?.name ?? "", engine: model?.engine ?? (session && engineText(session.scenario) ? session.scenario : null), ms: job.finishedAt ? Date.parse(job.finishedAt) - Date.parse(job.createdAt) : null };
  });
}
export function median(values: number[]): number | null {
  const sorted = [...values].sort((a, b) => a - b), middle = sorted.length / 2;
  return sorted.length ? (sorted[Math.ceil(middle) - 1]! + sorted[Math.floor(middle)]!) / 2 : null;
}
export function byEngine(builds: Build[]): EngineRow[] {
  const is = (own: Build[], status: ReconstructionJob["status"]) => own.filter((build) => build.job.status === status).length;
  return [...new Set(builds.map((build) => build.engine))].map((engine) => {
    const own = builds.filter((build) => build.engine === engine), review = (value: ModelVersion["review"]) => own.filter((build) => build.model?.review === value).length;
    return { engine, builds: own.length, finished: is(own, "succeeded"), failed: is(own, "failed"), cancelled: is(own, "cancelled"), moving: is(own, "queued") + is(own, "running"), approved: review("approved"), rejected: review("rejected"), typicalMs: median(own.filter((build) => build.job.status === "succeeded" && build.ms !== null).map((build) => build.ms!)) };
  }).sort((a, b) => b.builds - a.builds);
}
/** How often each reason stopped a build, most frequent first. */
export function failures(builds: Build[]): { key: string; error: NonNullable<ReconstructionJob["error"]>; count: number }[] {
  const found = new Map<string, { key: string; error: NonNullable<ReconstructionJob["error"]>; count: number }>();
  for (const { job: { error, status } } of builds) if (status === "failed" && error) { const key = error.reason ?? error.code, row = found.get(key); if (row) row.count++; else found.set(key, { key, error, count: 1 }); }
  return [...found.values()].sort((a, b) => b.count - a.count);
}
