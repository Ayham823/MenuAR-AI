import { readFile } from "node:fs/promises";
import { accessibilityIssues, devices, expect, overflow, test, viewerReady } from "../../../frontend/product/testing/e2e";
import { en } from "../../../frontend/product/src/i18n/en";

const { defaultBrowserType: _, ...pixel } = devices["Pixel 7"];
test.use(pixel);

test("the phone check records what the tester saw and claims nothing by itself", async ({ page, browserName }) => {
  test.skip(browserName === "webkit", "Playwright's WebKit has no camera interface");
  await page.goto("/device-check");
  await viewerReady(page);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expect(await accessibilityIssues(page)).toEqual([]);
  await expect(page.getByRole("button", { name: "Download report" })).toBeDisabled(); // The phone must be named first.
  await page.getByLabel("Phone and system").fill("Emulated Pixel 7");
  await page.getByRole("button", { name: "Open the camera" }).tap();
  await page.getByRole("button", { name: "Take a test photo" }).tap();
  await expect(page.getByRole("img", { name: "Test photo" })).toBeVisible();
  await page.getByRole("group", { name: "It stays in place when you walk around it" }).getByText("No", { exact: true }).tap();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: "Download report" }).tap()]);
  const report = JSON.parse(await readFile(await download.path(), "utf8"));
  expect(report).toMatchObject({ format: "menuar.device-check.v2", phoneAsTyped: "Emulated Pixel 7", camera: { state: "live" }, model: { scale: "display_only", provenance: "synthetic_demo" }, answers: { camera: "untried", stays: "fail", opens: "untried" } });
  expect(report.camera.photo.width).toBeGreaterThan(0);
});
test("the written test sheet asks the same questions", async () => {
  const sheet = await readFile("../../docs/product-ui/DEVICE-TESTS.md", "utf8");
  for (const name of ["camera", "photo", "opens", "table", "stays", "colour", "move", "size", "returns", "denied"] as const) expect(sheet).toContain(en[`device.${name}`]);
});
