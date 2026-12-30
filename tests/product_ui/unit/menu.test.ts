import { describe, expect, it } from "../../../frontend/product/testing/unit";
import type { ModelVersion, PublicDish } from "../../../frontend/product/src/contracts/types";
import { findDishes, priceRange, readWish } from "../../../frontend/product/src/features/customer/search";
import { heavyIsCostly } from "../../../frontend/product/src/lib/device";
import { sized, small } from "../../../frontend/product/src/lib/picture";
import { approvable, reviewWarnings, verification } from "../../../frontend/product/src/lib/review";
import { copyOf, gaps } from "../../../frontend/product/src/lib/rules";
import { seed } from "../../../frontend/product/src/services/mock/seed";

const { dishes, models } = seed(), live = dishes.map((dish) => ({ ...dish, model: models.find((model) => model.id === dish.approvedModelId) ?? null })) as PublicDish[];
const find = (query: string, favorites: string[] = []) => findDishes(live, readWish(new URLSearchParams(query), favorites));

describe("the guest's search", () => {
  it("finds every word in any order, with or without accents", () => {
    const names = find("q=mozzarella").map((dish) => dish.name);
    expect(names.length).toBeGreaterThan(0);
    expect(find("q=MOZZAR%C3%89LLA").map((dish) => dish.name)).toEqual(names);
    expect(find("q=burger copper")).toHaveLength(1);
  });
  it("sorts without changing the menu, and ignores nonsense", () => {
    const before = live.map((dish) => dish.id), prices = find("sort=dear").map((dish) => dish.priceMinor);
    expect(prices).toEqual(prices.toSorted((a, b) => b - a));
    expect(live.map((dish) => dish.id)).toEqual(before);
    expect(find("sort=best&max=-4")).toHaveLength(live.length);
  });
  it("leaves out an allergen, and counts vegan as vegetarian", () => {
    expect(find("avoid=gluten").some((dish) => dish.allergens.includes("gluten"))).toBe(false);
    expect(findDishes([{ ...live[0]!, diets: ["vegan"] }], readWish(new URLSearchParams("diet=vegetarian"), []))).toHaveLength(1);
    expect(find("fav=1", [live[2]!.id]).map((dish) => dish.id)).toEqual([live[2]!.id]);
  });
  it("offers a price slider only where prices differ", () => {
    expect(priceRange(live)).toMatchObject({ step: 100 });
    expect(priceRange(live.slice(0, 1))).toBeNull();
  });
});
describe("heavy files", () => {
  const nav = (connection?: object, deviceMemory?: number) => ({ connection, deviceMemory }) as unknown as Navigator;
  it.each([[undefined, undefined, false], [{ effectiveType: "4g", downlink: 10 }, 8, false], [{ effectiveType: "3g" }, 8, true], [{ saveData: true, effectiveType: "4g" }, 8, true], [{ effectiveType: "4g", downlink: 0.8 }, 8, true], [undefined, 1, true]])("connection %o with %s GB", (link, memory, costly) => { expect(heavyIsCostly(nav(link, memory))).toBe(costly); });
});
describe("review", () => {
  const model = models[0]!, server = (status?: "passed" | "failed" | "unverified") => ({ ...model, verification: status && { status, reason: null, reasons: [], warnings: [] } }) as ModelVersion;
  it("approves only what the server's check passed, where there is one", () => {
    expect([server("passed"), server("failed"), server("unverified"), server()].map(approvable)).toEqual([true, false, false, true]);
    expect(verification(server())).toBe("unverified"); // No check is never shown as a passed one.
  });
  it("warns about facts, not about looks", () => {
    expect(reviewWarnings({ ...server("passed"), photoCount: 12, assets: { ...model.assets, usdzUrl: null, glbBytes: 9e6 } }, { ...dishes[0]!, images: [] }, 24)).toEqual(["few_photos", "no_iphone", "heavy", "no_photo"]);
  });
});
describe("dishes", () => {
  it("lists what is missing", () => { expect(gaps({ ...dishes[0]!, priceMinor: 0, allergensConfirmed: false, images: [], description: " ", ingredients: [] })).toEqual(["price", "allergens", "photo", "description", "ingredients"]); });
  it("copies the text but never the confirmation or the nutrition", () => {
    const from = { ...dishes[0]!, nutrition: { energyKcal: 800, proteinG: null, carbohydrateG: null, fatG: null } }, copy = copyOf(from, "Copy");
    expect(copy).toMatchObject({ name: "Copy", allergens: from.allergens, allergensConfirmed: false, nutrition: null });
    expect(copy).not.toHaveProperty("images");
  });
});
describe("picture sizes", () => {
  it("asks only the server for a smaller picture", () => {
    const served = `/product/v1/images/${"a1".repeat(16)}`;
    expect(small(served)).toBe(`${served}?w=400`);
    expect(sized(served, "50vw")).toMatchObject({ srcSet: `${served}?w=400 400w, ${served}?w=800 800w, ${served} 1600w`, sizes: "50vw" });
    for (const other of ["/demo/images/pizza.webp", "data:image/png;base64,AA", "blob:x"]) expect([small(other), sized(other, "50vw")]).toEqual([other, { src: other }]);
  });
});
