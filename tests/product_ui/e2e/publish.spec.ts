import { readFile } from "node:fs/promises";
import { expect, id, signIn, test } from "../../../frontend/product/testing/e2e";

test("the downloaded QR files open as pictures", async ({ page }) => {
  await signIn(page, "/studio/publish");
  await expect(page.getByText("This address only works on this computer.")).toBeVisible();
  for (const [button, type] of [["Download SVG", "image/svg+xml"], ["Download PNG", "image/png"]] as const) {
    const waiting = page.waitForEvent("download");
    await page.getByRole("button", { name: button }).click();
    const file = await waiting, data = await readFile((await file.path())!);
    expect(file.suggestedFilename()).toBe(`copper-fig-menu-qr.${type === "image/png" ? "png" : "svg"}`);
    const size = await page.evaluate(async (url) => { const image = new Image(); image.src = url; await image.decode(); return [image.naturalWidth, image.naturalHeight]; }, `data:${type};base64,${data.toString("base64")}`);
    expect(size).toEqual([1024, 1024]);
  }
});

test("a rejected version leaves the menu and keeps its note", async ({ page }) => {
  await signIn(page, `/studio/models/${id(1027)}`);
  await page.getByRole("button", { name: "Reject" }).click();
  const dialog = page.getByRole("dialog", { name: "What is wrong with it?" });
  await dialog.getByLabel("Review note").fill("The crust has a hole.");
  await dialog.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByText("The crust has a hole.")).toBeVisible();
  await page.goto(`/m/copper-fig/${id(259)}`);
  await expect(page.getByText("No 3D view for this dish yet.")).toBeVisible();
});

test("the studio preview shows the live menu", async ({ page }) => {
  await signIn(page, "/studio/preview");
  await expect(page.frameLocator("iframe").getByRole("heading", { level: 1, name: "Copper Fig Kitchen" })).toBeVisible();
});

test("a running job can be cancelled", async ({ page }) => {
  await signIn(page, "/studio/jobs");
  await page.evaluate((job) => { const key = "menuar.product.demo.v1", state = JSON.parse(localStorage.getItem(key)!); state.jobs.push({ ...state.jobs[0], id: job, status: "queued", modelId: null, error: null, progress: 0, finishedAt: null, createdAt: new Date().toISOString() }); localStorage.setItem(key, JSON.stringify(state)); localStorage.setItem("menuar.product.demo.options", JSON.stringify({ speed: 1, latencyMs: 0 })); }, id(9001));
  await page.reload();
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("button", { name: "Cancel build" }).click();
  await expect(page.getByText("Processing cancelled")).toBeVisible();
  await expect(page.getByText("Cancelled", { exact: true })).toBeVisible();
});

test("a started capture can be discarded and then only started over", async ({ page }) => {
  await signIn(page, "/studio/capture");
  const row = page.getByRole("listitem").filter({ hasText: "Double Stack Burger" }).filter({ has: page.getByRole("link", { name: "Resume" }) });
  await row.getByRole("button", { name: /Discard capture/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Discard" }).click();
  await expect(page.getByText("Capture discarded")).toBeVisible();
  await page.goto(`/capture/${id(773)}`);
  await expect(page.getByRole("heading", { name: "This capture was discarded" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Start over" })).toBeVisible();
});
