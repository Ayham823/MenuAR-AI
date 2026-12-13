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
    assert.ok(await points("after") > await points("before"));
    const after = page.locator("#p03-after");
    const pixels = await after.evaluate((canvas) => canvas.toDataURL());
    await page.getByRole("button", {name: "Rotate both clouds"}).click();
    assert.notEqual(await after.evaluate((canvas) => canvas.toDataURL()), pixels);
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

    const study = fixture.studyPath.split("/").at(-1);
    await expectCleared("**/api/v1/workspace/research/spatial-studies/" + study, 404);
    await page.reload();
    await page.getByText("Validated reconstruction revisions and source images loaded.").waitFor();
    await expectCleared("**/api/v1/workspace/research/context", 409);
  } finally {
    await fixture.stop();
  }
});
