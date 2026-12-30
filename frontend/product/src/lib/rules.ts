import type { Dish, DishInput, ModelVersion, PublishIssue } from "../contracts/types";

export function publishIssues(dish: Dish): { issue: PublishIssue; blocking: boolean }[] {
  const issues: { issue: PublishIssue; blocking: boolean }[] = [];
  if (dish.priceMinor <= 0) issues.push({ issue: "no_price", blocking: true });
  if (!dish.allergensConfirmed) issues.push({ issue: "allergens_unconfirmed", blocking: true });
  if (!dish.images.length) issues.push({ issue: "no_image", blocking: false });
  if (!dish.approvedModelId) issues.push({ issue: "no_model", blocking: false });
  return issues;
}

/** What guests would miss on this dish. The first two also stop it from being shown. */
export const GAPS = ["price", "allergens", "photo", "description", "ingredients"] as const;
export type Gap = (typeof GAPS)[number];
export function gaps(dish: Dish): Gap[] {
  const missing: Record<Gap, boolean> = { price: dish.priceMinor <= 0, allergens: !dish.allergensConfirmed, photo: !dish.images.length, description: !dish.description.trim(), ingredients: !dish.ingredients.length };
  return GAPS.filter((gap) => missing[gap]);
}
/** A new dish from an existing one. The copy is hidden, and its allergens must be confirmed again because the recipe will differ. */
export const copyOf = (dish: Dish, name: string): DishInput => ({ categoryId: dish.categoryId, name: name.slice(0, 80), description: dish.description, priceMinor: dish.priceMinor, ingredients: [...dish.ingredients], allergens: [...dish.allergens], allergensConfirmed: false, diets: [...dish.diets], available: dish.available, nutrition: null });

/**
 * True size may be claimed only when every link holds: a metric file, a verified scale with a named
 * physical reference, and dimensions that were measured. Anything else is a display-scale preview.
 */
export function trustedSize(model: ModelVersion): [number, number, number] | null {
  const { measurement, assets } = model, { value, knowledge } = measurement.dimensionsM;
  const trusted = assets.scale === "metric" && measurement.status === "verified" && Boolean(measurement.reference) && knowledge === "measured";
  return trusted && value?.every((side) => Number.isFinite(side) && side > 0) ? value : null;
}
