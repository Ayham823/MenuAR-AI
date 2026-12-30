import { beforeEach, describe, expect, it } from "../../../frontend/product/testing/unit";
import { createMockServices } from "../../../frontend/product/src/services/mock";
import type { DishInput } from "../../../frontend/product/src/contracts/types";

const make = () => { const services = createMockServices(); services.store.setOptions({ latencyMs: 0, speed: 1 }); return services; };
type Mock = ReturnType<typeof make>;
let services: Mock;
beforeEach(() => { localStorage.clear(); services = make(); });
const named = async (name: string) => (await services.dishes.list()).find((dish) => dish.name === name)!;
/** Moves the clock of a job instead of waiting. */
const age = (id: string, ms: number) => services.store.change((draft) => { const job = draft.jobs.find((item) => item.id === id)!; job.createdAt = new Date(Date.now() - ms).toISOString(); });
const input = (categoryId: string): DishInput => ({ categoryId, name: "Soup", description: "", priceMinor: 900, ingredients: [], allergens: [], allergensConfirmed: true, diets: [], available: true });

describe("several dishes at once", () => {
  it("changes nothing when one of them can't be shown", async () => {
    const [ready, donuts] = [await named("Margherita"), await named("Dark Chocolate Donuts")]; // The donuts' allergens are not confirmed.
    await services.dishes.updateMany([ready.id, donuts.id], { published: false, available: false });
    await expect(services.dishes.updateMany([ready.id, donuts.id], { published: true })).rejects.toMatchObject({ code: "conflict" });
    expect(await named("Margherita")).toMatchObject({ published: false, available: false });
    await services.dishes.updateMany([ready.id], { published: true });
    expect(await named("Margherita")).toMatchObject({ published: true, available: false });
    await expect(services.dishes.updateMany([ready.id], { categoryId: "f".repeat(32), available: true })).rejects.toMatchObject({ code: "not_found" });
    expect(await named("Margherita")).toMatchObject({ categoryId: ready.categoryId, available: false });
  });
});
describe("demo account", () => {
  it("starts a new account with an empty restaurant and stores no password", async () => {
    await services.account.signUp({ name: "Test", email: "test@example.com", password: "never-stored-1" });
    expect((await services.restaurant.get()).onboarded).toBe(false);
    expect(await services.dishes.list()).toEqual([]);
    expect(JSON.stringify({ ...localStorage })).not.toContain("never-stored-1");
  });
  it("keeps changes after a reload", async () => {
    const [category] = await services.menu.categories();
    const dish = await services.dishes.create(input(category!.id));
    expect((await make().dishes.get(dish.id)).name).toBe("Soup");
  });
  it("fails an operation once when asked, then recovers", async () => {
    services.store.setOptions({ failNext: ["dishes.list"] });
    await expect(services.dishes.list()).rejects.toMatchObject({ code: "unavailable" });
    expect((await services.dishes.list()).length).toBe(12);
  });
});

describe("menu", () => {
  it("refuses duplicate names and removing a used category", async () => {
    const [first] = await services.menu.categories();
    await expect(services.menu.createCategory(" burgers ")).rejects.toMatchObject({ code: "conflict" });
    await expect(services.menu.removeCategory(first!.id)).rejects.toMatchObject({ code: "conflict" });
    const added = await services.menu.createCategory("Soups");
    await services.menu.removeCategory(added.id);
    expect((await services.menu.categories()).map((c) => c.position)).toEqual([0, 1, 2, 3, 4]);
  });
  it("keeps a new order", async () => {
    const ids = (await services.menu.categories()).map((c) => c.id).reverse();
    await services.menu.reorderCategories(ids);
    expect((await services.menu.categories()).map((c) => c.id)).toEqual(ids);
  });
});

describe("publishing", () => {
  it("shows guests only published dishes and approved models", async () => {
    const menu = await services.publishing.publicMenu("copper-fig"), names = menu.dishes.map((d) => d.name);
    expect(names).not.toContain("Dark Chocolate Donuts");
    expect(menu.dishes.find((d) => d.name === "Maple Pancake Stack")!.model).toBeNull(); // Still in review.
    expect(menu.dishes.every((d) => !d.model || d.model.review === "approved")).toBe(true);
    expect(menu.dishes.every((d) => !("approvedModelId" in d))).toBe(true);
  });
  it("hides everything when the menu is offline or the address is wrong", async () => {
    await expect(services.publishing.publicMenu("other")).rejects.toMatchObject({ code: "not_found" });
    await services.publishing.setMenuPublished(false);
    await expect(services.publishing.publicMenu("copper-fig")).rejects.toMatchObject({ code: "not_found" });
  });
  it("refuses a dish whose allergens are not confirmed", async () => {
    const dish = await named("Dark Chocolate Donuts");
    await expect(services.publishing.setDishPublished(dish.id, true)).rejects.toMatchObject({ code: "conflict" });
  });
});

describe("models", () => {
  it("puts an approved version on the menu and takes a rejected one off", async () => {
    const pancakes = await named("Maple Pancake Stack"), [model] = await services.models.list(pancakes.id);
    await services.models.review(model!.id, { approve: true });
    expect((await services.publishing.publicMenu("copper-fig")).dishes.find((d) => d.id === pancakes.id)!.model!.id).toBe(model!.id);
    await services.models.review(model!.id, { approve: false, note: " Too dark " });
    expect((await services.dishes.get(pancakes.id)).approvedModelId).toBeNull();
    expect((await services.models.get(model!.id)).reviewNote).toBe("Too dark");
  });
});

describe("processing", () => {
  const session = async (scenario: string, acceptedCount = 16) => {
    const dish = await named("Funghi"), created = await services.captureSessions.create({ dishId: dish.id, scenario });
    services.store.change((draft) => { draft.sessions.find((s) => s.id === created.id)!.acceptedCount = acceptedCount; });
    return created;
  };
  it("moves through its stages and leaves a model to review", async () => {
    const job = await services.reconstruction.start((await session("smooth")).id);
    expect(job.status).toBe("queued");
    age(job.id, 9_000);
    expect(await services.reconstruction.get(job.id)).toMatchObject({ status: "running", stage: "shape", modelId: null });
    age(job.id, 21_000);
    const done = await services.reconstruction.get(job.id);
    expect(done).toMatchObject({ status: "succeeded", progress: 1 });
    expect(await services.models.get(done.modelId!)).toMatchObject({ review: "in_review", provenance: "synthetic_demo", photoCount: 16 });
  });
  it("can retry a passing fault, and only that", async () => {
    const job = await services.reconstruction.start((await session("offline")).id);
    age(job.id, 21_000);
    expect(await services.reconstruction.get(job.id)).toMatchObject({ status: "failed", error: { code: "engine_unavailable", retryable: true } });
    const second = await services.reconstruction.retry(job.id);
    age(second.id, 21_000);
    expect(await services.reconstruction.get(second.id)).toMatchObject({ status: "succeeded", attempt: 2 });
    const sparse = await services.reconstruction.start((await session("sparse", 7)).id);
    age(sparse.id, 21_000);
    expect((await services.reconstruction.get(sparse.id)).error).toEqual({ code: "photos_not_linked", retryable: false });
    await expect(services.reconstruction.retry(sparse.id)).rejects.toMatchObject({ code: "conflict" });
  });
  it("needs photos, and stops when cancelled", async () => {
    await expect(services.reconstruction.start((await session("smooth", 0)).id)).rejects.toMatchObject({ code: "conflict" });
    const job = await services.reconstruction.start((await session("smooth")).id);
    await services.reconstruction.cancel(job.id);
    age(job.id, 60_000);
    expect((await services.reconstruction.get(job.id)).status).toBe("cancelled");
  });
});
