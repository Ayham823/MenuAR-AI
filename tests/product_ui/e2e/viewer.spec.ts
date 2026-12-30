import { DISH, expect, id, signIn, test, viewerReady, type Page } from "../../../frontend/product/testing/e2e";

const orbit = (page: Page) => page.locator("model-viewer").evaluate((el) => { const o = (el as unknown as { getCameraOrbit(): { theta: number; radius: number } }).getCameraOrbit(); return { theta: o.theta, radius: o.radius }; });

test("turn, zoom, reset, light and full screen", async ({ page }) => {
  await signIn(page, `/studio/models/${id(1026)}`);
  await viewerReady(page);
  await page.waitForTimeout(400);
  const start = await orbit(page), box = (await page.locator("model-viewer").boundingBox())!;
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width / 2 + 160, box.y + box.height / 2, { steps: 8 });
  await page.mouse.up();
  await expect.poll(async () => Math.abs((await orbit(page)).theta - start.theta)).toBeGreaterThan(0.3);
  await page.getByRole("button", { name: "Zoom in" }).click();
  await page.getByRole("button", { name: "Zoom in" }).click();
  await expect.poll(async () => (await orbit(page)).radius).toBeLessThan(start.radius * 0.98);
  await page.getByRole("button", { name: "Reset view" }).click();
  await expect.poll(async () => Math.abs((await orbit(page)).radius - start.radius) / start.radius).toBeLessThan(0.02);
  await page.getByRole("button", { name: "View and light" }).click();
  await page.locator(".viewer").getByRole("group", { name: "Look from" }).getByRole("button", { name: "Top" }).click();
  await expect.poll(() => page.locator("model-viewer").evaluate((el) => (el as unknown as { getCameraOrbit(): { phi: number } }).getCameraOrbit().phi)).toBeLessThan(0.25);
  await page.getByText("Restaurant", { exact: true }).last().click();
  await expect(page.locator(".viewer")).toHaveAttribute("data-backdrop", "brand");
  await page.getByText("Evening", { exact: true }).click();
  await expect(page.locator("model-viewer")).toHaveJSProperty("exposure", 0.6);
  await page.getByRole("switch", { name: "Shadow" }).click();
  await expect(page.locator("model-viewer")).toHaveJSProperty("shadowIntensity", 0);
  await page.getByRole("button", { name: "Full screen" }).click();
  await expect(page.locator(".viewer")).toHaveClass(/is-full/);
  await page.getByRole("button", { name: "Exit full screen" }).click();
  await expect(page.locator(".viewer")).not.toHaveClass(/is-full/);
});

test("comparing turns both versions together", async ({ page }) => {
  await signIn(page, `/studio/models/compare/${DISH.burger}`);
  await expect(page.locator('.viewer[data-phase="ready"]')).toHaveCount(2, { timeout: 30_000 });
  const box = (await page.locator("model-viewer").first().boundingBox())!;
  const theta = () => page.locator("model-viewer").evaluateAll((all) => all.map((el) => (el as unknown as { getCameraOrbit(): { theta: number } }).getCameraOrbit().theta));
  const before = await theta();
  await page.mouse.move(box.x + 200, box.y + 150);
  await page.mouse.down();
  await page.mouse.move(box.x + 320, box.y + 150, { steps: 6 });
  await page.mouse.up();
  await expect.poll(async () => { const now = await theta(); return Math.abs(now[1]! - before[1]!) > 0.2 && Math.abs(now[0]! - now[1]!) < 0.05; }).toBe(true);
});

test("switching models leaves one viewer and frees the others", async ({ page }) => {
  await signIn(page, "/studio/models");
  const warnings: string[] = [];
  page.on("console", (message) => { if (/too many active webgl|context lost/i.test(message.text())) warnings.push(message.text()); });
  for (let n = 1025; n <= 1030; n++) {
    await page.locator(`a[href$="${id(n)}"]`).click();
    await viewerReady(page);
    await expect(page.locator("model-viewer")).toHaveCount(1);
    await page.goBack();
    await expect(page.locator("model-viewer")).toHaveCount(0);
  }
  expect(warnings).toEqual([]);
});

test.describe("when loading fails", () => {
  test.use({ expectedErrors: /Failed to load resource|glb|fetch|Load failed|not valid JSON|JSON Parse error|JSON\.parse/i });
  test("a missing model file keeps the picture and can be tried again", async ({ page }) => {
    let broken = true;
    await page.route("**/*.glb", (route) => (broken ? route.fulfill({ status: 404, body: "" }) : route.continue()));
    await page.goto(`/m/copper-fig/${DISH.margherita}`);
    await expect(page.getByRole("alert")).toContainText("The 3D model didn't load", { timeout: 20_000 });
    await expect(page.locator(".viewer-poster")).toBeVisible();
    broken = false;
    await page.getByRole("button", { name: "Try again" }).click();
    await viewerReady(page);
  });
  test("a damaged model file is reported too", async ({ page }) => {
    await page.route("**/*.glb", (route) => route.fulfill({ status: 200, contentType: "model/gltf-binary", body: "not a model" }));
    await page.goto(`/m/copper-fig/${DISH.margherita}`);
    await expect(page.getByRole("alert")).toContainText("The 3D model didn't load", { timeout: 20_000 });
  });
});

test("a browser without WebGL gets the photo", async ({ page }) => {
  await page.addInitScript(() => { const original = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, type: string, ...rest: unknown[]) { return type.startsWith("webgl") ? null : (original as (...args: unknown[]) => unknown).call(this, type, ...rest); } as typeof original; });
  await page.goto(`/m/copper-fig/${DISH.margherita}`);
  await expect(page.getByRole("alert")).toContainText("You can still see the photo.");
  await expect(page.getByRole("alert").getByRole("button")).toHaveCount(0); // Trying again would not help.
  await page.getByRole("button", { name: "Photo", exact: true }).click();
  await expect(page.getByRole("img", { name: /Margherita/ })).toBeVisible();
});

test("progress is shown while a slow model loads", async ({ page }) => {
  let release = () => {};
  const gate = new Promise<void>((done) => { release = done; });
  await page.route("**/*.glb", async (route) => { await gate; await route.continue(); });
  await page.goto(`/m/copper-fig/${DISH.margherita}`);
  await expect(page.getByText(/Loading 3D model, \d+%/)).toBeVisible();
  await expect(page.locator(".viewer-poster")).toBeVisible();
  release();
  await viewerReady(page);
});

test("two versions can be judged in the same spot, by form alone, and by their differences", async ({ page }) => {
  await signIn(page, `/studio/models/compare/${DISH.burger}`);
  await expect(page.locator(".viewer[data-phase=ready]")).toHaveCount(2, { timeout: 30_000 });
  const rows = page.getByRole("table").getByRole("row"), all = await rows.count();
  await page.getByRole("switch", { name: "Only differences" }).click();
  expect(await rows.count()).toBeLessThan(all);
  await page.getByText("Same spot", { exact: true }).click();
  const shown = page.getByText(/^Showing version/), first = await shown.innerText();
  await page.getByRole("button", { name: "Right", exact: true }).click();
  await page.getByRole("button", { name: /^Show version/ }).click();
  await expect(shown).not.toHaveText(first);
  const paint = () => page.locator("model-viewer").first().evaluate((viewer) => { const surface = (viewer as unknown as { model: { materials: { pbrMetallicRoughness: { baseColorFactor: number[]; roughnessFactor: number; baseColorTexture: { texture: unknown } } }[] } }).model.materials.map((item) => item.pbrMetallicRoughness); return JSON.stringify(surface.map((item) => [[...item.baseColorFactor], item.roughnessFactor, Boolean(item.baseColorTexture.texture)])); });
  const coloured = await paint();
  await page.getByText("Shape", { exact: true }).click();
  await expect.poll(paint).not.toBe(coloured);
  await page.getByText("As guests see it", { exact: true }).click();
  await expect.poll(paint).toBe(coloured); // Looking must not change the model.
  await expect(page.getByRole("heading", { name: "Photo of the dish" })).toBeVisible();
});

test.describe("a phone that loses its network", () => {
  test.use({ expectedErrors: /ERR_INTERNET_DISCONNECTED|Failed to load resource|glb|fetch|Load failed/i });
  test("the model goes on by itself when the connection is back", async ({ page, context }) => {
    await page.route("**/*.glb", async (route) => { await context.setOffline(true); await route.abort("internetdisconnected"); }, { times: 1 });
    await page.goto(`/m/copper-fig/${DISH.margherita}`);
    await expect(page.locator(".viewer-failed")).toContainText("You are offline", { timeout: 20_000 });
    await context.setOffline(false);
    await viewerReady(page);
  });
});

test("on a slow connection the model waits until it is asked for", async ({ page }) => {
  await page.addInitScript(() => Object.defineProperty(navigator, "connection", { value: { effectiveType: "3g", saveData: false } }));
  const heavy: string[] = [];
  page.on("request", (request) => { if (/\.glb|model-viewer/.test(request.url())) heavy.push(request.url()); });
  await page.goto(`/m/copper-fig/${DISH.margherita}`);
  const open = page.getByRole("button", { name: /^See it in 3D · [\d.]+ MB/ });
  await expect(open).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(heavy).toEqual([]);
  await open.click();
  await viewerReady(page);
});
