import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { test } from "node:test";

import { startWorkspaceFixture } from "./workspace-fixture.mjs";

test("Research & AI clears authored results when retention or the research grant ends", async () => {
  const fixture = await startWorkspaceFixture("p03");
  try {
    const page = await fixture.browser.newPage({
      baseURL: fixture.origin, viewport: {width: 1440, height: 1100},
    });
    page.setDefaultTimeout(8000);
    await page.goto(fixture.studyPath);
    await page.getByText("Validated reconstruction revisions and source images loaded.").waitFor();
    await page.getByRole("heading", {name: "Before · Revision 2"}).waitFor();
    await page.getByRole("heading", {name: "After · Revision 5"}).waitFor();
    const originals = page.locator("#p03-originals img");
    assert.equal(await originals.count(), 5);
    await page.waitForFunction(() => [...document.querySelectorAll("#p03-originals img")]
      .every((img) => img.complete && img.naturalWidth === 320));
    assert.ok(await page.locator("#p03-candidates li").count() > 0);
    const points = async (side) => Number((await page.locator("#p03-" + side + "-metrics").textContent())
      .match(/^(\d+) inferred points/)[1]);
    const latestCount = await points("after");
    assert.ok(latestCount > await points("before"));
    assert.match(await page.locator("#p03-after-metrics").textContent(), /\d+\.\d{2} px median reprojection error/);
    const revisions = page.getByLabel("Accepted revision to compare with the initial pair");
    const attempts = page.locator("#p03-attempts");
    assert.deepEqual(await revisions.locator("option").allTextContents(),
      ["Revision 2", "Revision 3", "Revision 4", "Revision 5"]);
    await revisions.selectOption("3");
    await page.getByText("Showing revision 3.", { exact: true }).waitFor();
    await page.getByRole("heading", {name: "After · Revision 3"}).waitFor();
    assert.ok(await points("after") < latestCount);
    await attempts.getByText("Image 3 · Registered in this revision", {exact: true}).waitFor();
    await attempts.getByText("Image 4 · Not included in this revision", {exact: true}).waitFor();
    const study = fixture.studyPath.split("/").at(-1);
    const thirdRevision = "**/api/v1/workspace/research/spatial-studies/" + study + "/revisions/3";
    const {promise: deferred, resolve: release} = Promise.withResolvers();
    await page.route(thirdRevision, async (route) => {
      await deferred;
      await route.continue();
    });
    await revisions.selectOption("2");
    await page.getByText("Showing revision 2.", {exact: true}).waitFor();
    const arrived = page.waitForRequest((request) => request.url().endsWith("/revisions/3"));
    const completed = page.waitForResponse((response) => response.url().endsWith("/revisions/3"));
    try {
      await revisions.selectOption("3");
      await arrived;
      await revisions.selectOption("5");
      await page.getByText("Showing revision 5.", {exact: true}).waitFor();
    } finally {
      release();
    }
    await completed;
    await page.unrouteAll({behavior: "wait"});
    await page.getByRole("heading", {name: "After · Revision 5"}).waitFor();
    await attempts.getByText("Image 5 · Registered in this revision", {exact: true}).waitFor();
    assert.equal(await points("after"), latestCount);
    const after = page.locator("#p03-after");
    const pixels = await after.evaluate((canvas) => canvas.toDataURL());
    await page.getByRole("button", {name: "Rotate both clouds"}).click();
    assert.notEqual(await after.evaluate((canvas) => canvas.toDataURL()), pixels);
    const snapshot = () => after.evaluate((canvas) => canvas.toDataURL());
    const legend = page.locator("#p03-legend");
    assert.match(await legend.textContent(), /newest view/);
    assert.match(await page.locator("#p03-after-metrics").textContent(),
      /point extent \d\.\d{2} : \d\.\d{2} : \d\.\d{2} \(relative, physical scale unknown\)/);
    let frame = await snapshot();
    await page.getByLabel("Colour points by").selectOption("error");
    assert.match(await legend.textContent(), /reprojection error/i);
    await page.getByLabel("Colour points by").selectOption("views");
    assert.match(await legend.textContent(), /Supporting views/);
    for (const step of [
      () => page.getByLabel("Cameras").uncheck(),
      () => page.getByLabel("Point extent box").uncheck(),
      () => page.getByRole("button", {name: "Zoom in"}).click(),
      async () => { await after.focus(); await page.keyboard.press("ArrowUp"); },
      async () => {
        const box = await after.boundingBox();
        await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
        await page.mouse.down();
        await page.mouse.move(box.x + box.width / 2 + 60, box.y + box.height / 2 + 20);
        await page.mouse.up();
      },
    ]) {
      await step();
      const next = await snapshot();
      assert.notEqual(next, frame);
      frame = next;
    }
    await page.getByRole("button", {name: "Reset view"}).click();
    assert.notEqual(await snapshot(), frame);
    if (process.env.MENUAR_SCREENSHOTS) {
      await mkdir(process.env.MENUAR_SCREENSHOTS, {recursive: true});
      await page.screenshot({path: resolve(process.env.MENUAR_SCREENSHOTS, "p03-authored-workspace.png"),
        fullPage: true});
    }
    async function expectCleared(route, status) {
      await page.route(route, (intercept) => intercept.fulfill({status}));
      await page.evaluate(() => window.dispatchEvent(new Event("focus")));
      await page.getByText("The spatial study is unavailable in this workspace.").waitFor();
      assert.equal(await after.isVisible(), false);
      assert.equal(await originals.count(), 0);
      await page.unroute(route);
    }

    await expectCleared("**/api/v1/workspace/research/spatial-studies/" + study, 404);
    await page.reload();
    await page.getByText("Validated reconstruction revisions and source images loaded.").waitFor();
    await expectCleared("**/api/v1/workspace/research/context", 409);
  } finally {
    await fixture.stop();
  }
});
