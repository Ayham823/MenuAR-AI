import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { connect } from "node:net";
import { resolve } from "node:path";
import { accessibilityIssues, approve, expect, overflow, test, viewerReady, VIEWPORTS, type Page } from "../../../frontend/product/testing/e2e";

/** The interface against Codex's real server. Every test makes its own account in a throwaway database. */
const API = "/product/v1", PASSWORD = "local-test-password";
let serial = 0;
const unique = () => `${Date.now().toString(36)}${process.pid.toString(36)}${serial++}`;
const plain = { ingredients: ["flour"], allergens: ["gluten"], allergensConfirmed: true, diets: [], available: true, description: "Slow dough." };

async function call<T = { id: string }>(page: Page, method: string, path: string, data: unknown = {}): Promise<T> {
  const response = await page.request.fetch(API + path, { method, headers: { origin: test.info().project.use.baseURL! }, ...(method === "GET" ? {} : { data }) });
  expect(response.ok(), `${method} ${path}: ${response.status()}`).toBe(true);
  return (await response.json()) as T;
}
async function restaurant(page: Page) {
  const tag = unique(), email = `t${tag}@example.test`;
  await call(page, "POST", "/account/sign-up", { name: "Test Owner", email, password: PASSWORD });
  await call(page, "PUT", "/restaurant", { slug: `r-${tag}`, name: "North Table", cuisine: "", description: "", address: "", phone: "", hours: "", currency: "EUR", branding: { theme: "basil", monogram: "NT", tagline: "", coverImageUrl: null } });
  const category = await call(page, "POST", "/categories", { name: "Mains" }), dish = await call(page, "POST", "/dishes", { ...plain, name: "House Pie", priceMinor: 1350, categoryId: category.id });
  return { email, slug: `r-${tag}`, dish: dish.id };
}
const session = (page: Page, dishId: string, engine = "outline-hull-v1") => call(page, "POST", "/capture-sessions", { dishId, engine });
function uploads(page: Page) { const sent: string[] = []; page.on("request", (request) => { if (request.url().endsWith("/frames")) sent.push(request.method()); }); return sent; }
/** Pictures that differ from each other and hold enough detail for the server's checks. */
const pictures = (page: Page, seeds: number[], light = 1) => page.evaluate(({ seeds, light }) => seeds.map((seed) => { const canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!; canvas.width = 640; canvas.height = 480; for (let i = 0; i < 300; i++) { pen.fillStyle = `hsl(${(i * 47 + seed * 31) % 360} 70% ${((i * 13 + seed * 7) % 80 + 10) * light}%)`; pen.fillRect((i * 97 + seed * 53) % 640, (i * 61 + seed * 29) % 480, 70, 60); } return canvas.toDataURL("image/jpeg", 0.9).split(",")[1]!; }), { seeds, light }).then((all) => all.map((data, i) => ({ name: `p${seeds[i]}.jpg`, mimeType: "image/jpeg", buffer: Buffer.from(data, "base64") })));
async function begin(page: Page, id: string) {
  await page.goto(`/capture/${id}`);
  await page.getByLabel("I agree to save my photos of this dish").check();
  await page.getByRole("button", { name: /Start capture|Resume/ }).click();
  await unguided(page);
}
/** This server runs with research, so the guided page comes first. These tests are about the plain one. */
async function unguided(page: Page) {
  await expect(page.locator(".photos")).toBeVisible();
  if (await page.locator(".guided").count()) await page.getByRole("button", { name: "Go on without guidance" }).click();
  await expect(page.locator(".photos:not(.guided)")).toBeVisible();
}
const accepted = (page: Page, done: number, total = 12) => expect(page.getByText(`${done} of ${total} photos accepted`, { exact: true })).toBeVisible();
const cameraLive = (page: Page) => expect.poll(() => page.locator("video").evaluate((video: HTMLVideoElement) => video.videoWidth)).toBeGreaterThan(0);

test("from sign-up to a dish that guests can turn around", async ({ page, browser, baseURL }) => {
  test.setTimeout(90_000);
  const tag = unique();
  await page.goto("/sign-up");
  await expect(page.getByText("This is a demo sign-in")).toHaveCount(0);
  await page.getByLabel("Your name").fill("Test Owner");
  await page.getByLabel("Email").fill(`t${tag}@example.test`);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Restaurant name").fill(`Table ${tag}`);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Open my workspace" }).click();
  await expect(page.getByText("Your menu is not published")).toBeVisible();
  await expect(page.getByText("Demo data")).toHaveCount(0);

  await page.goto("/studio/dishes/new");
  await page.getByLabel("Name").fill("House Pie");
  await page.getByLabel("Price").fill("13.50");
  await page.getByLabel("I checked this list, and it is complete").check();
  await page.getByRole("button", { name: "Create dish" }).click();
  await page.getByTestId("photo-input").setInputFiles("public/demo/images/pizza.webp");
  await expect(page.locator(".photo img")).toHaveJSProperty("complete", true);
  await expect.poll(() => page.locator(".photo img").evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);

  await page.getByRole("link", { name: "3D model", exact: true }).click();
  await page.getByRole("button", { name: "Start capture" }).click();
  const dialog = page.getByRole("dialog", { name: "New capture" });
  await expect(dialog.getByRole("radio")).toHaveCount(5);
  await expect(dialog.getByRole("radio", { name: /Food outline hull 4 to 12/ })).toBeChecked();
  expect(await accessibilityIssues(page)).toEqual([]);
  await dialog.getByRole("button", { name: "Start capture" }).click();
  await expect(page.getByRole("heading", { name: "Get the dish ready" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start capture" })).toBeDisabled(); // No photo without consent.
  await page.getByLabel("I agree to save my photos of this dish").check();
  await page.getByRole("button", { name: "Start capture" }).click();
  await unguided(page);
  await cameraLive(page);
  await expect(page.getByRole("button", { name: "Finish" })).toBeDisabled();
  await page.getByRole("button", { name: "Take photo" }).click();
  await accepted(page, 1);
  // Two moments of the browser's test pattern can look alike, and the server refuses near repeats. The others are different pictures.
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, [2, 3, 4]));
  await accepted(page, 4);
  await expect(page.getByRole("list", { name: "Photos from this visit" }).getByRole("listitem")).toHaveCount(4);
  await page.getByRole("button", { name: "Finish" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Finish" }).click();
  await expect(page.getByRole("heading", { name: "Ready to build" })).toBeVisible();
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await expect(page.getByRole("progressbar", { name: "Build steps" })).toHaveAttribute("aria-valuetext", /^Step [234] of 6: (Finding camera positions|Building the shape|Adding colour and texture)$/);
  await expect(page.locator("body")).not.toContainText("%"); // Steps are counted. No engine measures a share of the work.
  await page.getByRole("link", { name: "Review model" }).click({ timeout: 40_000 });
  await viewerReady(page);
  await expect(page.getByText("Reconstructed from photos")).toBeVisible();
  await expect(page.getByText("Not measured")).toBeVisible();
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await approve(page);
  await expect(page.getByText("On the menu").first()).toBeVisible();
  await page.goto("/studio/publish");
  await page.getByRole("switch", { name: "Show to guests: House Pie" }).click();
  await page.getByRole("button", { name: "Publish menu" }).click();
  await expect(page.getByText("Your menu is live")).toBeVisible();

  const guests = await browser.newContext({ baseURL: baseURL!, viewport: { width: 390, height: 844 } }), guest = await guests.newPage();
  await guest.goto(`/m/table-${tag}`);
  await guest.getByRole("link", { name: /House Pie/ }).click();
  await viewerReady(guest);
  await expect(guest.getByText("This dish hasn't been measured.")).toBeVisible();
  expect(await overflow(guest)).toBeLessThanOrEqual(0);
  await guests.close();
});

test("native capture sends one photo for each press", async ({ page }) => {
  const { dish } = await restaurant(page), { id } = await session(page, dish), sent = uploads(page);
  await begin(page, id);
  await cameraLive(page);
  await page.waitForTimeout(1_200);
  expect(sent, "nothing is sent without a press").toEqual([]);
  await page.getByRole("button", { name: "Take photo" }).dblclick();
  await expect(page.getByText(/[12] of 12 photos accepted/).first()).toBeVisible();
  await page.waitForTimeout(700);
  const kept = await call<{ acceptedCount: number; rejectedCount: number }>(page, "GET", `/capture-sessions/${id}`);
  expect(kept.acceptedCount + kept.rejectedCount).toBe(sent.length);
});

test("refused pictures say why, and only the server's checks are claimed", async ({ page }) => {
  const { dish } = await restaurant(page), { id } = await session(page, dish);
  await begin(page, id);
  const input = page.getByTestId("frame-input"), [good] = await pictures(page, [1]), [dark] = await pictures(page, [2], 0.05), say = page.locator(".say");
  await input.setInputFiles([good!]);
  await accepted(page, 1);
  await input.setInputFiles([dark!]);
  await expect(say).toHaveText("Not used: too dark or too bright");
  await input.setInputFiles([good!]);
  await expect(say).toHaveText("Not used: too similar to a photo you already took");
  await expect(page.getByText("2 not used")).toBeVisible();
  await page.getByRole("button", { name: /^Open photo\. Not used: too similar/ }).click();
  await expect(page.getByRole("dialog").getByRole("img", { name: "Photo you took" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.locator(".gauges, .arrow, .count")).toHaveCount(0); // Distance, height and focus are not measured.
  await expect(page.getByText("Auto", { exact: true })).toHaveCount(0); // The server takes no photos by itself.
  await input.setInputFiles([{ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("x") }]);
  await expect(page.getByRole("alert")).toContainText("notes.txt");
});

test("leave, reload and resume keep the photos, and a full capture ends by itself", async ({ page }) => {
  const { dish } = await restaurant(page), { id } = await session(page, dish);
  await begin(page, id);
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, [1, 2, 3]));
  await accepted(page, 3);
  await page.getByRole("button", { name: "Exit capture" }).click();
  await page.getByRole("button", { name: "Save and leave" }).click();
  await expect(page.getByText("Paused")).toBeVisible();
  await page.reload();
  await page.getByRole("link", { name: "Resume" }).click();
  await page.getByRole("button", { name: "Resume" }).click(); // The same visit, so consent is remembered.
  await unguided(page);
  await accepted(page, 3);
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]));
  await expect(page.getByRole("heading", { name: "Ready to build" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("12 photos were accepted.")).toBeVisible();
});

test.describe("connection", () => {
  test.use({ expectedErrors: /ERR_|WebSocket|Failed to load resource/ });
  test("a photo whose answer was lost is not saved twice", async ({ page }) => {
    const { dish } = await restaurant(page), { id } = await session(page, dish);
    await begin(page, id);
    const [first, second] = await pictures(page, [1, 2]);
    await page.route("**/frames", async (route) => { await route.fetch(); await route.abort("connectionreset"); }, { times: 1 });
    await page.getByTestId("frame-input").setInputFiles([first!]);
    await accepted(page, 1);
    await page.route("**/frames", (route) => route.abort("connectionreset"), { times: 1 });
    await page.getByTestId("frame-input").setInputFiles([second!]);
    await expect(page.getByRole("alert")).toContainText("The photo is still here");
    await page.getByRole("button", { name: "Send again" }).click();
    await accepted(page, 2);
    expect(await call(page, "GET", `/capture-sessions/${id}`)).toMatchObject({ acceptedCount: 2, rejectedCount: 0 });
  });
  test("going offline pauses the screen and coming back continues", async ({ page, context }) => {
    const { dish } = await restaurant(page), { id } = await session(page, dish);
    await begin(page, id);
    const [first] = await pictures(page, [1]);
    await context.setOffline(true);
    await expect(page.getByRole("alert")).toContainText("Connection interrupted");
    await expect(page.getByRole("button", { name: "Take photo" })).toBeDisabled();
    await context.setOffline(false);
    await expect(page.getByRole("alert")).toHaveCount(0);
    await page.getByTestId("frame-input").setInputFiles([first!]);
    await accepted(page, 1);
  });
  test("an ended sign-in asks for it and comes back to the page", async ({ page, context }) => {
    const { email } = await restaurant(page);
    await page.goto("/studio/capture");
    await expect(page.getByText("No captures yet")).toBeVisible();
    await context.clearCookies();
    await page.getByRole("button", { name: "New capture" }).click(); // The dialog asks the server for its engines, and learns it here.
    await expect(page).toHaveURL(/sign-in\?next=/);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password").fill("not-the-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText("That email and password don't match an account.")).toBeVisible();
    await page.getByLabel("Password").fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByText("No captures yet")).toBeVisible();
  });
});

test("a failed build explains itself, can be retried, and older attempts step back", async ({ page }) => {
  const { dish } = await restaurant(page), { id } = await session(page, dish, "colmap-surface-v2");
  await begin(page, id);
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, [1, 2, 3, 4]));
  await accepted(page, 4);
  await call(page, "PATCH", `/capture-sessions/${id}`, { status: "incomplete" });
  await call(page, "POST", "/jobs", { sessionId: id });
  await page.goto("/studio/jobs");
  await expect(page.getByText("The photos don't overlap enough to connect them.")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Take more photos in smaller steps")).toBeVisible();
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("Attempt 2")).toBeVisible();
  await expect(page.getByText("A newer attempt replaced this one.")).toBeVisible();
  await expect(page.getByText("Take more photos in smaller steps")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("button", { name: "Try again" })).toHaveCount(1);
  await page.getByText(/^Finished/).click();
  await expect(page.getByText("Nothing here right now.")).toBeVisible();
  await page.getByRole("link", { name: "Build diagnostics" }).click();
  await expect(page.getByRole("table").getByRole("row", { name: /Textured surface v2/ }).getByRole("cell").first()).toHaveText("2");
  await expect(page.getByText("insufficient_linked_views")).toBeVisible();
  expect(await accessibilityIssues(page)).toEqual([]);
  await page.getByRole("link", { name: /House Pie/ }).first().click();
  await expect(page.getByRole("heading", { name: "Attempts with these photos" })).toBeVisible();
  await expect(page.getByText("The server didn't measure what is not listed here.")).toBeVisible();
});

test("a build can be cancelled, and versions can be compared and decided", async ({ page }) => {
  test.setTimeout(90_000);
  const { dish } = await restaurant(page);
  await page.goto("/studio");
  const build = async (seeds: number[]) => {
    const { id } = await session(page, dish);
    for (const picture of await pictures(page, seeds)) expect((await page.request.post(`${API}/capture-sessions/${id}/frames`, { headers: { origin: new URL(page.url()).origin }, multipart: { image: picture } })).ok()).toBe(true);
    await call(page, "PATCH", `/capture-sessions/${id}`, { status: "incomplete" });
    return id;
  };
  // Builds run one at a time, so the last one is still waiting when it is cancelled.
  const captures = [await build([10, 11, 12, 13]), await build([20, 21, 22, 23]), await build([30, 31, 32, 33])];
  for (const sessionId of captures) await call(page, "POST", "/jobs", { sessionId });
  await page.goto("/studio/jobs");
  await page.getByRole("button", { name: "Cancel" }).first().click();
  await expect(page.getByRole("dialog")).toContainText("You can build again from the same photos.");
  await page.getByRole("button", { name: "Cancel build" }).click();
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();

  await expect.poll(async () => (await call<unknown[]>(page, "GET", "/models")).length, { timeout: 40_000 }).toBe(2);
  await page.goto(`/studio/models/compare/${dish}`);
  await expect(page.locator(".viewer[data-phase=ready]")).toHaveCount(2, { timeout: 30_000 });
  await expect(page.getByRole("table")).toContainText("Food outline hull");
  await expect(page.getByText("They don't say which version is closer to the real dish")).toBeVisible();
  await page.getByRole("button", { name: "Top" }).click();
  expect(await accessibilityIssues(page)).toEqual([]);
  await approve(page, "Approve: Version 2");
  await expect(page.getByText("On the menu").first()).toBeVisible();
  await page.getByRole("button", { name: "Reject: Version 1" }).click();
  await page.getByRole("dialog").getByText("Missing geometry", { exact: true }).click();
  await page.getByLabel("Review note").fill("Back is missing");
  await page.getByRole("dialog").getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Review note: Missing geometry. Back is missing")).toBeVisible();
});

test("a cancelled build starts again from the same photos, and deleting a capture deletes its model", async ({ page }) => {
  test.setTimeout(90_000);
  const { dish, slug } = await restaurant(page), { id } = await session(page, dish);
  await begin(page, id);
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, [1, 2, 3, 4]));
  await accepted(page, 4);
  await page.getByRole("button", { name: "Finish" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Finish" }).click();
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await expect(page.getByRole("heading", { name: "Building the model" })).toBeVisible();
  const [job] = await call<{ id: string }[]>(page, "GET", "/jobs");
  await call(page, "POST", `/jobs/${job!.id}/cancel`);
  await expect(page.getByRole("heading", { name: "Processing was cancelled" })).toBeVisible();
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await page.getByRole("link", { name: "Review model" }).click({ timeout: 40_000 });
  await call(page, "PUT", `/dishes/${dish}/publication`, { published: true });
  await call(page, "PUT", "/publication", { published: true });
  type Menu = { dishes: { model: { assets: { glbUrl: string } } | null }[] };
  // The menu is public and the model is waiting for review: no guest may see it, or fetch its file by address.
  const [waiting] = await call<{ assets: { glbUrl: string } }[]>(page, "GET", "/models"), guestStatus = async () => (await fetch(new URL(waiting!.assets.glbUrl, page.url()))).status;
  expect((await call<Menu>(page, "GET", `/public/menus/${slug}`)).dishes[0]!.model).toBeNull();
  expect([401, 404]).toContain(await guestStatus());
  // Opening the review saves a picture of the model, on a painted backdrop. Guests get it with the model, not before.
  type Drawn = { assets: { posterUrl: string | null } };
  await expect.poll(async () => (await call<Drawn[]>(page, "GET", "/models"))[0]!.assets.posterUrl).toMatch(/\/images\/[0-9a-f]{32}$/);
  const poster = new URL((await call<Drawn[]>(page, "GET", "/models"))[0]!.assets.posterUrl!, page.url()).href, posterStatus = async () => (await fetch(poster)).status;
  expect(await posterStatus()).toBe(404);
  const corner = await page.evaluate(async (url) => { const image = await createImageBitmap(await (await fetch(url)).blob()), canvas = new OffscreenCanvas(image.width, image.height), pen = canvas.getContext("2d")!; pen.drawImage(image, 0, 0); return { size: [image.width, image.height], pixel: [...pen.getImageData(4, 4, 1, 1).data.slice(0, 3)] }; }, poster);
  expect(corner.size).toEqual([800, 800]);
  expect(Math.max(...corner.pixel), "the backdrop is painted, not black").toBeGreaterThan(24);
  await approve(page);
  await expect(page.getByText("On the menu").first()).toBeVisible();
  expect(await guestStatus()).toBe(200);
  expect(await posterStatus()).toBe(200);
  const file = (await call<Menu>(page, "GET", `/public/menus/${slug}`)).dishes[0]!.model!.assets.glbUrl;
  expect((await page.request.get(file)).status()).toBe(200);

  await page.goto("/studio/capture");
  const remove = page.getByRole("button", { name: "Delete capture of House Pie" }), confirm = page.getByRole("dialog").getByRole("button", { name: "Delete" });
  await remove.click();
  await expect(page.getByRole("dialog")).toContainText("Guests will no longer see this dish in 3D.");
  // A guest is still downloading the model. The delete must work at once all the same.
  const { hostname, port } = new URL(page.url()), guest = connect(Number(port), hostname);
  await new Promise<void>((begun, failed) => { guest.once("error", failed).once("data", () => { guest.pause(); begun(); }); guest.write(`GET ${new URL(file, page.url()).pathname} HTTP/1.1\r\nHost: ${hostname}:${port}\r\n\r\n`); });
  await confirm.click();
  await expect(page.getByText("No captures yet")).toBeVisible();
  guest.destroy();
  expect((await call<Menu>(page, "GET", `/public/menus/${slug}`)).dishes[0]!.model).toBeNull();
  expect((await page.request.get(file)).status()).toBe(404);
  expect(await call(page, "GET", "/jobs")).toEqual([]);
});

test("plate orbit needs all 24 photos and says which round is next", async ({ page }) => {
  const { dish } = await restaurant(page), { id } = await session(page, dish, "plate-orbit-v1");
  await begin(page, id);
  await expect(page.getByText("First round, photo 1 of 12")).toBeVisible();
  await expect(page.getByText("Start here: 6 o'clock")).toBeVisible();
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, Array.from({ length: 12 }, (_, i) => i + 1)));
  await expect(page.getByText("Second round, photo 1 of 12")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("Start here: 6 o'clock")).toBeVisible();
  await expect(page.getByRole("button", { name: "Finish" })).toBeDisabled();
});

for (const [width, height] of VIEWPORTS) test(`real capture fits and is accessible at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height });
  const { dish } = await restaurant(page), { id } = await session(page, dish);
  await page.goto(`/capture/${id}`);
  await expect(page.getByRole("heading", { name: "Get the dish ready" })).toBeVisible();
  expect(await accessibilityIssues(page)).toEqual([]);
  await begin(page, id);
  await page.getByTestId("frame-input").setInputFiles(await pictures(page, [1, 2]));
  await accepted(page, 2);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expect(await accessibilityIssues(page)).toEqual([]);
  const shutter = (await page.getByRole("button", { name: "Take photo" }).boundingBox())!;
  expect(shutter.y + shutter.height, "shutter is on the first screen").toBeLessThanOrEqual(height);
});

test("the phone check works before anything is published, and never uploads the test photo", async ({ page }) => {
  const sent = uploads(page), writes: string[] = [];
  page.on("request", (request) => { if (request.method() !== "GET") writes.push(request.url()); });
  await page.goto("/device-check");
  await expect(page.getByText("No published dish with a 3D model was found here")).toBeVisible();
  await expect(page.locator(".viewer[data-phase=ready]")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Open the camera" }).click();
  await page.getByRole("button", { name: "Take a test photo" }).click();
  await expect(page.getByRole("img", { name: "Test photo" })).toBeVisible();
  expect([...sent, ...writes]).toEqual([]);
  expect(await accessibilityIssues(page)).toEqual([]);
});

test("one restaurant can't read or change what belongs to another", async ({ page, browser, baseURL }) => {
  const { dish } = await restaurant(page), { id } = await session(page, dish);
  const [photo] = await pictures(page, [1]), origin = baseURL!;
  expect((await page.request.post(`${API}/capture-sessions/${id}/frames`, { headers: { origin }, multipart: { image: photo! } })).ok()).toBe(true);
  const frames = await call<{ url: string }[]>(page, "GET", `/capture-sessions/${id}/frames`);
  expect(frames).toHaveLength(1);
  const others = await browser.newContext({ baseURL: origin }), other = await others.newPage();
  const status = async (method: string, path: string) => (await other.request.fetch(path.startsWith("/product") ? path : API + path, { method, headers: { origin }, ...(method === "GET" ? {} : { data: {} }) })).status();
  for (const [method, path] of [["GET", `/dishes/${dish}`], ["GET", `/capture-sessions/${id}`], ["GET", frames[0]!.url]] as const) expect(await status(method, path), `signed out, ${path}`).toBe(401);
  await restaurant(other);
  for (const [method, path] of [["GET", `/dishes/${dish}`], ["DELETE", `/dishes/${dish}`], ["GET", `/capture-sessions/${id}`], ["GET", `/capture-sessions/${id}/frames`], ["DELETE", `/capture-sessions/${id}`], ["GET", frames[0]!.url]] as const) expect(await status(method, path), `${method} ${path}`).toBe(404);
  await others.close();
  expect(await call(page, "GET", `/capture-sessions/${id}`)).toMatchObject({ acceptedCount: 1 });
});

test.describe("account", () => {
test.use({ expectedErrors: /409 \(Conflict\)/ }); // One wrong password, on purpose.
test("cover, nutrition, storage and password on the real server", async ({ page, browser, baseURL }) => {
  const { email, slug, dish } = await restaurant(page);
  await page.goto("/studio/restaurant");
  await page.getByTestId("cover-input").setInputFiles("public/demo/images/pizza.webp");
  await expect(page.getByRole("radio", { name: "Cover photo 1" })).toBeChecked();
  await page.goto(`/studio/dishes/${dish}`);
  await page.getByLabel("Energy (kcal)").fill("640");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Changes saved").first()).toBeVisible();
  await call(page, "PUT", `/dishes/${dish}/publication`, { published: true });
  await call(page, "PUT", "/publication", { published: true });
  await page.goto(`/m/${slug}`);
  await expect.poll(() => page.locator(".guest-hero img").evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
  await page.goto(`/m/${slug}/${dish}`);
  await expect(page.locator(".nutrition")).toHaveText("Energy640 kcal");

  const second = await browser.newContext({ baseURL: baseURL! }), tablet = await second.newPage(), signIn = (on: Page, password: string) => on.request.post(`${API}/account/sign-in`, { headers: { origin: baseURL! }, data: { email, password } });
  expect((await signIn(tablet, PASSWORD)).ok()).toBe(true);
  await page.goto("/studio/settings");
  await expect(page.getByRole("progressbar", { name: /MB used/ })).toBeVisible();
  expect(await accessibilityIssues(page)).toEqual([]);
  await page.getByLabel("Current password").fill("not-the-password");
  await page.getByLabel("New password").fill("another-local-password");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("The current password is not right.")).toBeVisible();
  await page.getByLabel("Current password").fill(PASSWORD);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("Password changed.")).toBeVisible();
  expect((await tablet.request.get(`${API}/dishes`)).status()).toBe(401); // The other device is out, this one stays.
  expect((await page.request.get(`${API}/dishes`)).status()).toBe(200);
  expect((await signIn(tablet, "another-local-password")).ok()).toBe(true);
  await second.close();
});
});

test("the menu loads small pictures, and several dishes change in one request", async ({ page }) => {
  const { dish, slug } = await restaurant(page), [first] = await call<{ categoryId: string }[]>(page, "GET", "/dishes");
  const [photo] = await page.evaluate(() => { const canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!; canvas.width = 1600; canvas.height = 1200; for (let i = 0; i < 900; i++) { pen.fillStyle = `hsl(${(i * 47) % 360} 70% ${(i * 13) % 80 + 10}%)`; pen.fillRect((i * 197) % 1600, (i * 161) % 1200, 90, 80); } return [canvas.toDataURL("image/jpeg", 0.9).split(",")[1]!]; });
  const others = await Promise.all(["Soup", "Salad"].map((name) => call(page, "POST", "/dishes", { ...plain, name, priceMinor: 900, categoryId: first!.categoryId })));
  for (const id of [dish, ...others.map((other) => other.id)]) expect((await page.request.post(`${API}/dishes/${id}/images`, { headers: { origin: test.info().project.use.baseURL! }, multipart: { image: { name: "a.jpg", mimeType: "image/jpeg", buffer: Buffer.from(photo!, "base64") }, alt: "" } })).ok()).toBe(true);
  const sent: string[] = [];
  page.on("request", (request) => { if (/\/(dishes|publication)/.test(request.url()) && request.method() !== "GET") sent.push(`${request.method()} ${new URL(request.url()).pathname}`); });
  await page.goto("/studio/menu");
  await page.getByLabel("Select all").check();
  await page.getByRole("button", { name: "Show to guests" }).click();
  await expect(page.getByText("3 dishes are on the menu")).toBeVisible();
  expect(sent).toEqual([`PATCH ${API}/dishes`]);
  const drinks = await call(page, "POST", "/categories", { name: "Drinks" });
  await page.reload();
  for (const name of ["Soup", "Salad"]) await page.getByLabel(`Select ${name}`).check();
  await page.getByLabel("Move to category").selectOption({ label: "Drinks" });
  await expect(page.getByText("2 dishes changed")).toBeVisible();
  expect(sent).toEqual([`PATCH ${API}/dishes`, `PATCH ${API}/dishes`]);
  expect((await call<{ name: string; categoryId: string }[]>(page, "GET", "/dishes")).filter((item) => item.categoryId === drinks.id).map((item) => item.name).toSorted()).toEqual(["Salad", "Soup"]);
  await call(page, "PUT", "/publication", { published: true });

  const loaded: { width: string | null; bytes: number }[] = [];
  page.on("response", async (response) => { const url = new URL(response.url()); if (url.pathname.includes("/images/")) loaded.push({ width: url.searchParams.get("w"), bytes: Number(response.headers()["content-length"]) }); });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`/m/${slug}`);
  await expect.poll(() => page.locator(".dish img").evaluateAll((all) => all.filter((image) => (image as HTMLImageElement).naturalWidth > 0).length)).toBe(3);
  expect(loaded.map(({ width }) => width)).toEqual(["400", "400", "400"]);
  const full = (await page.request.get((await call<{ images: { url: string }[] }>(page, "GET", `/dishes/${dish}`)).images[0]!.url)).headers()["content-length"];
  expect(Math.max(...loaded.map(({ bytes }) => bytes))).toBeLessThan(Number(full) / 4);
  console.log(`card picture ${loaded[0]!.bytes} bytes, full picture ${full} bytes`);
});

/** A camera that pans over a table while the person walks, and shows one still picture while they stand. */
const scene = (page: Page) => page.addInitScript(() => {
  const canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!, table = document.createElement("canvas"), draw = table.getContext("2d")!, state = { moving: true };
  Object.assign(canvas, { width: 1600, height: 1200 }); Object.assign(table, { width: 6400, height: 1200 });
  for (let i = 0; i < 5000; i++) { draw.fillStyle = `hsl(${(i * 47) % 360} 70% ${(i * 13) % 80 + 10}%)`; draw.fillRect((i * 1973) % 6400, (i * 587) % 1200, 20 + (i * 7) % 60, 20 + (i * 11) % 60); }
  let x = 0;
  setInterval(() => { if (state.moving) x = (x + 16) % 4800; pen.drawImage(table, -x, 0); }, 100);
  Object.assign(window, { scene: state });
  navigator.mediaDevices.getUserMedia = async () => canvas.captureStream(10);
});
const stand = (page: Page, moving: boolean) => page.evaluate((next) => { (window as unknown as { scene: { moving: boolean } }).scene.moving = next; }, moving);
async function walkUp(page: Page) {
  await scene(page);
  const { dish } = await restaurant(page), { id } = await session(page, dish, "colmap-surface-v1");
  await page.goto(`/capture/${id}`);
  await expect(page.getByText("Walk all the way around the dish once, slowly and evenly, in about 5 seconds.")).toBeVisible();
  await expect(page.getByText("the camera takes about 2 photos a second until you pause or finish")).toBeVisible();
  await page.getByLabel("I agree to save my photos of this dish").check();
  await page.getByRole("button", { name: "Start capture" }).click();
  await cameraLive(page);
  return id;
}
const taken = async (page: Page) => parseInt(await page.getByTestId("walk-count").innerText(), 10);

test.describe("direct capture", () => {
  /** The test server's short walk of ten photos stands in for the real one of ninety. */
  const shortWalk = (page: Page) => page.route("**/product/v1/engines", async (route) => { const answer = await route.fetch(), list = (await answer.json()) as { id: string; availability: { available: boolean } }[]; for (const item of list) if (item.id === "outline-hull-v2") item.availability.available = false; await route.fulfill({ response: answer, json: list }); });

  test("one address, one tap, and the walk leads to the model", async ({ page, context }) => {
    test.setTimeout(90_000);
    const made: string[] = [];
    page.on("request", (request) => { if (request.method() !== "GET") made.push(new URL(request.url()).pathname); });
    await scene(page);
    await shortWalk(page);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await expect(page).toHaveURL(/\/start$/);
    const agree = page.getByRole("button", { name: "Agree and start" });
    await expect(agree).toBeVisible();
    await expect(page.getByText("the camera takes about 2 photos a second until you pause or finish")).toBeVisible();
    await expect(page.locator("body")).not.toContainText(/engine|outline hull|password|sign in|restaurant|price/i);
    expect(made, "nothing is made before the person agrees").toEqual([]);
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    expect(await accessibilityIssues(page)).toEqual([]);
    await agree.click();
    await expect(page).toHaveURL(/\/start\/\w+$/);
    await cameraLive(page);
    const address = page.url();
    expect(made.filter((path) => path.endsWith("/frames"))).toEqual([]);
    await page.getByRole("button", { name: "Start walking" }).click();
    await expect.poll(() => taken(page)).toBeGreaterThanOrEqual(3);
    await page.getByRole("button", { name: "Pause" }).click();

    // The sign-in ended and the page was closed: the same browser finds its capture again.
    await context.clearCookies();
    await page.goto("/start");
    await page.getByRole("link", { name: /Continue this capture/ }).click();
    await expect(page).toHaveURL(address);
    await page.getByRole("button", { name: /Agree and start|Resume/ }).click();
    await page.getByRole("button", { name: "Go on" }).click();
    await expect(page.getByRole("heading", { name: "Your 3D model" })).toBeVisible({ timeout: 40_000 }); // Built without another tap.
    await viewerReady(page);
    await expect(page.locator("body")).not.toContainText(/outline hull|password|sign in|restaurant|price/i);
    await expect(page.locator('a[href*="/studio"]')).toHaveCount(0);
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    expect(await accessibilityIssues(page)).toEqual([]);
    expect(made.filter((path) => path.endsWith("/account/sign-up"))).toHaveLength(1);

    await page.getByRole("button", { name: "New capture" }).click();
    await expect(page.getByRole("button", { name: "Agree and start" })).toBeVisible(); // Asked again for new photos.
    await page.getByRole("button", { name: "Exit capture" }).click();
    await page.getByRole("button", { name: /^Delete the capture of/ }).click();
    await page.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Earlier captures" })).toHaveCount(0);
  });
  test("a person who is signed in keeps their account", async ({ page }) => {
    await scene(page);
    await shortWalk(page);
    const { email } = await restaurant(page);
    await page.goto("/start");
    await page.getByRole("button", { name: "Agree and start" }).click();
    await cameraLive(page);
    expect((await call<{ email: string }>(page, "GET", "/account")).email).toBe(email);
    expect(await page.evaluate(() => localStorage.getItem("menuar.direct"))).toBeNull();
  });
  test("without the right engine it says so and starts nothing else", async ({ page }) => {
    await page.route("**/product/v1/engines", async (route) => { const answer = await route.fetch(); await route.fulfill({ response: answer, json: ((await answer.json()) as { availability: object }[]).map((item) => ({ ...item, availability: { available: false } })) }); });
    await page.goto("/start");
    await page.getByRole("button", { name: "Agree and start" }).click();
    await expect(page.getByText("Capture isn't available on this server right now.")).toBeVisible();
    expect(await call<unknown[]>(page, "GET", "/capture-sessions")).toEqual([]);
  });
});

test.describe("a slow walk around the dish", () => {
  test("photos start with a press, stop with a press, and the capture closes by itself", async ({ page }) => {
    const sent = uploads(page), id = await walkUp(page), say = page.locator(".say");
    await page.waitForTimeout(1500);
    expect(sent, "nothing is taken before the press").toEqual([]);
    expect(await accessibilityIssues(page)).toEqual([]);
    await page.getByRole("button", { name: "Start walking" }).click();
    await expect.poll(() => taken(page)).toBeGreaterThanOrEqual(2);
    await stand(page, false);
    await expect(say).toHaveText("Keep walking");
    await expect(page.getByRole("button", { name: "Finish" })).toBeDisabled();
    await page.getByRole("button", { name: "Pause" }).click();
    await expect(say).toHaveText("Paused. No photos are taken");
    await page.waitForTimeout(600); // One photo may still have been on its way.
    const before = sent.length;
    await page.waitForTimeout(1500);
    expect(sent.length, "nothing is taken while paused").toBe(before);
    expect(await accessibilityIssues(page)).toEqual([]);
    await stand(page, true);
    await page.getByRole("button", { name: "Go on" }).click();
    await expect(page.getByRole("heading", { name: "Ready to build" })).toBeVisible({ timeout: 15_000 });
    const now = await call<{ acceptedCount: number; status: string; readyToBuild: boolean }>(page, "GET", `/capture-sessions/${id}`);
    expect(now).toMatchObject({ acceptedCount: 10, status: "incomplete", readyToBuild: true });
    const photos = await call<{ url: string }[]>(page, "GET", `/capture-sessions/${id}/frames`);
    expect(photos).toHaveLength(10);
    expect(await page.evaluate(async (url) => { const picture = await createImageBitmap(await (await fetch(url)).blob()); return [picture.width, picture.height]; }, photos[0]!.url)).toEqual([1280, 960]); // The camera gives 1600.
  });
  test("a slow connection means fewer photos, one at a time", async ({ page }) => {
    await walkUp(page);
    let open = 0, most = 0, total = 0;
    await page.route("**/frames", async (route) => { total++; most = Math.max(most, ++open); await new Promise((done) => setTimeout(done, 1700)); await route.continue(); open--; });
    await page.getByRole("button", { name: "Start walking" }).click();
    await expect(page.locator(".say")).toHaveText("Saving takes long. Walk more slowly");
    await page.waitForTimeout(5000);
    expect(most).toBe(1);
    expect(total, "skipped, not queued").toBeLessThanOrEqual(5);
    await page.getByRole("button", { name: "Pause" }).click();
    await page.waitForTimeout(2500);
    expect(total, "nothing was waiting in line").toBeLessThanOrEqual(5);
  });
  test.describe("when an answer is lost", () => {
    test.use({ expectedErrors: /ERR_FAILED|ERR_INTERNET_DISCONNECTED|WebSocket/ });
    test("a lost answer stops the walk, and the photo is saved once", async ({ page }) => {
      const id = await walkUp(page);
      let lose = true;
      await page.route("**/frames", async (route) => { if (!lose) return route.continue(); lose = false; await route.fetch(); await route.abort(); });
      await page.getByRole("button", { name: "Start walking" }).click();
      await expect(page.getByRole("alert").getByText("The photo wasn't saved")).toBeVisible();
      await page.waitForTimeout(1200);
      await page.getByRole("button", { name: "Send again" }).click();
      await expect(page.getByTestId("walk-count")).toHaveText("1 photo");
      expect(await call(page, "GET", `/capture-sessions/${id}`)).toMatchObject({ acceptedCount: 1, rejectedCount: 0 });
      await page.getByRole("button", { name: "Go on" }).click();
      await expect.poll(() => taken(page)).toBeGreaterThan(1);
    });
    test("losing the network pauses the walk, and it never goes on by itself", async ({ page, context }) => {
      await walkUp(page);
      await page.getByRole("button", { name: "Start walking" }).click();
      await expect.poll(() => taken(page)).toBeGreaterThan(0);
      await context.setOffline(true);
      await expect(page.getByRole("alert").getByText("Connection interrupted")).toBeVisible();
      await context.setOffline(false);
      await expect(page.getByText("Connection interrupted")).toHaveCount(0);
      const drop = page.getByRole("button", { name: "Drop this photo" }); // Only if a photo was on its way.
      if (await drop.isVisible()) await drop.click();
      await expect(page.locator(".say")).toHaveText("Paused. No photos are taken");
      const sent = uploads(page);
      await page.waitForTimeout(1500);
      expect(sent).toEqual([]);
    });
  });
  for (const [width, height] of [[360, 740], [390, 844], [430, 932]] as const) test(`start and finish are on the first screen at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await walkUp(page);
    const start = (await page.getByRole("button", { name: "Start walking" }).boundingBox())!;
    expect(start.y + start.height).toBeLessThanOrEqual(height);
    expect(await overflow(page)).toBeLessThanOrEqual(0);
  });
});

test.describe("real size", () => {
  const WALK = "colmap-surface-v1";
  test("the printed card has the right marker and the right size on paper", async ({ page }, info) => {
    await restaurant(page);
    await page.goto(`/studio/size-card?engine=${WALK}`);
    await expect(page.getByRole("img", { name: "Print preview of four size cards" })).toBeVisible();
    expect(await accessibilityIssues(page)).toEqual([]);
    const file = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download PDF" }).click();
    const path = info.outputPath("card.pdf"), repo = resolve(process.cwd(), "../.."), python = [".venv/Scripts/python.exe", ".venv/bin/python"].map((name) => resolve(repo, name)).find(existsSync)!;
    await (await file).saveAs(path);
    const { paper, markers } = JSON.parse(execFileSync(python, ["-I", resolve(repo, "tests/product_ui/server/read_card.py"), path], { encoding: "utf8" })) as { paper: number; markers: { id: number; mm: number }[] };
    expect(paper).toBeCloseTo(210, 0);
    expect(markers.map((marker) => marker.id)).toEqual([0, 0, 0, 0]);
    for (const { mm } of markers) expect(Math.abs(mm - 50)).toBeLessThan(0.2);
  });
  test("a size stays an estimate until a ruler confirms it, and only then guests see it", async ({ page, browser, baseURL }) => {
    test.setTimeout(90_000);
    const { dish, slug } = await restaurant(page);
    await page.goto("/studio/capture");
    await page.getByRole("button", { name: "New capture" }).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("radio", { name: "House Pie" }).check();
    await expect(dialog.getByText("A printed size card lies beside the plate"), "only for engines that read one").toHaveCount(0);
    await dialog.getByRole("radio", { name: /One slow walk, about 10 photos/ }).check();
    await dialog.getByLabel("A printed size card lies beside the plate").check();
    await expect(dialog.getByRole("button", { name: "Start capture" })).toBeDisabled();
    await dialog.getByLabel("Side of the black square, in mm").fill("5");
    await expect(dialog.getByText("It must be between 40 and 60 mm.")).toBeVisible();
    await dialog.getByLabel("Side of the black square, in mm").fill("49,5");
    expect(await accessibilityIssues(page)).toEqual([]);
    await dialog.getByRole("button", { name: "Start capture" }).click();
    await expect(page.getByText("Lay the size card flat beside the plate, in full view, and don't move it.")).toBeVisible();
    const id = page.url().split("/").at(-1)!;
    expect(await call(page, "GET", `/capture-sessions/${id}`)).toMatchObject({ sizeCardMm: 49.5 });

    for (const picture of await pictures(page, [40, 41, 42, 43, 44, 45, 46])) expect((await page.request.post(`${API}/capture-sessions/${id}/frames`, { headers: { origin: baseURL! }, multipart: { image: picture } })).ok()).toBe(true);
    await call(page, "PATCH", `/capture-sessions/${id}`, { status: "incomplete" });
    await call(page, "POST", "/jobs", { sessionId: id });
    let model = "";
    await expect.poll(async () => { model = (await call<{ id: string }[]>(page, "GET", "/models"))[0]?.id ?? ""; return model; }, { timeout: 40_000 }).not.toBe("");
    await page.goto(`/studio/models/${model}`);
    await expect(page.getByText("About 24.8 × 22.8 × 5.0 cm, read from the size card in the photos.")).toBeVisible();
    await viewerReady(page);
    await approve(page);
    await call(page, "PUT", `/dishes/${dish}/publication`, { published: true });
    await call(page, "PUT", "/publication", { published: true });
    const guest = await (await browser.newContext({ baseURL: baseURL! })).newPage();
    await guest.goto(`/m/${slug}/${dish}`);
    await expect(guest.getByText("This dish hasn't been measured."), "an estimate is not shown to guests").toBeVisible();
    await expect(guest.locator("body")).not.toContainText("24.8");

    const ruler = page.getByLabel("Longest side of the food, in cm");
    await ruler.fill("tall");
    await page.getByRole("button", { name: "Check the size" }).click();
    await expect(page.getByText("Enter a length from 1 to 100 cm, like 24.5")).toBeVisible();
    await ruler.fill("30");
    await page.getByRole("button", { name: "Check the size" }).click();
    await expect(page.getByRole("alert")).toContainText("the ruler says 30.0 cm and the size card says 24.8 cm");
    expect(await accessibilityIssues(page)).toEqual([]);
    await ruler.fill("24.5");
    await page.getByRole("button", { name: "Check the size" }).click();
    await expect(page.getByText("The ruler and the size card agree. The size is verified")).toBeVisible();
    await expect(page.getByText(/24\.8 × 22\.8 × 5\.0 cm\. Printed 49\.5 mm card, length checked with a ruler\./)).toBeVisible();
    await expect(ruler).toHaveCount(0);
    await guest.reload();
    await expect(guest.getByText(/True size/)).toBeVisible();
    await viewerReady(guest);
    expect(await guest.locator("model-viewer").evaluate((viewer: HTMLElement & { src: string }) => viewer.src.split("/").at(-1))).toBe(`${model}-m.glb`);
    await guest.context().close();
  });
});

test.describe("research", () => {
  const FILE = resolve("node_modules/.cache/e06/dashboard.json");
  /** Authored values in the file's format. They are no results. */
  const table = (low: number) => ({ mean: [low, low + .1, low + .2], clips: { "clip-a": [low - .05, low + .05, low + .15], "clip-b": [low + .05, low + .15, low + .25] } });
  const results = { format: "menuar.e06-dashboard.v1", pin: "0123456789abcdef", created: "2026-12-30T12:00:00+00:00", captures: [{ id: "abc123def456", photos: [{ id: "0", knowledge: "measured" }, { id: "1", knowledge: "unknown" }], nextPhotoApartDegMedian: { support: 41.6 } }], experiment: { name: "Authored test comparison", dataClass: "authored values", counts: [4, 6, 8], clips: 2, starts: 3, scores: { unseen: "Overlap in unseen frames", volume: "Overlap with a reference" }, ceiling: { "clip-a": .91, "clip-b": .93 }, methods: { even: { label: "Even walk", unseen: table(.5), volume: table(.4) }, chance: { label: "Random", unseen: table(.3), volume: table(.2) } }, limits: ["Only 2 clips."] } };

  test.describe("without a file", () => {
    test.use({ expectedErrors: /404/ });
    test("the page says so", async ({ page }) => {
      rmSync(FILE, { force: true });
      await restaurant(page);
      await page.goto("/studio/research");
      await expect(page.getByText("there is no results file yet")).toBeVisible();
      mkdirSync(resolve(FILE, ".."), { recursive: true });
      writeFileSync(FILE, JSON.stringify(results));
      await page.reload();
      await expect(page.getByRole("heading", { name: "Authored test comparison" })).toBeVisible();
      await expect(page.getByText("Only 2 clips.")).toBeVisible();
      const chart = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: "Even walk" }) });
      await expect(chart).toContainText("0.700 with 8 photos");
      await page.getByRole("group", { name: "Photos" }).getByText("4", { exact: true }).click();
      await expect(chart).toContainText("0.500 with 4 photos");
      await page.getByRole("group", { name: "Score" }).getByText("Volume").click();
      await page.getByLabel("Clip").selectOption("clip-b");
      await expect(chart).toContainText("0.450 with 4 photos");
      await expect(page.getByRole("row", { name: /abc123def456 2 1 42/ })).toBeVisible();
      expect(await accessibilityIssues(page)).toEqual([]);
      for (const [width, height] of VIEWPORTS) { await page.setViewportSize({ width, height }); expect(await overflow(page), `${width}px`).toBeLessThanOrEqual(0); }
    });
  });
  test("experimental advice is only a line of text", async ({ page }) => {
    const { dish } = await restaurant(page), { id } = await session(page, dish), sent = uploads(page), advice = (state: string, move: object | null) => ({ format: "menuar.e06-live.v1", experimental: true, state, reason: null, move });
    let next = advice("no_pose", null);
    await page.routeWebSocket(/guidance$/, (socket) => { const server = socket.connectToServer(); server.onMessage((message) => socket.send(JSON.stringify({ ...JSON.parse(String(message)), research: null, experimental: next }))); });
    await begin(page, id);
    await cameraLive(page);
    await expect(page.getByText("the measurement sheet couldn't be read")).toBeVisible();
    next = advice("advice", { side: "right", turnDeg: 43.2, height: "lower", riseDeg: 11.9, apartDeg: 44 });
    await page.getByRole("button", { name: "Take photo" }).click();
    await expect(page.getByText("For the next photo: about 45 degrees to your right, 10 degrees lower.")).toBeVisible();
    await page.waitForTimeout(1_200);
    expect(sent, "advice takes no photo").toHaveLength(1);
    expect(await accessibilityIssues(page)).toEqual([]);
  });
});
