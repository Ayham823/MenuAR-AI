import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { accessibilityIssues, expect, overflow, test, VIEWPORTS, type Page } from "../../../frontend/product/testing/e2e";

/**
 * The guided capture against the real server. The camera is a canvas that shows drawn photos of the sheet, and a small script walks as a person
 * would: it reads the one instruction on the page and moves. Every research decision here is a FIXTURE written by the test, not an answer of FA-MONBV.
 */
const API = "/product/v1", REPO = resolve(process.cwd(), "../.."), DATA = resolve(process.cwd(), "node_modules/.cache/product-server"), WALK = resolve(process.cwd(), "node_modules/.cache/guided-walk");
const PIN = /^PIN = "([0-9a-f]{40})"/m.exec(readFileSync(resolve(REPO, "integration/e06/shadow.py"), "utf8"))![1]!;
let serial = 0;

test.beforeAll(() => {
  test.setTimeout(120_000);
  const python = [".venv/Scripts/python.exe", ".venv/bin/python"].map((name) => resolve(REPO, name)).find(existsSync)!;
  if (!existsSync(resolve(WALK, "90-50.jpg"))) execFileSync(python, ["-B", resolve(REPO, "tests/product_ui/sheet/draw.py"), "--walk", WALK]);
});

async function call<T = { id: string }>(page: Page, method: string, path: string, data: unknown = {}): Promise<T> {
  const response = await page.request.fetch(API + path, { method, headers: { origin: test.info().project.use.baseURL! }, ...(method === "GET" ? {} : { data }) });
  expect(response.ok(), `${method} ${path}: ${response.status()}`).toBe(true);
  return (await response.json()) as T;
}
interface Seen { stateRevision: number; capturesSha256: string; research: { state: string | null; decision: { decisionId: string } | null } }
interface Phone { azimuth: number; elevation: number; covered: boolean; dark: boolean }
const phone = (page: Page, change: Partial<Phone>) => page.evaluate((next) => { Object.assign((window as never as { phone: object }).phone, next); }, change);
const where = (page: Page) => page.evaluate(() => ({ ...(window as never as { phone: Phone }).phone }));
const says = (page: Page) => page.locator(".guided .say").getAttribute("data-instruction");
const accepted = (page: Page, count: number) => expect(page.getByTestId("accepted")).toHaveText(`${count} of 12 photos accepted`);

/** Shows the drawn photo for the place in `window.phone`. */
async function drawnCamera(page: Page) {
  await page.route("**/drawn/*.jpg", (route) => route.fulfill({ path: resolve(WALK, new URL(route.request().url()).pathname.split("/").pop()!) }));
  await page.addInitScript(() => {
    const state = Object.assign(window, { phone: { azimuth: 0, elevation: 40, covered: false, dark: false } }).phone, images = new Map<string, HTMLImageElement>(), canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!;
    canvas.width = 720; canvas.height = 960;
    let tick = 0;
    setInterval(() => {
      const name = `${state.azimuth}-${state.elevation}`, image = images.get(name) ?? Object.assign(new Image(), { src: `/drawn/${name}.jpg` });
      images.set(name, image);
      if (!image.complete || !image.naturalWidth) return;
      pen.drawImage(image, 0, 0);
      if (state.covered) { pen.fillStyle = "#888"; pen.fillRect(0, 0, 720, 960); }
      if (state.dark) { pen.fillStyle = "rgb(0 0 0 / .93)"; pen.fillRect(0, 0, 720, 960); }
      pen.fillStyle = `rgb(${tick++ % 255} 0 0)`; pen.fillRect(0, 0, 2, 2); // A canvas that never changes sends no pictures.
    }, 33);
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: async () => canvas.captureStream(30), enumerateDevices: async () => [{ kind: "videoinput", deviceId: "drawn" }] } });
  });
}
async function begin(page: Page) {
  const tag = `${Date.now().toString(36)}${process.pid.toString(36)}g${serial++}`;
  let event: Seen | null = null;
  page.on("websocket", (socket) => socket.on("framereceived", ({ payload }) => { const next = JSON.parse(String(payload)) as Seen; if (next.capturesSha256) event = next; }));
  await drawnCamera(page);
  await call(page, "POST", "/account/sign-up", { name: "Test Owner", email: `${tag}@example.test`, password: "local-test-password" });
  await call(page, "PUT", "/restaurant", { slug: `r-${tag}`, name: "North Table", cuisine: "", description: "", address: "", phone: "", hours: "", currency: "EUR", branding: { theme: "basil", monogram: "NT", tagline: "", coverImageUrl: null } });
  const category = await call(page, "POST", "/categories", { name: "Mains" }), dish = await call(page, "POST", "/dishes", { ingredients: ["flour"], allergens: [], allergensConfirmed: true, diets: [], available: true, description: "", name: "House Pie", priceMinor: 1350, categoryId: category.id });
  const { id } = await call(page, "POST", "/capture-sessions", { dishId: dish.id, engine: "outline-hull-v1" });
  await page.goto(`/capture/${id}`);
  await page.getByLabel("I agree to save my photos of this dish").check();
  await page.getByRole("button", { name: "Start capture" }).click();
  await expect(page.locator(".guided")).toBeVisible();
  const name = createHash("sha256").update(id).digest("hex");
  /** A fixture decision for the photos the server has now. */
  const decide = (decisionId: string, azimuth: number, elevation: number, more: object = {}) => {
    const now = Date.now(), file = resolve(DATA, "e06/decisions", `${name}.json`);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, JSON.stringify({ format: "menuar.e06-decision.v1", calibration: null, unavailable: null, capabilities: null, decision: { sessionId: name, decisionId: `${tag}-${decisionId}`, observationId: "fixture", stateRevision: event!.stateRevision, capturesSha256: event!.capturesSha256, calibrationId: null, provider: "fixture", researchVersion: PIN, strategy: "fixture", action: "MOVE_TO_TARGET", targetPose: { coordinateFrame: "sheet_z_up_mm", azimuth, elevation, distance: null }, issuedAt: now, validUntil: now + 120_000, ...more } }));
  };
  const history = async (decisionId: string) => (await call<{ entries: { kind: string; body: string }[] }>(page, "GET", `/capture-sessions/${id}/log`)).entries.filter((row) => row.kind === "DECISION_EVENT").map((row) => JSON.parse(row.body) as { decisionId: string; state: string; deviation?: { directionDeg: number } }).filter((row) => row.decisionId === `${tag}-${decisionId}`);
  return { id, decide, history, event: () => event! };
}
/** Walks as the page says until it says something else. Returns every instruction on the way. */
async function walk(page: Page, until: () => Promise<boolean>) {
  const heard: string[] = [];
  for (let steps = 0; steps < 60 && !(await until()); steps++) {
    const now = (await says(page))!, at = await where(page);
    if (heard.at(-1) !== now) heard.push(now);
    const side = now.startsWith("right") ? 5 : now.startsWith("left") ? -5 : 0, up = now === "raise" ? 10 : now === "lower" ? -10 : 0;
    if (side || up) await phone(page, { azimuth: Math.min(90, Math.max(0, at.azimuth + side)), elevation: Math.min(50, Math.max(30, at.elevation + up)) });
    await page.waitForTimeout(350);
  }
  expect(await until()).toBe(true);
  return heard;
}
const count = (page: Page) => page.getByTestId("accepted").textContent().then((text) => Number.parseInt(text ?? "", 10));

test("the page leads to each view and takes the photo by itself", async ({ page }) => {
  test.setTimeout(120_000);
  const { decide, history, event } = await begin(page);
  await expect(page.locator(".say")).toHaveText("Show the dish and the sheet, then take the first photo");
  await expect(page.locator(".signals")).toContainText("Position: Found");
  await expect(page.getByText("Coverage assessment unavailable")).toBeVisible();
  await page.getByRole("button", { name: "Take photo" }).click();
  await accepted(page, 1);

  await expect.poll(() => event().stateRevision).toBe(1);
  decide("one", 45, 40);
  await expect(page.locator(".say")).toHaveText("Walk to your right");
  await expect(page.locator(".guided .arrow.right")).toBeVisible();
  await expect(page.getByText("Step a little to the side")).toHaveCount(0); // No second instruction.
  await page.screenshot({ path: test.info().outputPath("guided.png") });
  const heard = await walk(page, async () => (await count(page)) === 2);
  expect(heard.filter((word) => word.startsWith("left"))).toEqual([]);
  const steps = await history("one");
  expect(steps.map((row) => row.state)).toEqual(expect.arrayContaining(["RECEIVED", "VALIDATED", "ACTIVE", "REACHED", "EXECUTED"]));
  expect(steps.find((row) => row.state === "REACHED")!.deviation!.directionDeg).toBeLessThanOrEqual(10);

  // The used decision is over. Nothing more is taken until research names another view.
  await expect(page.locator(".say")).toHaveText("Waiting for the next view");
  await page.waitForTimeout(2500);
  await accepted(page, 2);
  await expect.poll(() => event().stateRevision).toBe(2);
  decide("two", 20, 50);
  expect(await walk(page, async () => (await count(page)) === 3)).toContain("raise");
  expect((await history("two")).at(-1)!.state).toBe("EXECUTED");
});

test("the sheet can disappear and come back", async ({ page }) => {
  test.setTimeout(90_000);
  const { decide, history, event } = await begin(page);
  await expect.poll(() => event()?.research).toBeTruthy();
  decide("lost", 60, 40);
  await expect(page.locator(".say")).toHaveText("Walk to your right");
  const again: number[] = [];
  for (let round = 0; round < 3; round++) {
    await phone(page, { covered: true });
    await expect(page.locator(".say")).toHaveText("Point the camera at the printed sheet");
    await expect.poll(async () => (await history("lost")).at(-1)!.state).toBe("TRACKING_LOST");
    again.push(await page.evaluate(() => new Promise<number>((done) => { const begun = performance.now(), look = () => (document.querySelector(".guided .say")!.getAttribute("data-instruction") === "right" ? done(performance.now() - begun) : requestAnimationFrame(look)); (window as never as { phone: Phone }).phone.covered = false; look(); })));
    await expect.poll(async () => (await history("lost")).at(-1)!.state).toBe("ACTIVE");
  }
  test.info().annotations.push({ type: "found again, ms", description: again.map(Math.round).join(", ") });
  expect(Math.max(...again)).toBeLessThan(2000);
  await phone(page, { dark: true });
  await expect(page.locator(".say")).toHaveText("Too dark. Add light");
  await phone(page, { dark: false });

  await page.getByRole("button", { name: "I can't get there" }).click();
  await expect(page.locator(".say")).toHaveText("Show the dish and the sheet, then take the first photo");
  expect((await history("lost")).at(-1)!.state).toBe("CANCELLED");

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Phone report" }).click();
  const file = await (await download).path(), report = JSON.parse(readFileSync(file, "utf8"));
  expect(report.format).toBe("menuar.phone-report.v1");
  expect(report.tracking.secondsWithoutPlace.count).toBe(3);
  expect(JSON.stringify(report)).not.toMatch(/deviceId|groupId|example\.test|North Table|House Pie/);
  writeFileSync(test.info().outputPath("report.json"), JSON.stringify(report, null, 1));
});

test("an old or foreign decision moves nobody", async ({ page }) => {
  const { decide, event } = await begin(page);
  await expect.poll(() => event()?.research).toBeTruthy();
  const waiting = () => expect(page.locator(".say")).toHaveText("Show the dish and the sheet, then take the first photo");
  decide("old-photos", 60, 40, { stateRevision: 7 });
  await page.waitForTimeout(800);
  await waiting();
  decide("other-capture", 60, 40, { sessionId: "0".repeat(64) });
  await page.waitForTimeout(800);
  await waiting();
  decide("short", 60, 40, { validUntil: Date.now() + 1500 });
  await expect(page.locator(".say")).toHaveText("Walk to your right");
  await waiting(); // It ran out.
  await accepted(page, 0);
});

test("manual shutter, layouts and accessibility", async ({ page }) => {
  test.setTimeout(90_000);
  const { decide, event } = await begin(page);
  await expect.poll(() => event()?.research).toBeTruthy();
  await page.getByText("Manual", { exact: true }).click();
  decide("here", 0, 40);
  await expect(page.locator(".say")).toHaveText("You're there. Take the photo");
  await page.waitForTimeout(2000);
  await accepted(page, 0);
  for (const [width, height] of [...VIEWPORTS, [844, 390]] as const) { await page.setViewportSize({ width, height }); expect(await overflow(page), `${width}`).toBe(0); }
  expect(await accessibilityIssues(page)).toEqual([]);
  await page.getByRole("button", { name: "Take photo" }).click();
  await accepted(page, 1);
  await page.getByRole("button", { name: "Go on without guidance" }).click();
  await expect(page.getByText("1 of 12 photos accepted", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Back to guidance" }).click();
  await accepted(page, 1);
});

test("the direct address needs no account and no choice", async ({ page }) => {
  await drawnCamera(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/start?guided");
  await expect(page.getByText("Lay the printed sheet with the small squares flat on the table")).toBeVisible();
  await expect(page.getByText("it also takes photos by itself once you are there")).toBeVisible();
  await page.getByRole("button", { name: "Agree and start" }).click();
  await expect(page.locator(".signals")).toContainText("Position: Found");
  await page.getByRole("button", { name: "Take photo" }).click();
  await accepted(page, 1);
  expect(await overflow(page)).toBe(0);
  await page.screenshot({ path: test.info().outputPath("phone.png") });
});
