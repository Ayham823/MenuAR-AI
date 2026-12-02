import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { createInterface } from "node:readline";
import { after, before, test } from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import { fileURLToPath } from "node:url";

import axe from "axe-core";
import { chromium } from "playwright";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const api = "/api/v1/workspace";
const desktop = { width: 1440, height: 1000 };
const mobile = { width: 390, height: 844 };
let browser, service, origin;

before(async () => {
  service = spawn(process.env.MENUAR_TEST_PYTHON || "python", ["-m", "frontend.demo", "--stage09", "--stdio-shutdown"], {
    cwd: repo, stdio: ["pipe", "pipe", "inherit"], windowsHide: true,
  });
  const lines = createInterface({ input: service.stdout });
  try {
    const [data] = await Promise.race([
      once(lines, "line"),
      once(service, "exit").then(([code]) => { throw new Error("Integration fixture exited (" + code + ")"); }),
      wait(60000, undefined, { ref: false }).then(() => { throw new Error("Integration fixture timed out"); }),
    ]);
    origin = JSON.parse(data).origin;
  } finally {
    lines.close();
  }
  for (let attempt = 0; attempt < 80; attempt++) {
    if (await fetch(origin + "/health/ready").then((r) => r.ok).catch(() => false)) break;
    if (attempt === 79) throw new Error("Integration preview did not become ready");
    await wait(125);
  }
  browser = await chromium.launch({ executablePath: process.env.MENUAR_BROWSER_EXECUTABLE });
});

after(async () => {
  try {
    await browser?.close();
  } finally {
    if (service && service.exitCode === null && service.signalCode === null) {
      const exit = once(service, "exit");
      service.stdin.end();
      await Promise.race([exit, wait(3000, undefined, { ref: false }).then(() => service.kill())]);
    }
  }
});

async function visit(callback, viewport = desktop) {
  const session = await browser.newContext({ baseURL: origin, viewport, reducedMotion: "reduce" });
  session.setDefaultTimeout(8000);
  try {
    await callback(await session.newPage());
  } finally {
    await session.close();
  }
}

const binding = (page) => page.locator('meta[name="workspace-context"]').getAttribute("content");
const report = (page) => page.locator("[data-integration]");
const ready = (page) => report(page).locator("[data-integration-details]").waitFor();

test("both workspaces show canonical synthetic evidence and only research exposes research pins", async () => {
  await visit(async (page) => {
    await page.goto("/ai/studio");
    await ready(page);
    await report(page).getByText("Image 1 · Collected", { exact: true }).waitFor();
    await report(page).getByText("Revision 2 · 2 attempts · Evidence complete", { exact: true }).waitFor();
    await report(page).getByText("Image 3 · Rejected", { exact: true }).waitFor();
    const research = await binding(page);
    const r = await page.request.get(api + "/research/integration", { headers: { "X-Workspace-Context": research } });
    assert.equal(r.status(), 200);
    const researchData = await r.json();
    assert.deepEqual(researchData.capture.images.map((row) => row.revision), [1, 2, null]);
    const wrong = await page.request.get(api + "/control/integration", { headers: { "X-Workspace-Context": research } });
    assert.equal(wrong.status(), 409);
    await page.goto("/ai/experiments");
    await ready(page);
    await report(page).getByText("8 train / 4 validation", { exact: true }).waitFor();
    await report(page).getByText("Interrupted at 80, resumed through 240", { exact: true }).waitFor();
    await report(page).getByText("Ready for review · Promotion disabled", { exact: true }).waitFor();
    await page.goto("/control/training");
    await ready(page);
    await report(page).getByText("Authorized synthetic summary from research.", { exact: true }).waitFor();
    const control = await binding(page);
    const c = await page.request.get(api + "/control/integration", { headers: { "X-Workspace-Context": control } });
    assert.equal(c.status(), 200);
    const controlData = await c.json();
    assert.notEqual(controlData.capture.session_id, researchData.capture.session_id);
    assert.equal(controlData.research, null);
    assert.equal(controlData.capture.adapter, "stage09-wide-prism");
    for (const id of Object.values(researchData.research)) assert.ok(!JSON.stringify(controlData).includes(id));
    assert.deepEqual(await page.context().cookies(), []);
  });
});

test("integration suppresses malformed data and clears records on stale context", async () => {
  await visit(async (page) => {
    const path = "**" + api + "/research/integration";
    await page.route(path, (route) => route.fulfill({ json: { version: 1, source: "authored_synthetic" } }));
    await page.goto("/ai/studio");
    await report(page).getByText("This service is unavailable. Try again.", { exact: true }).waitFor();
    assert.equal(await report(page).locator("[data-integration-details]").isVisible(), false);
    await page.unroute(path);
    await report(page).getByRole("button", { name: "Retry" }).click();
    await ready(page);
    await page.route("**" + api + "/research/context", (route) => route.fulfill({
      status: 409, json: { error: { code: "workspace_context_changed" } },
    }));
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
    assert.equal(await report(page).count(), 0);
  });
});

test("Stage 09 evidence remains readable on desktop and mobile", async () => {
  const screenshot = process.env.MENUAR_SCREENSHOTS;
  if (screenshot) await mkdir(screenshot, { recursive: true });
  for (const [size, viewport] of [["desktop", desktop], ["mobile", mobile]]) {
    await visit(async (page) => {
      for (const [platform, route] of [["research", "/ai/studio"], ["control", "/control/training"]]) {
        await page.goto(route);
        await ready(page);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        await page.evaluate(axe.source);
        const findings = await page.evaluate(() => window.axe.run());
        assert.deepEqual(findings.violations.map((item) => item.id), []);
        if (screenshot) {
          await page.screenshot({ path: resolve(screenshot, "stage09-" + platform + "-" + size + ".png"), fullPage: true });
        }
      }
    }, viewport);
  }
});
