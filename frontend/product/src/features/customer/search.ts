import type { Id, PublicDish } from "../../contracts/types";

export const SORTS = ["menu", "cheap", "dear", "name"] as const;
export type Sort = (typeof SORTS)[number];
/** What the guest asked for, as it stands in the address. */
export interface Wish { query: string; only3d: boolean; available: boolean; avoid: string[]; diets: string[]; /** Highest price in minor units. */ most: number | null; favorites: readonly Id[] | null; sort: Sort }

export function readWish(params: URLSearchParams, favorites: readonly Id[]): Wish {
  const most = Number(params.get("max")), sort = params.get("sort");
  return { query: params.get("q") ?? "", only3d: params.has("3d"), available: params.has("now"), avoid: params.getAll("avoid"), diets: params.getAll("diet"), most: Number.isInteger(most) && most > 0 ? most : null, favorites: params.has("fav") ? favorites : null, sort: SORTS.find((name) => name === sort) ?? "menu" };
}
const plain = (text: string) => text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
/** Every word must be found, in any order, with or without accents. */
export function findDishes(dishes: PublicDish[], wish: Wish): PublicDish[] {
  const words = plain(wish.query).split(/\s+/).filter(Boolean);
  const found = dishes.filter((dish) => {
    const text = plain(`${dish.name} ${dish.description} ${dish.ingredients.join(" ")}`);
    return words.every((word) => text.includes(word)) && (!wish.only3d || dish.model) && (!wish.available || dish.available) && (!wish.favorites || wish.favorites.includes(dish.id)) && (wish.most === null || dish.priceMinor <= wish.most)
      && !wish.avoid.some((item) => (dish.allergens as string[]).includes(item)) && wish.diets.every((item) => (dish.diets as string[]).includes(item) || (item === "vegetarian" && dish.diets.includes("vegan")));
  });
  const order = { menu: () => 0, cheap: (a: PublicDish, b: PublicDish) => a.priceMinor - b.priceMinor, dear: (a: PublicDish, b: PublicDish) => b.priceMinor - a.priceMinor, name: (a: PublicDish, b: PublicDish) => a.name.localeCompare(b.name) };
  return found.sort(order[wish.sort]);
}
/** Round steps for the price slider: whole units, or tens for a dear menu. Null when all dishes cost about the same. */
export function priceRange(dishes: PublicDish[]): { min: number; max: number; step: number } | null {
  const prices = dishes.map((dish) => dish.priceMinor), low = Math.min(...prices), high = Math.max(...prices), step = high > 20_000 ? 1000 : 100;
  const min = Math.ceil(low / step) * step, max = Math.ceil(high / step) * step;
  return dishes.length > 1 && max - min >= step * 2 ? { min, max, step } : null;
}
