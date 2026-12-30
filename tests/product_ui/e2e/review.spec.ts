import { accessibilityIssues, approve, DISH, expect, id, signIn, test, viewerReady, type Page } from "../../../frontend/product/testing/e2e";

const PENDING = id(1030);
/** What the server's own check would have said about a model. */
const checked = (page: Page, model: string, verification: object) => page.evaluate(({ model, verification }) => {
  const key = "menuar.product.demo.v1", state = JSON.parse(localStorage.getItem(key)!);
  state.models.find((item: { id: string }) => item.id === model).verification = { reason: null, reasons: [], warnings: [], ...verification };
  localStorage.setItem(key, JSON.stringify(state));
}, { model, verification });

test("a model is approved only after every question", async ({ page }) => {
  await signIn(page, `/studio/models/${PENDING}`);
  await viewerReady(page);
  await expect(page.getByText("9 questions are still open.")).toBeVisible();
  await page.getByRole("group", { name: /Is it the food/ }).getByText("Looks right").click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: /^Approve version/ });
  await expect(dialog.getByText("Answer 8 questions first")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Yes, approve it" })).toBeDisabled();
  expect(await accessibilityIssues(page)).toEqual([]);
  await dialog.getByRole("group").first().getByText("Problem").click();
  await expect(dialog.getByRole("alert")).toContainText("You marked a problem: Background contamination");
  await expect(dialog.getByRole("button", { name: "Yes, approve it" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await page.reload(); // Answers belong to one visit.
  await approve(page);
  await expect(page.getByText("On the menu").first()).toBeVisible();
});

test("a rejection names the faults and says what to change", async ({ page }) => {
  await signIn(page, `/studio/models/${PENDING}`);
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "What is wrong with it?" }), reject = dialog.getByRole("button", { name: "Reject" });
  await expect(reject).toBeDisabled();
  await dialog.getByText("Missing food", { exact: true }).click();
  await dialog.getByText("Floating fragments", { exact: true }).click();
  await expect(dialog.getByText("Fill most of each photo with the food.")).toBeVisible();
  await reject.click();
  await expect(page.getByText("Missing food, Floating fragments.").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "For the next capture" })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Missing food, Floating fragments.").first()).toBeVisible();
  await page.getByRole("button", { name: "Capture again" }).click();
  await expect(page.getByRole("dialog", { name: "New capture" })).toBeVisible();
});

for (const [status, words, reason] of [["failed", "Automatic check failed", "background_only"], ["unverified", "Not verified", "not_checked"]] as const) test(`a model with an ${status} check can't be approved`, async ({ page }) => {
  await signIn(page, "/studio/models");
  await checked(page, PENDING, { status, reason, reasons: [reason] });
  await page.goto(`/studio/models/${PENDING}`);
  await expect(page.getByText(words).first()).toBeVisible();
  if (status === "failed") await expect(page.getByText("The model shows the table or cloth instead of the food.").first()).toBeVisible();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: /^Approve version/ });
  await expect(dialog.getByText("The server only lets you approve a model that passed its check.")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Yes, approve it" })).toBeDisabled();
});

test("the reviewer learns why a check could not decide, and what to look at", async ({ page }) => {
  await signIn(page, "/studio/models");
  await checked(page, PENDING, { status: "unverified", reason: "cameras_weakly_linked", reasons: ["cameras_weakly_linked"], warnings: ["photos_weakly_linked"] });
  await page.goto(`/studio/models/${PENDING}`);
  await expect(page.getByText(/The photos connect only weakly/).first()).toBeVisible();
  await checked(page, PENDING, { status: "failed", reason: "insufficient_view_coverage", reasons: ["insufficient_view_coverage"] });
  await viewerReady(page); // WebKit reports a model that is cut off by leaving the page.
  await page.reload();
  await expect(page.getByText(/A large side of the food is missing from the photos/).first()).toBeVisible();
  await checked(page, PENDING, { status: "passed", warnings: ["hollows_filled", "a_code_from_a_later_version"] });
  await viewerReady(page);
  await page.reload();
  await expect(page.getByText("Look at this before you decide:").first()).toBeVisible();
  await expect(page.getByText("A bite or a bowl may be filled in.").first()).toBeVisible();
  await expect(page.getByText("a_code_from_a_later_version")).toHaveCount(0);
  expect(await accessibilityIssues(page)).toEqual([]);
});

test("mesh, shape and texture can be inspected, and the colours come back", async ({ page }) => {
  await signIn(page, `/studio/models/${id(1026)}`);
  await viewerReady(page);
  const viewer = page.locator("model-viewer"), look = () => viewer.screenshot({ animations: "disabled" });
  await page.waitForTimeout(700);
  const colour = await look();
  for (const name of ["Shape", "Mesh", "Texture"]) {
    await page.getByRole("group", { name: "Surface" }).or(page.getByRole("radiogroup", { name: "Surface" })).getByText(name, { exact: true }).click();
    await expect.poll(async () => (await look()).equals(colour), { message: name }).toBe(false);
  }
  await expect(page.getByText("Nothing was checked.")).toBeVisible(); // A sample never claims a real check.
});

test("each photo keeps the angle it was matched with", async ({ page }) => {
  await signIn(page, `/studio/dishes/${DISH.burger}?tab=photos`);
  await page.getByTestId("photo-input").setInputFiles("public/demo/images/pizza.webp");
  await expect(page.locator(".photo")).toHaveCount(2);
  await page.goto(`/studio/models/${id(1026)}`);
  await viewerReady(page);
  const theta = () => page.locator("model-viewer").evaluate((el) => (el as unknown as { getCameraOrbit(): { theta: number } }).getCameraOrbit().theta);
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await expect.poll(theta).toBeCloseTo(Math.PI, 1);
  await page.getByRole("button", { name: "Photo 2" }).click();
  await page.getByRole("button", { name: "Front", exact: true }).click();
  await expect.poll(async () => Math.abs(Math.sin(await theta()))).toBeLessThan(0.05);
  await page.getByRole("button", { name: "Photo 1" }).click();
  await expect.poll(async () => Math.cos(await theta())).toBeLessThan(-0.99);
});
