import { accessibilityIssues, DISH, expect, id, overflow, signIn, test, viewerReady, VIEWPORTS } from "../../../frontend/product/testing/e2e";

const GROUPS: Record<string, string[]> = {
  public: ["/", "/sign-in", "/sign-up", "/m/copper-fig", `/m/copper-fig/${DISH.burger}`, `/m/copper-fig/${DISH.lemonade}`, "/m/unknown", "/no-such-page"],
  "studio lists": ["/studio", "/studio/menu", "/studio/capture", "/studio/jobs", "/studio/jobs/diagnostics", "/studio/models", "/studio/publish", "/studio/print"],
  "studio details": [`/studio/dishes/${DISH.burger}`, `/studio/dishes/${DISH.burger}?tab=photos`, `/studio/dishes/${DISH.burger}?tab=model`, "/studio/dishes/new", `/studio/models/${id(1025)}`, `/studio/models/${id(1030)}`, `/studio/models/compare/${DISH.burger}`, "/studio/restaurant", "/studio/settings", "/studio/preview"],
};

for (const [width, height] of VIEWPORTS) for (const [group, paths] of Object.entries(GROUPS)) {
  test(`${group} pages fit and are accessible at ${width}px`, async ({ page }) => {
    test.setTimeout(120_000);
    await page.setViewportSize({ width, height });
    if (group !== "public") await signIn(page);
    for (const path of paths) {
      await page.goto(path);
      await expect(page.locator("h1"), path).toHaveCount(1);
      await expect(page.locator(".skeleton"), path).toHaveCount(0);
      expect(await overflow(page), `${path} scrolls sideways`).toBeLessThanOrEqual(0);
      expect(await accessibilityIssues(page), path).toEqual([]);
    }
  });
}

test("the page works with the keyboard alone", async ({ page, browserName }) => {
  await signIn(page);
  await page.goto("/studio");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  if (browserName !== "webkit") await expect(async () => { // Playwright's WebKit does not move the focus with Tab. The page moves focus to its heading once it has loaded, which can come after the blur.
    await page.evaluate(() => (document.activeElement as HTMLElement).blur());
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Skip to content" })).toBeFocused({ timeout: 500 });
  }).toPass();
  await page.goto("/studio/menu");
  await page.getByRole("button", { name: "Edit categories" }).press("Enter");
  const drawer = page.getByRole("dialog", { name: "Categories" });
  await expect(drawer).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(drawer).toBeHidden();
  await expect(page.getByRole("button", { name: "Edit categories" })).toBeFocused();
});

test("a phone reaches every studio page from the bottom bar", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await signIn(page);
  for (const name of ["Menu", "Capture"]) {
    await page.getByRole("navigation", { name: "Main navigation" }).getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  }
  for (const name of ["Processing", "Publish and QR", "Menu preview", "Restaurant", "Settings"]) {
    await page.getByRole("button", { name: "More" }).click();
    await page.getByRole("dialog").getByRole("link", { name }).click();
    await expect(page.getByRole("dialog")).toBeHidden();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  }
});

test.describe("reduced motion", () => {
  test.use({ contextOptions: { reducedMotion: "reduce" } });
  test("the model does not turn by itself", async ({ page }) => {
    await page.goto(`/m/copper-fig/${DISH.margherita}`);
    await viewerReady(page);
    await expect(page.getByRole("button", { name: "Turn automatically" })).toBeVisible();
  });
});
