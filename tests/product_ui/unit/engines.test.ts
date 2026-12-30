import { expect, it } from "../../../frontend/product/testing/unit";
import { createHttpServices } from "../../../frontend/product/src/services/http";
import { canBuild, engineText, nextInRound, sessionState } from "../../../frontend/product/src/lib/engines";
import { jobProblem } from "../../../frontend/product/src/features/studio/shared";
import type { CaptureSession } from "../../../frontend/product/src/contracts/types";

const { features } = createHttpServices("/x");
const session = (scenario: string, acceptedCount: number, status: CaptureSession["status"] = "incomplete") => ({ scenario, acceptedCount, status }) as CaptureSession;

it("offers the four engines the server accepts, each with its catalog text", () => {
  expect(features.engines.map((engine) => engine.id)).toEqual(["outline-hull-v1", "colmap-surface-v2", "plate-orbit-v1", "outline-hull-v2"]);
  for (const { id } of features.engines) expect(engineText(id)?.limits.length, id).toBeGreaterThan(20);
});
it("has a text for every engine in the catalog, so a new one needs no change here", () => {
  for (const id of ["colmap-surface-v1", "burger-profile-v1"]) expect(engineText(id), id).toMatchObject({ title: expect.any(String), minutes: expect.any(Number) });
  expect(engineText("not-an-engine")).toBeUndefined();
});
it("knows when a capture can be built", () => {
  expect(canBuild(features, session("outline-hull-v1", 3))).toBe(false);
  expect(sessionState(features, session("outline-hull-v1", 4))).toBe("ready");
  expect(sessionState(features, session("plate-orbit-v1", 23))).toBe("incomplete");
  expect(sessionState(features, session("smooth", 9))).toBe("incomplete"); // A simulator story keeps its own state.
});
it("places the next photo in its round", () => {
  const orbit = features.engines[2];
  expect(nextInRound(orbit, 0)).toEqual({ round: 1, place: 1, of: 12 });
  expect(nextInRound(orbit, 12)).toEqual({ round: 2, place: 1, of: 12 });
  expect(nextInRound(orbit, 24)).toBeNull();
  expect(nextInRound(features.engines[0], 3)).toBeNull();
});
it("explains the engine's reason where it knows it, and falls back to the error code", () => {
  const error = { code: "photos_not_linked", retryable: true } as const;
  expect(jobProblem({ ...error, reason: "no_food_points" }).what).toContain("on the food itself");
  expect(jobProblem({ ...error, reason: "insufficient_linked_views" })).toEqual(jobProblem(error));
});
