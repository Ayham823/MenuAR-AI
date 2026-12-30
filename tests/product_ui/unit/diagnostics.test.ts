import { expect, it } from "../../../frontend/product/testing/unit";
import { byEngine, failures, joinBuilds, median } from "../../../frontend/product/src/lib/diagnostics";
import type { CaptureSession, ModelVersion, ReconstructionJob } from "../../../frontend/product/src/contracts/types";

const at = (seconds: number) => new Date(Date.UTC(2026, 0, 1, 0, 0, seconds)).toISOString();
const job = (id: string, status: ReconstructionJob["status"], took: number | null, more: Partial<ReconstructionJob> = {}) => ({ id, sessionId: "s", dishId: "d", status, createdAt: at(0), finishedAt: took === null ? null : at(took), error: null, modelId: null, attempt: 1, ...more }) as ReconstructionJob;
const sessions = [{ id: "s", scenario: "outline-hull-v1" }] as CaptureSession[];

it("counts what happened and times only finished builds", () => {
  const models = [{ id: "m", engine: "outline-hull-v1", review: "approved" }] as ModelVersion[];
  const builds = joinBuilds([job("1", "succeeded", 10, { modelId: "m" }), job("2", "succeeded", 30), job("3", "failed", 900, { error: { code: "photos_not_linked", retryable: true, reason: "no_food_points" } }), job("4", "cancelled", 5), job("5", "running", null)], sessions, models, []);
  expect(byEngine(builds)).toEqual([{ engine: "outline-hull-v1", builds: 5, finished: 2, failed: 1, cancelled: 1, moving: 1, approved: 1, rejected: 0, typicalMs: 20_000 }]);
  expect(failures(builds)).toMatchObject([{ key: "no_food_points", count: 1 }]);
});
it("says nothing where the server said nothing", () => {
  const [row] = byEngine(joinBuilds([job("1", "failed", 4, { sessionId: "gone" })], sessions, [], []));
  expect(row).toMatchObject({ engine: null, typicalMs: null });
  expect(median([])).toBeNull();
  expect(median([1, 9, 2])).toBe(2);
});
