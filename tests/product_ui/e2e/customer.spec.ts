import { accessibilityIssues, DISH, expect, signIn, test } from "../../../frontend/product/testing/e2e";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

test("search and filters, kept in the address", async ({ page }) => {
  await page.goto("/m/copper-fig");
  const cards = page.locator(".dish");
  await expect(cards).toHaveCount(11);
  await page.getByLabel("Search dishes or ingredients").fill("mozzarella");
  await expect(cards).toHaveCount(2);
  await page.getByLabel("Search dishes or ingredients").fill("");
  await page.getByRole("button", { name: "In 3D" }).click();
  await expect(cards).toHaveCount(6);
  await page.getByRole("button", { name: "Filters" }).click();
  const sheet = page.getByRole("dialog", { name: "Filters" });
  await sheet.getByText("Gluten", { exact: true }).click();
  await sheet.getByRole("button", { name: "Show 2 dishes" }).click();
  await expect(cards).toHaveCount(2);
  await page.reload();
  await expect(cards).toHaveCount(2);
  await page.getByLabel("Search dishes or ingredients").fill("zzz");
  await expect(page.getByText("Nothing matches")).toBeVisible();
  await page.getByRole("button", { name: "Clear all" }).click();
  await expect(cards).toHaveCount(11);
});

test("fast typing keeps every letter", async ({ page }) => {
  await page.goto("/m/copper-fig");
  await page.getByLabel("Search dishes or ingredients").pressSequentially("mozzarella", { delay: 0 });
  await expect(page).toHaveURL(/q=mozzarella$/);
  await expect(page.getByLabel("Search dishes or ingredients")).toHaveValue("mozzarella");
});

test("two quick changes both count", async ({ page }) => {
  await page.goto("/m/copper-fig?q=zzz");
  const box = page.getByLabel("Search dishes or ingredients");
  await expect(page.getByText("Nothing matches")).toBeVisible();
  await box.evaluate((input: HTMLInputElement) => { // Both before the page is drawn again.
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(input, "");
    input.dispatchEvent(new Event("input", { bubbles: true }));
    [...document.querySelectorAll("button")].find((button) => button.textContent === "In 3D")!.click();
  });
  await expect(page).toHaveURL(/\?3d=1$/);
  await expect(page.locator(".dish")).toHaveCount(6);
});

test("favorites stay on the phone and need no account", async ({ page }) => {
  await page.goto("/m/copper-fig");
  await page.getByRole("button", { name: "Favorites", exact: true }).click();
  await expect(page.getByText("No favorites yet")).toBeVisible();
  await page.getByRole("button", { name: "Favorites", exact: true }).click();
  await page.getByRole("button", { name: "Add Margherita to favorites" }).tap();
  await page.reload();
  await expect(page.getByRole("button", { name: "Remove Margherita from favorites" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Favorites", exact: true }).click();
  await expect(page.locator(".dish")).toHaveCount(1);
});

test("a dish without a model shows its photo, and one without a photo says so", async ({ page }) => {
  await page.goto(`/m/copper-fig/${DISH.funghi}`);
  await expect(page.getByText("No 3D view for this dish yet.")).toBeVisible();
  await expect(page.locator("model-viewer")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "View on your table" })).toHaveCount(0);
  await page.goto(`/m/copper-fig/${DISH.lemonade}`);
  await expect(page.getByText("Photo coming soon")).toBeVisible();
});

test("changes in the studio reach guests, and an offline menu closes", async ({ page }) => {
  await signIn(page, "/studio/publish");
  await page.getByRole("switch", { name: "Show to guests: Margherita" }).click();
  await expect(page.getByText("Margherita is hidden from guests")).toBeVisible();
  await page.goto(`/m/copper-fig/${DISH.margherita}`);
  await expect(page.getByText("This dish is no longer on the menu")).toBeVisible();
  await page.goto("/studio/publish");
  await page.getByRole("button", { name: "Take menu offline" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Take menu offline" }).click();
  await expect(page.getByText("Your menu is offline")).toBeVisible();
  await page.goto("/m/copper-fig");
  await expect(page.getByText("This menu isn't available")).toBeVisible();
});

test("the menu opens light: no 3D code or model before a dish is opened", async ({ page }) => {
  const loaded: string[] = [];
  let bytes = 0;
  page.on("response", async (response) => { loaded.push(response.url()); if (/\.js$/.test(response.url())) bytes += (await response.body().catch(() => Buffer.alloc(0))).length; });
  await page.goto("/m/copper-fig");
  await expect(page.locator(".dish")).toHaveCount(11);
  await page.waitForLoadState("networkidle");
  expect(loaded.filter((url) => /\.(glb|usdz)|model-viewer/.test(url))).toEqual([]);
  expect(bytes, "uncompressed script bytes").toBeLessThan(700_000);
  const shift = await page.evaluate(() => new Promise<number>((done) => { let total = 0; new PerformanceObserver((list) => { for (const entry of list.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) if (!entry.hadRecentInput) total += entry.value; }).observe({ type: "layout-shift", buffered: true }); setTimeout(() => done(total), 300); }));
  expect(shift, "layout shift").toBeLessThan(0.1);
});

test("going back from a dish keeps the filters and the place", async ({ page }) => {
  await page.goto("/m/copper-fig?3d=1");
  const last = page.locator(".dish > a").last(), name = await last.locator("h3").innerText();
  await last.scrollIntoViewIfNeeded();
  const before = await page.evaluate(() => scrollY);
  expect(before).toBeGreaterThan(200);
  await last.click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  expect(await page.evaluate(() => scrollY)).toBeLessThan(50);
  await page.getByRole("link", { name: "Back to menu" }).click();
  await expect(page).toHaveURL(/3d=1/);
  await expect.poll(async () => Math.abs((await page.evaluate(() => scrollY)) - before)).toBeLessThan(80);
});

test("sorting, price and availability", async ({ page }) => {
  await page.goto("/m/copper-fig");
  const prices = async () => (await page.locator(".dish .price").allInnerTexts()).map((text) => Number(text.replace(/[^\d.]/g, "")));
  await page.getByRole("button", { name: "Filters" }).click();
  const sheet = page.getByRole("dialog", { name: "Filters" });
  await sheet.getByLabel("Sort by").selectOption("cheap");
  expect(await prices()).toEqual((await prices()).toSorted((a, b) => a - b));
  await sheet.getByRole("slider", { name: /^Price/ }).fill("1000");
  await expect.poll(async () => Math.max(...(await prices()))).toBeLessThanOrEqual(10);
  await sheet.getByRole("switch", { name: "Available today" }).click();
  await expect(page.locator(".dish", { hasText: "Sold out" })).toHaveCount(0);
  await expect(page).toHaveURL(/sort=cheap.*max=1000.*now=1/);
  expect(await accessibilityIssues(page)).toEqual([]);
});

test("dishes looked at come back on the menu, on this phone only", async ({ page }) => {
  const writes: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") writes.push(request.url()); });
  await page.goto(`/m/copper-fig/${DISH.funghi}`);
  await page.getByRole("link", { name: "Back to menu" }).click();
  await expect(page.getByRole("heading", { name: "You looked at" })).toBeVisible();
  await expect(page.locator(".rail.small li")).toHaveText(["Funghi"]);
  expect(writes).toEqual([]);
});

test("nutrition shows only what the restaurant entered", async ({ page }) => {
  await signIn(page, `/studio/dishes/${DISH.burger}`);
  await page.getByLabel("Energy (kcal)").fill("lots");
  await page.getByLabel("Protein (g)").fill("31,5");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Enter a number, like 12.5")).toBeVisible();
  await page.getByLabel("Energy (kcal)").fill("");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Changes saved").first()).toBeVisible();
  await page.goto(`/m/copper-fig/${DISH.burger}`);
  await expect(page.locator(".nutrition")).toHaveText("Protein31.5 g");
  await page.goto(`/m/copper-fig/${DISH.margherita}`);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Nutrition" })).toHaveCount(0);
});

test("a model that nobody approved never reaches guests", async ({ page }) => {
  await signIn(page, "/studio/models");
  await expect(page.getByText("In review").first()).toBeVisible();
  const files: string[] = [];
  page.on("request", (request) => files.push(request.url()));
  await page.goto(`/m/copper-fig/${DISH.pancakes}`);
  await expect(page.getByText("No 3D view for this dish yet.")).toBeVisible();
  expect(files.filter((url) => /\.(glb|usdz)/.test(url))).toEqual([]);
});
