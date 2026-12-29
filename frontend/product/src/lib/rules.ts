import type { Dish, ModelVersion, PublishIssue } from "../contracts/types";

export function publishIssues(dish: Dish): { issue: PublishIssue; blocking: boolean }[] {
  const issues: { issue: PublishIssue; blocking: boolean }[] = [];
  if (dish.priceMinor <= 0) issues.push({ issue: "no_price", blocking: true });
  if (!dish.allergensConfirmed) issues.push({ issue: "allergens_unconfirmed", blocking: true });
  if (!dish.images.length) issues.push({ issue: "no_image", blocking: false });
  if (!dish.approvedModelId) issues.push({ issue: "no_model", blocking: false });
  return issues;
}

/**
 * True size may be claimed only when every link holds: a metric file, a verified scale with a named
 * physical reference, and dimensions that were measured. Anything else is a display-scale preview.
 */
export function trustedSize(model: ModelVersion): [number, number, number] | null {
  const { measurement, assets } = model, { value, knowledge } = measurement.dimensionsM;
  const trusted = assets.scale === "metric" && measurement.status === "verified" && Boolean(measurement.reference) && knowledge === "measured";
  return trusted && value?.every((side) => Number.isFinite(side) && side > 0) ? value : null;
}
