import { DEFECTS, type Defect, type Dish, type ModelVersion } from "../contracts/types";

export type Checks = Partial<Record<Defect, "ok" | "problem">>;
export const problems = (checks: Checks) => DEFECTS.filter((item) => checks[item] === "problem");
export const unanswered = (checks: Checks) => DEFECTS.filter((item) => !checks[item]);

export const NOTE_LIMIT = 300;

export const verification = (model: ModelVersion) => model.verification?.status ?? "unverified";
/** A server with its own check refuses to approve anything that did not pass. */
export const approvable = (model: ModelVersion) => !model.verification || model.verification.status === "passed";
/** Above this a phone on a slow connection waits long. A limit of this interface, not a measurement. */
export const HEAVY_BYTES = 8_000_000;
export type ReviewWarning = "failed_check" | "not_checked" | "few_photos" | "no_iphone" | "heavy" | "no_photo";
/** Facts about the file and its origin that a reviewer should know. None of them judges how the model looks. */
export function reviewWarnings(model: ModelVersion, dish: Dish | undefined, planned: number | undefined): ReviewWarning[] {
  const state = verification(model), found: [ReviewWarning, boolean][] = [
    ["failed_check", state === "failed"], ["not_checked", state === "unverified"], ["few_photos", planned !== undefined && model.photoCount < planned],
    ["no_iphone", !model.assets.usdzUrl], ["heavy", model.assets.glbBytes > HEAVY_BYTES], ["no_photo", !dish?.images.length],
  ];
  return found.filter(([, on]) => on).map(([name]) => name);
}
