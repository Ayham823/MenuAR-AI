import type { Account, CaptureSession, Category, Dish, Id, ModelVersion, ReconstructionJob, Restaurant } from "../../contracts/types";
import manifest from "../../../public/demo/manifest.json";

export const asset = (path: string) => `${import.meta.env.BASE_URL}demo/${path}`;
/** Fixed ids keep links in the demo stable. */
export const id = (n: number): Id => n.toString(16).padStart(32, "0");

export interface DemoState {
  account: Account | null;
  accounts: Account[];
  restaurant: Restaurant;
  menuPublishedAt: string | null;
  categories: Category[];
  dishes: Dish[];
  sessions: CaptureSession[];
  /** Accepted viewpoint ids per session, so a session can resume. */
  progress: Record<Id, string[]>;
  jobs: ReconstructionJob[];
  models: ModelVersion[];
}

type ModelKey = "burger" | "burger-draft" | "pizza" | "sushi" | "bowl" | "pancakes" | "donuts" | "cheesecake";
const models = manifest as unknown as Record<string, { triangles?: number; files: { file: string; bytes: number }[] }>;

/** Every demo model is a synthetic display-scale sample: no size was measured. */
export function demoModel(key: ModelKey, rest: Pick<ModelVersion, "id" | "dishId" | "sessionId" | "revision" | "review" | "reviewNote" | "createdAt" | "photoCount">): ModelVersion {
  const entry = models[key], bytes = (suffix: string) => entry?.files.find((f) => f.file.endsWith(suffix))?.bytes ?? 0;
  return {
    ...rest,
    engine: "demo-sample",
    assets: {
      glbUrl: asset(`models/${key}.glb`), glbBytes: bytes(".glb"),
      usdzUrl: asset(`models/${key}.usdz`), usdzBytes: bytes(".usdz"),
      posterUrl: asset(`images/${key}-poster.webp`), scale: "display_only",
    },
    triangles: entry?.triangles ?? 0,
    measurement: {
      status: "needs_calibration",
      dimensionsM: { value: null, knowledge: "unknown", reason: "Synthetic sample; nothing was measured." },
      reference: null,
    },
    // Lets the demo go through the same steps. The studio says that it is simulated.
    verification: { status: "passed", reason: "simulated", reasons: [], warnings: [] },
    provenance: "synthetic_demo",
  };
}

/** The sample that stands in for a new reconstruction of a dish. */
export function sampleFor(dish: Dish): ModelKey {
  const text = `${dish.name} ${dish.ingredients.join(" ")}`.toLowerCase();
  const match: [RegExp, ModelKey][] = [
    [/pizza|margherita|funghi|mozzarella/, "pizza"], [/maki|sushi|nori/, "sushi"], [/bowl|salad|rice/, "bowl"],
    [/pancake|syrup|waffle/, "pancakes"], [/donut|doughnut/, "donuts"], [/cake|dessert|berry/, "cheesecake"],
  ];
  return match.find(([pattern]) => pattern.test(text))?.[1] ?? "burger";
}

const day = 86_400_000;

export function seed(now = Date.now()): DemoState {
  const ago = (days: number) => new Date(now - days * day).toISOString();
  const restaurant: Restaurant = {
    id: id(1), slug: "copper-fig", name: "Copper Fig Kitchen", cuisine: "Modern comfort food",
    description: "Slow dough, open fire and generous plates. Turn any dish around before you order it.",
    address: "14 Harbour Lane, Old Town", phone: "+1 555 0142", hours: "Every day, 11:00 to 23:00", currency: "USD",
    branding: { theme: "aubergine", monogram: "CF", tagline: "See it on your table first", coverImageUrl: asset("images/burger.webp") },
    onboarded: true,
  };
  const categories: Category[] = ["Burgers", "Pizza", "From the sea", "Brunch and sweets", "Drinks"].map((name, position) => ({ id: id(16 + position), name, position }));
  const dish = (n: number, category: number, name: string, price: number, picture: string | null, more: Partial<Dish>): Dish => ({
    id: id(256 + n), categoryId: id(16 + category), name, description: "", priceMinor: price, ingredients: [], allergens: [], allergensConfirmed: true,
    diets: [], available: true, published: true, approvedModelId: null, updatedAt: ago(2),
    images: picture ? [{ id: id(512 + n), url: asset(`images/${picture}.webp`), alt: `${name}, served and ready to eat`, source: "synthetic_demo" }] : [],
    ...more,
  });
  const dishes: Dish[] = [
    dish(1, 0, "Copper Fig Burger", 1650, "burger", { description: "Flame-grilled beef, aged cheddar, tomato and crisp lettuce in a glossy brioche bun.", ingredients: ["Beef", "Aged cheddar", "Tomato", "Red onion", "Lettuce", "Brioche bun", "Sesame"], allergens: ["gluten", "milk", "eggs", "sesame"], approvedModelId: id(1026) }),
    dish(2, 0, "Double Stack Burger", 1990, "double-burger", { description: "Two grilled patties, double cheddar and house pickled onion.", ingredients: ["Beef", "Aged cheddar", "Pickled onion", "Tomato", "Brioche bun", "Sesame"], allergens: ["gluten", "milk", "eggs", "sesame", "mustard"] }),
    dish(3, 1, "Margherita", 1450, "pizza", { description: "San Marzano tomato, fresh mozzarella and basil on 48-hour dough.", ingredients: ["Tomato", "Mozzarella", "Basil", "Wheat dough", "Olive oil"], allergens: ["gluten", "milk"], diets: ["vegetarian"], approvedModelId: id(1027) }),
    dish(4, 1, "Funghi", 1590, "funghi", { description: "Roasted mushrooms, mozzarella and thyme from the wood oven.", ingredients: ["Mushroom", "Mozzarella", "Tomato", "Thyme", "Wheat dough"], allergens: ["gluten", "milk"], diets: ["vegetarian"] }),
    dish(5, 2, "Avocado Salmon Maki", 1380, "sushi", { description: "Six pieces with salmon, ripe avocado and cucumber. Wasabi and ginger on the side.", ingredients: ["Salmon", "Avocado", "Cucumber", "Sushi rice", "Nori"], allergens: ["fish", "soy", "sesame"], approvedModelId: id(1028) }),
    dish(6, 2, "Salmon Poke Bowl", 1720, "bowl", { description: "Marinated salmon, mango, edamame and avocado over warm sushi rice.", ingredients: ["Salmon", "Mango", "Edamame", "Avocado", "Red cabbage", "Sushi rice"], allergens: ["fish", "soy", "sesame"], approvedModelId: id(1029) }),
    dish(7, 2, "Classic Salmon Maki", 1190, "salmon-maki", { description: "Six pieces, simply salmon and rice.", ingredients: ["Salmon", "Sushi rice", "Nori"], allergens: ["fish"], available: false }),
    dish(8, 3, "Maple Pancake Stack", 1240, "pancakes", { description: "Five buttermilk pancakes, whipped butter, berries and warm maple syrup.", ingredients: ["Buttermilk", "Flour", "Egg", "Butter", "Maple syrup", "Berries"], allergens: ["gluten", "milk", "eggs"], diets: ["vegetarian"] }),
    dish(9, 3, "Berry Cheesecake", 890, "cheesecake", { description: "Baked vanilla cheesecake, biscuit base and raspberry coulis.", ingredients: ["Cream cheese", "Biscuit", "Raspberry", "Blueberry", "Vanilla"], allergens: ["gluten", "milk", "eggs"], diets: ["vegetarian"], approvedModelId: id(1031) }),
    dish(10, 3, "Donut Trio", 780, "donuts", { description: "Berry, dark chocolate and vanilla glaze. Made this morning.", ingredients: ["Flour", "Milk", "Cocoa", "Raspberry", "Sugar"], allergens: ["gluten", "milk", "eggs"], diets: ["vegetarian"], approvedModelId: id(1032) }),
    dish(11, 3, "Dark Chocolate Donuts", 790, "chocolate-donuts", { description: "Three donuts under a bitter chocolate glaze.", ingredients: ["Flour", "Milk", "Cocoa", "Sugar"], allergens: ["gluten", "milk", "eggs"], allergensConfirmed: false, diets: ["vegetarian"], published: false }),
    dish(12, 4, "Mint Lemonade", 520, null, { description: "Pressed lemon, garden mint and crushed ice.", ingredients: ["Lemon", "Mint", "Cane sugar"], diets: ["vegetarian", "vegan"] }),
  ];
  const session = (n: number, dishId: number, days: number, more: Partial<CaptureSession>): CaptureSession => ({ id: id(768 + n), dishId: id(256 + dishId), status: "completed", acceptedCount: 16, rejectedCount: 1, plannedCount: 16, scenario: "smooth", createdAt: ago(days), updatedAt: ago(days), jobId: id(1280 + n), ...more });
  const sessions = [
    session(1, 1, 9, { rejectedCount: 4 }), session(2, 1, 6, {}), session(3, 8, 0.2, { rejectedCount: 2 }),
    session(4, 4, 1, { status: "incomplete", acceptedCount: 7, rejectedCount: 5, scenario: "sparse" }),
    session(5, 2, 0.1, { status: "paused", acceptedCount: 6, rejectedCount: 0, jobId: null }),
  ];
  const job = (n: number, dishId: number, days: number, modelId: number | null): ReconstructionJob => ({ id: id(1280 + n), dishId: id(256 + dishId), sessionId: id(768 + n), attempt: 1, status: modelId ? "succeeded" : "failed", stage: modelId ? "package" : "align", progress: modelId ? 1 : 0.32, error: modelId ? null : { code: "photos_not_linked", retryable: false }, modelId: modelId ? id(modelId) : null, createdAt: ago(days), finishedAt: ago(days) });
  const model = (n: number, key: ModelKey, dishId: number, revision: number, days: number, more: Partial<ModelVersion> = {}) => ({ ...demoModel(key, { id: id(n), dishId: id(256 + dishId), sessionId: null, revision, review: "approved", reviewNote: null, createdAt: ago(days), photoCount: 16 }), ...more });
  return {
    account: null, accounts: [], restaurant, menuPublishedAt: ago(5), categories, dishes, sessions,
    progress: { [id(773)]: ["low-0", "low-30", "low-60", "low-90", "low-120", "low-150"] },
    jobs: [job(1, 1, 9, 1025), job(2, 1, 6, 1026), job(3, 8, 0.2, 1030), job(4, 4, 1, null)],
    models: [
      model(1025, "burger-draft", 1, 1, 9, { review: "rejected", reviewNote: "The bun surface is lumpy and the lettuce lost its detail.", sessionId: id(769) }),
      model(1026, "burger", 1, 2, 6, { sessionId: id(770) }),
      model(1027, "pizza", 3, 1, 12), model(1028, "sushi", 5, 1, 11), model(1029, "bowl", 6, 1, 10),
      model(1030, "pancakes", 8, 1, 0.2, { review: "in_review", sessionId: id(771) }),
      model(1031, "cheesecake", 9, 1, 8), model(1032, "donuts", 10, 1, 7),
    ],
  };
}

/** What a new account starts with: an empty restaurant. */
export function blank(account: Account): DemoState {
  return {
    ...seed(), account, accounts: [account], menuPublishedAt: null, categories: [], dishes: [], sessions: [], progress: {}, jobs: [], models: [],
    restaurant: { id: id(1), slug: "", name: "", cuisine: "", description: "", address: "", phone: "", hours: "", currency: "USD", onboarded: false, branding: { theme: "aubergine", monogram: "", tagline: "", coverImageUrl: null } },
  };
}
