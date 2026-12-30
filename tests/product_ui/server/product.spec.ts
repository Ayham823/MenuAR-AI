import { accessibilityIssues, expect, overflow, test, viewerReady, VIEWPORTS, type Page } from "../../../frontend/product/testing/e2e";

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
  await expect(page.locator(".photos")).toBeVisible();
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
  await expect(dialog.getByRole("radio")).toHaveCount(3);
  await expect(dialog.getByRole("radio", { name: /Food outline hull/ })).toBeChecked();
  expect(await accessibilityIssues(page)).toEqual([]);
  await dialog.getByRole("button", { name: "Start capture" }).click();
  await expect(page.getByRole("heading", { name: "Get the dish ready" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start capture" })).toBeDisabled(); // No photo without consent.
  await page.getByLabel("I agree to save my photos of this dish").check();
  await page.getByRole("button", { name: "Start capture" }).click();
  await cameraLive(page);
  await expect(page.getByRole("button", { name: "Finish" })).toBeDisabled();
  for (let shot = 1; shot <= 4; shot++) { await page.getByRole("button", { name: "Take photo" }).click(); await accepted(page, shot); }
  await expect(page.getByRole("list", { name: "Photos from this visit" }).getByRole("listitem")).toHaveCount(4);
  await page.getByRole("button", { name: "Finish" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Finish" }).click();
  await expect(page.getByRole("heading", { name: "Ready to build" })).toBeVisible();
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await expect(page.getByRole("progressbar")).not.toHaveAttribute("aria-valuenow", /.*/); // The server reports no real progress.
  await page.getByRole("link", { name: "Review model" }).click({ timeout: 40_000 });
  await viewerReady(page);
  await expect(page.getByText("Reconstructed from photos")).toBeVisible();
  await expect(page.getByText("Not measured")).toBeVisible();
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("On the menu")).toBeVisible();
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
  await expect(say).toHaveText("Not used: same photo as before");
  await expect(page.getByText("2 not used")).toBeVisible();
  await page.getByRole("button", { name: /^Open photo\. Not used: same/ }).click();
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
    await page.getByRole("button", { name: "New capture" }).click();
    await page.getByRole("radio", { name: /House Pie/ }).check();
    await page.getByRole("button", { name: "Start capture" }).click();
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
  await expect(page.getByText("The server doesn't tell yet how many photos the engine could connect")).toBeVisible();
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
  await page.getByRole("button", { name: "Approve: Version 2" }).click();
  await expect(page.getByText("On the menu")).toBeVisible();
  await page.getByRole("button", { name: "Reject: Version 1" }).click();
  await page.getByLabel("Review note").fill("Back is missing");
  await page.getByRole("dialog").getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("Review note: Back is missing")).toBeVisible();

  await page.goto("/studio/restaurant");
  await expect(page.getByRole("heading", { name: "Branding" })).toBeVisible();
  await expect(page.getByText("Cover photo")).toHaveCount(0); // The server refuses one.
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
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("On the menu")).toBeVisible();
  await call(page, "PUT", `/dishes/${dish}/publication`, { published: true });
  await call(page, "PUT", "/publication", { published: true });
  type Menu = { dishes: { model: { assets: { glbUrl: string } } | null }[] };
  const file = (await call<Menu>(page, "GET", `/public/menus/${slug}`)).dishes[0]!.model!.assets.glbUrl;
  expect((await page.request.get(file)).status()).toBe(200);

  await page.goto("/studio/capture");
  const remove = page.getByRole("button", { name: "Delete capture of House Pie" }), confirm = page.getByRole("dialog").getByRole("button", { name: "Delete" });
  await remove.click();
  await expect(page.getByRole("dialog")).toContainText("Guests will no longer see this dish in 3D.");
  // Other tests may be building at this moment, and the server refuses to delete meanwhile.
  await expect(async () => { if (await confirm.isVisible()) await confirm.click(); await expect(page.getByText("No captures yet")).toBeVisible({ timeout: 700 }); }).toPass({ timeout: 40_000 });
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
