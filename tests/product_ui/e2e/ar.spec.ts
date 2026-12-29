import { devices, DISH, expect, test, viewerReady, type Page } from "../../../frontend/product/testing/e2e";

// Emulated browsers. They prove the choice of path and the recovery, not AR on a real phone.
const { defaultBrowserType: _a, ...pixel } = devices["Pixel 7"], { defaultBrowserType: _i, ...iphone } = devices["iPhone 15"];
const open = async (page: Page) => { await page.goto(`/m/copper-fig/${DISH.margherita}`); await viewerReady(page); };

test("a computer is told to use a phone", async ({ page }) => {
  await open(page);
  await expect(page.getByText("Open this menu on a phone to place the dish on your table.")).toBeVisible();
  await expect(page.locator("model-viewer")).not.toHaveAttribute("ar", /.*/);
});

test.describe("Android", () => {
  test.use(pixel);
  test("Scene Viewer is offered with instructions and a preview-size statement", async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(navigator, "xr", { value: { isSessionSupported: async () => false }, configurable: true }));
    await open(page);
    const viewer = page.locator("model-viewer");
    await expect(viewer).toHaveAttribute("ar-modes", "scene-viewer");
    await expect(viewer).toHaveAttribute("ar-scale", "auto"); // Fixed only with a verified size.
    await page.getByRole("button", { name: "View on your table" }).tap();
    const sheet = page.getByRole("dialog", { name: "Place it on your table" });
    await expect(sheet.getByText("Tap to place the dish")).toBeVisible();
    await expect(sheet.getByText("it may look larger or smaller than the real one")).toBeVisible();
    await expect(sheet.getByText("The picture stays on your phone.")).toBeVisible();
    await sheet.getByRole("button", { name: "Stay in 3D" }).tap();
    await expect(sheet).toBeHidden();
  });
  test("a WebXR session that is refused explains what to do and can be tried again", async ({ page }) => {
    await page.addInitScript(() => Object.defineProperty(navigator, "xr", { value: Object.assign(new EventTarget(), { isSessionSupported: async (mode: string) => mode === "immersive-ar", requestSession: async () => { throw new DOMException("denied", "NotAllowedError"); } }), configurable: true }));
    await open(page);
    await expect(page.locator("model-viewer")).toHaveAttribute("ar-modes", "webxr");
    await page.getByRole("button", { name: "View on your table" }).tap();
    await page.getByRole("button", { name: "Open camera view" }).tap();
    await expect(page.getByRole("dialog", { name: "AR didn't start" }).getByRole("alert")).toContainText("Allow camera access");
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    await page.getByRole("button", { name: "Stay in 3D" }).tap();
    await viewerReady(page);
  });
  test("a browser that cannot do AR keeps the 3D view", async ({ browser, baseURL }) => {
    const context = await browser.newContext({ ...pixel, baseURL: baseURL!, userAgent: "Mozilla/5.0 (Android 16; Mobile; rv:146.0) Gecko/146.0 Firefox/146.0" }), page = await context.newPage();
    await page.addInitScript(() => Object.defineProperty(navigator, "xr", { value: undefined, configurable: true }));
    await open(page);
    await expect(page.getByText("This device or browser doesn't support AR.")).toBeVisible();
    await context.close();
  });
});

test.describe("iPhone", () => {
  test.use(iphone);
  test("Quick Look gets the USDZ file", async ({ page }) => {
    await page.addInitScript(() => { const supports = DOMTokenList.prototype.supports; DOMTokenList.prototype.supports = function (this: DOMTokenList, token: string) { return token === "ar" || supports.call(this, token); }; });
    await open(page);
    await expect(page.locator("model-viewer")).toHaveAttribute("ar-modes", "quick-look");
    const source = await page.locator("model-viewer").getAttribute("ios-src"), file = await page.request.get(source!);
    expect(source).toMatch(/pizza\.usdz$/);
    expect([file.status(), file.headers()["content-type"]]).toEqual([200, "model/vnd.usdz+zip"]);
    await expect(page.getByRole("button", { name: "View on your table" })).toBeVisible();
  });
  test("another iPhone browser is sent to Safari", async ({ page }) => {
    await open(page);
    await expect(page.getByText("Open this page in Safari to use AR on iPhone.")).toBeVisible();
  });
});
