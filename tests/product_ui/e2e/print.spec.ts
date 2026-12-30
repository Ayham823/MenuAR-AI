import { readFile } from "node:fs/promises";
import { inflateSync } from "node:zlib";
import { DISH, expect, readQr, signIn, test, type Page } from "../../../frontend/product/testing/e2e";

const ready = (page: Page) => expect(page.getByText("Every code on this page was read back correctly")).toBeVisible({ timeout: 30_000 });
async function save(page: Page, button: string) {
  const waiting = page.waitForEvent("download", { timeout: 40_000 });
  await page.getByRole("button", { name: button, exact: true }).click();
  const file = await waiting;
  return { name: file.suggestedFilename(), data: await readFile((await file.path())!) };
}

test("the saved table tent carries the menu address on both sides", async ({ page, baseURL }) => {
  await signIn(page, "/studio/print");
  await ready(page);
  const address = `${baseURL}/m/copper-fig`;
  for (const [button, type] of [["PNG", "image/png"], ["SVG", "image/svg+xml"]] as const) {
    const { name, data } = await save(page, button);
    expect(name).toBe(`copper-fig-tent.${button.toLowerCase()}`);
    expect(await readQr(page, data, type, [0, 0.5, 1, 0.5]), `${button}, front`).toBe(address);
    expect(await readQr(page, data, type, [0, 0, 1, 0.5]), `${button}, back`).toBe(address);
  }
});

test("a dish has its own code, and a PDF holds one A4 page for every four cards", async ({ page, baseURL }) => {
  test.setTimeout(90_000);
  await signIn(page, `/studio/print?dish=${DISH.burger}`);
  await expect(page.getByLabel("The whole menu")).not.toBeChecked();
  await page.getByLabel("Layout").selectOption("code");
  await ready(page);
  expect(await readQr(page, (await save(page, "PNG")).data, "image/png")).toBe(`${baseURL}/m/copper-fig/${DISH.burger}`);

  await page.getByRole("button", { name: "Choose all dishes" }).click();
  await page.getByLabel("Layout").selectOption("cards");
  await expect(page.getByText("1 of 3")).toBeVisible();
  await ready(page);
  const { name, data } = await save(page, "Download PDF"), text = data.toString("latin1");
  expect(name).toBe("copper-fig-cards.pdf");
  expect(text.startsWith("%PDF-1.4")).toBe(true);
  expect(text.match(/\/MediaBox\[0 0 595\.28 841\.89\]/g)).toHaveLength(3);
  const image = /\/Width (\d+)\/Height (\d+).*?\/Length (\d+)>>\nstream\n/s.exec(text)!, [width, height, length] = image.slice(1).map(Number) as [number, number, number], from = image.index + image[0].length;
  expect(inflateSync(data.subarray(from, from + length)).length).toBe(width * height * 3); // 300 dots per inch, nothing missing.
  expect([width, height]).toEqual([2480, 3508]);
});

test("a code that is hard to scan can't be saved", async ({ page }) => {
  await signIn(page, "/studio/print");
  await ready(page);
  const pdf = page.getByRole("button", { name: "Download PDF" });
  await page.getByLabel("Code colour").fill("#d9a066");
  await expect(page.getByText(/It must be at least 6 to 1/)).toBeVisible();
  await expect(pdf).toBeDisabled();
  await page.getByLabel("Code colour").fill("#ffffff");
  await page.getByLabel("Background").fill("#000000");
  await expect(page.getByText("The code must be darker than its background.")).toBeVisible();
  await expect(pdf).toBeDisabled();
  await page.getByLabel("Code colour").fill("#14304a");
  await page.getByLabel("Background").fill("#fff4dd");
  await ready(page);
  await expect(pdf).toBeEnabled();
});

test("the page warns that a local address only works here", async ({ page }) => {
  await signIn(page, "/studio/print");
  await expect(page.getByText("This address only works on this computer.")).toBeVisible();
  await page.getByLabel("The whole menu").uncheck();
  await expect(page.getByText("Choose the menu or a dish to see the preview.")).toBeVisible();
});
