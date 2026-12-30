import { accessibilityIssues, DISH, expect, id, overflow, signIn, test, VIEWPORTS, type Page } from "../../../frontend/product/testing/e2e";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });
async function begin(page: Page, scenario: string) {
  await signIn(page, `/studio/dishes/${DISH.funghi}?tab=model`);
  await page.getByRole("button", { name: /Start capture|Capture again/ }).first().click();
  const dialog = page.getByRole("dialog", { name: "New capture" });
  await dialog.getByLabel("Simulation").selectOption(scenario);
  await dialog.getByRole("button", { name: "Start capture" }).click();
  await expect(page.getByRole("heading", { name: "Get the dish ready" })).toBeVisible();
  await page.getByRole("button", { name: "Start capture" }).click();
  await expect(page.locator(".live")).toBeVisible();
}
const views = async (page: Page) => Number(/^(\d+)/.exec(await page.locator(".tally strong").innerText())![1]);
/** Messages pass quickly in a fast simulation, so the page writes them down. */
async function listen(page: Page) {
  await page.evaluate(() => { const said = new Set<string>(); Object.assign(window, { said }); new MutationObserver(() => { const text = document.querySelector(".say")?.textContent; if (text) said.add(text); }).observe(document.body, { subtree: true, childList: true, characterData: true }); });
  return () => page.evaluate(() => [...(window as unknown as { said: Set<string> }).said]);
}
const finished = (page: Page, name: string) => expect(page.getByRole("heading", { name })).toBeVisible({ timeout: 40_000 });

test("blurry photos are refused, low light can be fixed, and the capture completes", async ({ page }) => {
  await begin(page, "retakes");
  const said = await listen(page);
  await finished(page, "Capture complete");
  for (const text of ["Too blurry. Let's retake it", "Improve the lighting", "Point the camera back at the dish", "Photo accepted"]) expect(await said()).toContain(text);
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await finished(page, "Your model is ready to review");
});

test("extra views are requested after the first round", async ({ page }) => {
  await begin(page, "extra");
  const said = await listen(page);
  await expect(page.locator(".tally strong")).toHaveText(/of 18 views/, { timeout: 40_000 });
  await finished(page, "Capture complete");
  for (const text of ["Capture the back of the dish", "One more view from this side"]) expect(await said()).toContain(text);
  await expect(page.getByText("All 18 views are in.")).toBeVisible();
});

test("too few photos stops the capture and explains the failure", async ({ page }) => {
  await begin(page, "sparse");
  await finished(page, "Not enough usable photos");
  await page.getByRole("button", { name: "Build anyway" }).click();
  await finished(page, "The model could not be built");
  await expect(page.getByText("The photos don't overlap enough")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start over" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(0); // The same photos would fail again.
});

test("an engine fault can be tried again", async ({ page }) => {
  await begin(page, "offline");
  await finished(page, "Capture complete");
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await finished(page, "The model could not be built");
  await expect(page.getByText("Your photos are safe.")).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await finished(page, "Your model is ready to review");
});

test.describe("low light", () => {
  test.use({ speed: 3 });
  test("the person can say the light is fixed", async ({ page }) => {
    await begin(page, "sparse");
    await page.getByRole("button", { name: "Light is fixed" }).click({ timeout: 30_000 });
    await expect(page.getByRole("button", { name: "Light is fixed" })).toHaveCount(0, { timeout: 500 });
  });
});

test.describe("interruptions", () => {
  test.use({ speed: 4 });
  test("a dropped connection pauses the screen and comes back", async ({ page }) => {
    await begin(page, "offline");
    await expect(page.getByRole("alert")).toContainText("Connection interrupted", { timeout: 30_000 });
    await expect(page.getByRole("button", { name: "Take photo" })).toBeDisabled();
    await expect(page.getByRole("alert")).toHaveCount(0);
    const before = await views(page);
    await expect.poll(() => views(page)).toBeGreaterThan(before);
  });
  test("pause, leave, reload and resume keep the accepted photos", async ({ page }) => {
    await begin(page, "smooth");
    await expect.poll(() => views(page), { timeout: 20_000 }).toBeGreaterThanOrEqual(2);
    await page.getByRole("button", { name: "Pause" }).click();
    await expect(page.getByText("Capture paused")).toBeVisible();
    const kept = await views(page);
    await page.waitForTimeout(1_500);
    expect(await views(page)).toBe(kept);
    await page.getByRole("button", { name: "Exit capture" }).click();
    await page.getByRole("button", { name: "Save and leave" }).click();
    await expect(page.getByText("Paused").first()).toBeVisible();
    await page.reload();
    await page.getByRole("listitem").filter({ hasText: "Funghi" }).getByRole("link", { name: "Resume" }).click();
    await page.getByRole("button", { name: "Resume" }).click();
    await expect.poll(() => views(page)).toBeGreaterThanOrEqual(kept);
    await expect.poll(() => views(page)).toBeGreaterThan(kept);
  });
  test("a phone call pauses the capture", async ({ page }) => {
    await begin(page, "smooth");
    await expect.poll(() => views(page), { timeout: 20_000 }).toBeGreaterThanOrEqual(1);
    await page.evaluate(() => { Object.defineProperty(document, "hidden", { value: true, configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
    await expect(page.getByText("Capture paused")).toBeVisible();
  });
  test("manual mode waits for the person", async ({ page }) => {
    await begin(page, "smooth");
    await page.getByText("Manual", { exact: true }).tap();
    await expect(page.locator(".say")).toHaveText("Hold still", { timeout: 20_000 });
    await page.waitForTimeout(1_000);
    expect(await views(page)).toBe(0);
    await page.getByRole("button", { name: "Take photo" }).tap();
    await expect.poll(() => views(page)).toBe(1);
  });
  for (const [width, height] of VIEWPORTS) test(`the screen fits and is accessible at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await signIn(page, `/capture/${id(773)}`);
    expect(await accessibilityIssues(page)).toEqual([]);
    await page.getByRole("button", { name: "Resume" }).click();
    await page.getByRole("button", { name: "Pause" }).click();
    await expect(page.getByText("Capture paused")).toBeVisible();
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    expect(await accessibilityIssues(page)).toEqual([]);
    const shutter = (await page.getByRole("button", { name: "Take photo" }).boundingBox())!, mode = (await page.locator(".shutter-row .segmented").boundingBox())!;
    expect(shutter.y + shutter.height, "shutter is on the first screen").toBeLessThanOrEqual(height);
    expect(shutter.x + shutter.width, "shutter and mode do not overlap").toBeLessThanOrEqual(mode.x);
  });
});

test.describe("camera", () => {
  test.use({ speed: 1 });
  test.skip(({ browserName }) => browserName === "webkit", "Playwright's WebKit has no camera interface");
  test("the preview is local: nothing is sent, and the camera is released on exit", async ({ page }) => {
    await page.addInitScript(() => { const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices), kept: MediaStream[] = []; Object.assign(window, { streams: kept }); navigator.mediaDevices.getUserMedia = async (wanted) => { Object.assign(window, { wanted }); const stream = await original(wanted); kept.push(stream); return stream; }; });
    await begin(page, "smooth");
    const sent: string[] = [];
    page.on("request", (request) => { if (request.method() !== "GET") sent.push(request.url()); });
    await page.getByText("This device's camera").click();
    await expect.poll(() => page.locator("video").evaluate((video: HTMLVideoElement) => video.videoWidth)).toBeGreaterThan(0);
    expect(await page.evaluate(() => (window as unknown as { wanted: unknown }).wanted)).toMatchObject({ audio: false, video: { facingMode: { ideal: "environment" } } });
    await expect(page.getByText("frames are not analysed, saved or sent")).toBeVisible();
    await page.getByRole("button", { name: "Exit capture" }).click();
    await page.getByRole("button", { name: "Save and leave" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Capture" })).toBeVisible();
    expect(await page.evaluate(() => (window as unknown as { streams: MediaStream[] }).streams.flatMap((s) => s.getTracks()).map((track) => track.readyState))).toEqual(["ended"]);
    expect(sent).toEqual([]);
  });
});
for (const [name, title] of [["NotAllowedError", "Camera access is blocked"], ["NotFoundError", "No camera found"], ["NotReadableError", "The camera is in use"]] as const) {
  test(`camera problem ${name} has a way out`, async ({ page }) => {
    await page.addInitScript((error) => { if (!navigator.mediaDevices) Object.defineProperty(navigator, "mediaDevices", { value: {} }); navigator.mediaDevices.getUserMedia = async () => { throw new DOMException("", error); }; }, name);
    await begin(page, "smooth");
    await page.getByText("This device's camera").click();
    await expect(page.getByRole("alert")).toContainText(title);
    await page.getByRole("button", { name: "Use simulated view" }).click();
    await expect(page.locator(".simulated")).toBeVisible();
  });
}
