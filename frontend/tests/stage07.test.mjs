import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { after, before, test } from "node:test";
import { setTimeout as wait } from "node:timers/promises";

import axe from "axe-core";

import { startWorkspaceFixture } from "./workspace-fixture.mjs";

const api = "/api/v1/workspace";
const desktop = { width: 1440, height: 1000 };
const mobile = { width: 390, height: 844 };
let browser, fixture;

before(async () => {
  fixture = await startWorkspaceFixture("stage07");
  browser = fixture.browser;
});

after(async () => {
  await fixture?.stop();
});

async function withPage(callback, viewport = desktop) {
  const context = await browser.newContext({ baseURL: fixture.origin, viewport, reducedMotion: "reduce" });
  context.setDefaultTimeout(8000);
  try {
    await callback(await context.newPage());
  } finally {
    await context.close();
  }
}

async function sessionsReady(page) {
  await page.locator("[data-sessions][aria-busy='false']").first().waitFor();
}

function contextId(page) {
  return page.locator('meta[name="workspace-context"]').getAttribute("content");
}

test("direct platform links reach the two fixed contexts and scoped capture lookup works", async () => {
  await withPage(async (page) => {
    await page.goto("/");
    await page.getByRole("heading", { name: "Research & AI Platform", level: 1 }).waitFor();
    const research = await contextId(page);
    await page.getByRole("link", { name: "Master Control Center", exact: true }).click();
    await page.getByRole("heading", { name: "Project Overview", level: 1 }).waitFor();
    assert.notEqual(await contextId(page), research);
    await page.getByRole("link", { name: /Synthetic plate capture/ }).click();
    await page.getByText("Scoped development record loaded.").waitFor();
    assert.match(await page.locator("[data-record-output]").innerText(), /Awaiting capture/);
    await page.getByLabel("Session ID").fill("f".repeat(32));
    await page.getByRole("button", { name: "Look up" }).click();
    await page.getByText("No record was found in your authorized view.").waitFor();
    assert.equal(await page.locator("[data-record-output]").isVisible(), false);
    await page.getByRole("link", { name: "Research & AI Platform", exact: true }).click();
    await page.getByRole("link", { name: /Synthetic multi-view capture/ }).waitFor();
    assert.equal(await contextId(page), research);
    assert.deepEqual(await page.context().cookies(), []);
    assert.equal(await page.locator("input[type=password]").count(), 0);
  });
});

test("Control checks Drive pins in the browser and rejects bytes changed in transit", async () => {
  await withPage(async (page) => {
    const sha = (buffer) => createHash("sha256").update(buffer).digest("hex");
    const bytes = Buffer.from("authored browser hash fixture");
    const filename = `menuar-authored-${sha(bytes)}.zip`;
    const catalog = Buffer.from(JSON.stringify({
      profile: "menuar.drive-authored.v1", archive: filename,
      archive_sha256: sha(bytes), archive_bytes: bytes.length,
    }));
    await page.goto("/control/backup");
    await page.getByText(/Local workspace free storage/).waitFor();
    await page.getByLabel("Drive catalog (JSON)").setInputFiles({
      name: "DRIVE-CATALOG.json", mimeType: "application/json", buffer: catalog,
    });
    const archive = page.getByLabel("Recovery archive (ZIP)");
    await archive.setInputFiles({ name: filename, mimeType: "application/zip", buffer: bytes });
    const hash = page.getByLabel("Expected catalog SHA-256");
    const check = page.getByRole("button", { name: "Check files" });
    await hash.fill("a".repeat(64));
    await check.click();
    await page.getByText("Catalog SHA-256 does not match.").waitFor();
    await hash.fill(sha(catalog));
    await check.click();
    await page.getByText(/Catalog and archive hashes verified/).waitFor();
    const changed = Buffer.from(bytes);
    changed[0] ^= 1;
    await archive.setInputFiles({ name: filename, mimeType: "application/zip", buffer: changed });
    await check.click();
    await page.getByText("Archive SHA-256 does not match.").waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.evaluate(axe.source);
    const findings = await page.evaluate(() => window.axe.run());
    assert.deepEqual(findings.violations.map((item) => item.id), []);
  }, mobile);
});

test("Compare draws two saved levels visually without recomputing", async () => {
  for (const viewport of [desktop, mobile]) {
    await withPage(async (page) => {
      await page.goto("/ai/compare");
      const table = page.locator("#level-compare-table");
      await table.waitFor();
      const status = page.locator("#level-compare-status");
      assert.match(await status.textContent(), /Saved values only\.$/);
      await page.getByLabel("First level").selectOption("L05-p03-incremental-study");
      await page.getByLabel("Second level").selectOption("L06-p03-view-choice-trial");
      assert.doesNotMatch(await status.textContent(), /Warning/);
      await page.getByLabel("Second level").selectOption("L07-real-food-burger-screening");
      assert.match(await status.textContent(), /^Warning: different evidence classifications/);
      assert.match(await status.textContent(), /share no comparable metric/);
      assert.equal(await table.isHidden(), true);
      await page.locator("#compare-all").check();
      assert.ok(await table.locator("tr.not-comparable").count() > 0);
      await page.locator("#compare-all").uncheck();
      await page.getByLabel("First level").selectOption("L07-real-food-burger-screening");
      await page.getByLabel("Second level").selectOption("L08-real-food-second-pair-screening");
      assert.equal(await table.locator("tr.not-comparable").count(), 0);
      assert.ok(await table.locator("tbody tr, tr").count() > 1);
      await page.locator("#compare-card-second").getByText("Real food · reported").waitFor();
      await page.getByLabel("First level").selectOption("L05-p03-incremental-study");
      await page.getByLabel("Second level").selectOption("L05-p03-incremental-study");
      const bars = table.locator("meter");
      assert.ok(await bars.count() >= 2);
      assert.equal(await bars.first().getAttribute("value"), await bars.nth(1).getAttribute("value"));
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    }, viewport);
  }
});

test("commercial and account routes are inactive while research AR remains navigable", async () => {
  await withPage(async (page) => {
    const id = "d".repeat(32);
    for (const path of ["/restaurants", "/restaurants/" + id, "/menu/" + id, "/menu/" + id + "/orders",
      "/menu/" + id + "/ar/" + id, "/workspace/sign-in", "/control/admin", "/r/result/" + id]) {
      assert.equal((await page.goto(path)).status(), 404, path);
    }
    assert.equal((await page.request.post(api + "/session", { data: {} })).status(), 404);
    assert.equal((await page.request.delete(api + "/session", { data: {} })).status(), 404);
    for (const path of ["/ai/ar", "/ai/inspect", "/ai/3d-ar"]) {
      await page.goto(path);
      await page.getByRole("heading", { name: "3D & AR", level: 1 }).waitFor();
      await page.getByText("What 3D and AR can show today").click();
      await page.getByRole("row", { name: /True-scale AR Unavailable/ }).waitFor();
    }
  });
});

test("loading, malformed projection, retry and empty list", async () => {
  await withPage(async (page) => {
    let release;
    const pending = new Promise((resolve) => { release = resolve; });
    const endpoint = "**" + api + "/control/overview";
    await page.route(endpoint, async (route) => {
      await pending;
      await route.fulfill({ json: { source: "unrecognized", sessions: [] } });
    }, { times: 1 });
    await page.goto("/control");
    try {
      await page.getByText("Loading sessions…").waitFor();
    } finally {
      release();
    }
    await page.getByText("This service is unavailable. Try again.").waitFor();
    await page.route(endpoint, (route) => route.fulfill({ json: { source: "scoped_development", sessions: [] } }));
    await page.getByRole("button", { name: "Retry" }).click();
    const sessions = page.locator("[data-sessions]");
    await page.getByText("There are no sessions in this view yet.").waitFor({ state: "attached" });
    assert.equal(await sessions.getAttribute("data-empty"), "");
    assert.equal(await sessions.isVisible(), false);
  });
});

test("Control shows capture and processing separately with pausable, scoped refresh", async () => {
  await withPage(async (page) => {
    await page.clock.install();
    const session = { kind: "session", id: "a".repeat(32), label: "Plate <one>", status: "open", processing_status: "incomplete" };
    let reads = 0;
    await page.route("**" + api + "/control/overview", (route) => {
      reads++;
      return route.fulfill({ json: { source: "scoped_development", sessions: [session] } });
    });
    await page.goto("/control");
    await sessionsReady(page);
    const panel = page.locator("[data-sessions]");
    const link = panel.getByRole("link", { name: /Plate <one>/ });
    assert.match(await link.innerText(), /Capture open/);
    assert.match(await link.innerText(), /Incomplete/);
    assert.match(await panel.innerText(), /Last checked/);
    assert.match(await panel.innerText(), /Live engine activity is unavailable/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    const pause = panel.getByRole("button", { name: "Pause updates" });
    await pause.click();
    await page.clock.fastForward(31000);
    assert.equal(reads, 1);
    session.processing_status = "awaiting_capture";
    await panel.getByRole("button", { name: "Refresh now" }).click();
    await panel.getByText("Awaiting capture").waitFor();
    await page.clock.fastForward(16000);
    assert.equal(reads, 2);
    await panel.getByRole("button", { name: "Resume updates" }).click();
    await sessionsReady(page);
    session.status = "closed";
    session.processing_status = "complete";
    await link.focus();
    await page.clock.fastForward(16000);
    await panel.getByText("Complete", { exact: true }).waitFor();
    assert.match(await link.innerText(), /Capture closed/);
    assert.ok(await link.evaluate((a) => a === document.activeElement));
    assert.equal(reads, 4);
    await page.goto("/ai");
    await sessionsReady(page);
    assert.equal(await page.getByRole("button", { name: "Pause updates" }).count(), 0);
  }, mobile);
});

test("Control waits while hidden and never overlaps slow session reads", async () => {
  await withPage(async (page) => {
    await page.clock.install();
    await page.goto("/control");
    await sessionsReady(page);
    const visibility = (hidden) => page.evaluate((value) => {
      Object.defineProperty(document, "hidden", { configurable: true, value });
      document.dispatchEvent(new Event("visibilitychange"));
    }, hidden);
    let reads = 0;
    const { promise: held, resolve: release } = Promise.withResolvers();
    const endpoint = "**" + api + "/control/overview";
    await page.route(endpoint, async (route) => {
      reads++;
      await held;
      await route.continue();
    });
    try {
      await visibility(true);
      await page.clock.fastForward(31000);
      assert.equal(reads, 0);
      const requested = page.waitForRequest(endpoint);
      await visibility(false);
      await requested;
      await visibility(true);
      await visibility(false);
      await page.clock.fastForward(31000);
      assert.equal(reads, 1);
      assert.ok(await page.getByRole("button", { name: "Refresh now" }).isDisabled());
    } finally {
      release();
    }
    await sessionsReady(page);
    assert.equal(reads, 1);
  });
});

test("Control clears stale rows on a failed refresh and stops polling after context loss", async () => {
  await withPage(async (page) => {
    await page.clock.install();
    await page.goto("/control");
    await sessionsReady(page);
    const panel = page.locator("[data-sessions]");
    const endpoint = "**" + api + "/control/overview";
    assert.match(await panel.innerText(), /Synthetic plate capture/);
    let reads = 0;
    await page.route(endpoint, (route) => {
      reads++;
      return route.fulfill({ status: 503, json: {} });
    });
    await page.clock.fastForward(16000);
    await panel.getByRole("button", { name: "Retry" }).waitFor();
    assert.equal(await panel.locator("li").count(), 0);
    assert.doesNotMatch(await panel.innerText(), /Last checked/);
    await page.clock.fastForward(31000);
    assert.equal(reads, 1);
    await page.unroute(endpoint);
    await panel.getByRole("button", { name: "Retry" }).click();
    await panel.getByText("Synthetic plate capture").waitFor();
    await page.route(endpoint, (route) => {
      reads++;
      return route.fulfill({ status: 409, json: { error: { code: "workspace_context_stale" } } });
    });
    await page.clock.fastForward(16000);
    await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
    await page.clock.fastForward(31000);
    assert.equal(reads, 2);
    assert.equal(await panel.count(), 0);
  });
});

test("readiness distinguishes a failed check from a ready store", async () => {
  await withPage(async (page) => {
    await page.route("**" + api + "/control/readiness", (route) => route.fulfill({ status: 503 }), { times: 1 });
    await page.goto("/control/infrastructure");
    await page.getByText("Local readiness could not be confirmed.").waitFor();
    await page.getByRole("button", { name: "Retry" }).click();
    await page.getByText("Local storage and database are ready.").waitFor();
  });
});

test("Control monitoring reports scoped measurements without exposing record contents", async () => {
  await withPage(async (page) => {
    await page.goto("/ai");
    const research = await contextId(page);
    const foreign = await page.request.get(api + "/control/operations", {
      headers: { "X-Workspace-Context": research },
    });
    assert.equal(foreign.status(), 409);
    await page.goto("/control/monitoring");
    await page.getByText("Local evidence loaded.", { exact: true }).waitFor();
    const values = await page.locator("[data-measurements]").innerText();
    assert.match(values, /Process CPU time/);
    assert.match(values, /Process peak resident memory/);
    assert.match(values, /Paid execution\s+Blocked/);
    assert.equal(await page.getByText("Synthetic plate capture").count(), 0);
    assert.ok(await page.locator("[data-request-events] li").count() <= 12);
    await page.setViewportSize(mobile);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  });
});

test("operation failure clears the old view and refresh recovers actual evidence", async () => {
  await withPage(async (page) => {
    await page.goto("/control/monitoring");
    await page.getByText("Local evidence loaded.", { exact: true }).waitFor();
    await page.route("**" + api + "/control/operations", (route) => route.fulfill({
      status: 503, json: { error: { code: "not_ready" } },
    }), { times: 1 });
    const refresh = page.getByRole("button", { name: "Refresh evidence" });
    await refresh.click();
    await page.getByText("Operational evidence is unavailable. Refresh to retry.").waitFor();
    assert.equal(await page.locator("[data-measurements]").isVisible(), false);
    await refresh.click();
    await page.getByText("Local evidence loaded.", { exact: true }).waitFor();
    assert.equal(await page.locator("[data-measurements]").isVisible(), true);
  });
});

test("Project Control shows health, resources, errors and security on one page", async () => {
  await withPage(async (page) => {
    await page.request.get("/health/ready", { headers: { Host: "attacker.example" } });
    await page.goto("/control/project-control");
    await page.getByRole("heading", { name: "Needs attention" }).waitFor();
    for (const [key, count] of [["services", 8], ["engines", 8], ["security", 6]]) {
      assert.equal(await page.locator(`[data-rows="${key}"] tr`).count(), count, key);
    }
    assert.match(await page.locator('[data-rows="services"]').innerText(), /Database\s+Working/);
    assert.match(await page.locator('[data-rows="errors"]').innerText(), /host_not_allowed[\s\S]+DNS rebinding/);
    assert.equal(await page.locator(".obs-chart").count(), 4);
    assert.equal(await page.getByText("Synthetic plate capture").count(), 0);
    const pause = page.getByRole("button", { name: "Pause updates" });
    await pause.click();
    await page.getByRole("button", { name: "Resume updates" }).waitFor();
    const chart = page.locator(".obs-chart svg").last();
    await chart.focus();
    assert.match(await page.locator(".obs-chart small").last().innerText(), /% at /);
    await page.evaluate(axe.source);
    for (const viewport of [desktop, mobile]) {
      await page.setViewportSize(viewport);
      const result = await page.evaluate(() => window.axe.run({ runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }));
      assert.deepEqual(result.violations.map(({ id }) => id), [], String(viewport.width));
    }
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  });
});

test("Project Control hides old measurements on failure and recovers on refresh", async () => {
  await withPage(async (page) => {
    await page.goto("/control/project-control");
    const heading = page.getByRole("heading", { name: "Needs attention" });
    await heading.waitFor();
    await page.route("**" + api + "/control/observability", (route) => route.fulfill({ status: 503 }), { times: 1 });
    const refresh = page.getByRole("button", { name: "Refresh now" });
    await refresh.click();
    await page.getByText(/Measurements are unavailable/).waitFor();
    assert.equal(await heading.isVisible(), false);
    await refresh.click();
    await heading.waitFor();
  });
});

test("both tabs keep separate fixed contexts across navigation", async () => {
  await withPage(async (page) => {
    await page.goto("/ai");
    await page.getByRole("link", { name: /Synthetic multi-view capture/ }).waitFor();
    const research = await contextId(page);
    const second = await page.context().newPage();
    await second.goto("/control");
    await second.getByRole("link", { name: /Synthetic plate capture/ }).waitFor();
    const control = await contextId(second);
    assert.notEqual(research, control);
    const forged = await second.request.get(api + "/control/overview?scope=client-choice", {
      headers: { "X-Workspace-Context": research },
    });
    assert.equal(forged.status(), 409);
    await second.getByRole("link", { name: "Research & AI Platform", exact: true }).click();
    await second.getByRole("link", { name: /Synthetic multi-view capture/ }).waitFor();
    assert.equal(await contextId(second), research);
    assert.equal(await contextId(page), research);
    assert.equal(await page.getByText("Synthetic plate capture").count(), 0);
    assert.equal(await page.getByText("Workspace context changed").count(), 0);
  });
});

test("a delayed authorized response is cleared when the context recheck is rejected", async () => {
  await withPage(async (page) => {
    let allowResponse, captured;
    const responseGate = new Promise((resolve) => { allowResponse = resolve; });
    const capturedSignal = new Promise((resolve) => { captured = resolve; });
    await page.route("**" + api + "/control/overview", async (route) => {
      try {
        const response = await route.fetch();
        captured(await response.text());
        await responseGate;
        await route.fulfill({ response });
      } catch {
        captured(null);
      }
    }, { times: 1 });
    await page.goto("/control");
    try {
      const oldResponse = await Promise.race([capturedSignal, wait(5000, null, { ref: false })]);
      assert.match(oldResponse, /Synthetic plate capture/);
      const oldContext = await contextId(page);
      // Use an actual fixed-context rejection to model a server context change
      // after the old data response left the server.
      const rejected = await page.request.get(api + "/research/context", {
        headers: { "X-Workspace-Context": oldContext },
      });
      assert.equal(rejected.status(), 409);
      const rejectionBody = await rejected.json();
      await page.route("**" + api + "/control/context", (route) => route.fulfill({
        status: 409, json: rejectionBody,
      }), { times: 1 });
      allowResponse();
      await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
      assert.equal(await page.getByText("Synthetic plate capture").count(), 0);
      await page.getByRole("link", { name: "Reload workspace" }).click();
      await page.getByRole("link", { name: /Synthetic plate capture/ }).waitFor();
    } finally {
      allowResponse();
    }
  });
});

test("rechecking a disabled binding removes already rendered records", async () => {
  await withPage(async (page) => {
    await page.goto("/control");
    await page.getByRole("link", { name: /Synthetic plate capture/ }).waitFor();
    await page.route("**" + api + "/control/context", (route) => route.fulfill({
      status: 503, json: { error: { code: "workspace_access_unavailable" } },
    }));
    await page.evaluate(() => dispatchEvent(new Event("focus")));
    await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
    assert.equal(await page.getByRole("link", { name: /Synthetic plate capture/ }).count(), 0);
    assert.equal(await page.locator("meta[name=workspace-context]").count(), 0);
  });
});

test("global search finds pages, saved levels and stages, and the theme choice persists", async () => {
  await withPage(async (page) => {
    await page.goto("/ai");
    await page.keyboard.press("Control+k");
    const dialog = page.getByRole("dialog", { name: "Search and quick actions" });
    await dialog.waitFor();
    const input = dialog.getByRole("combobox");
    assert.equal(await dialog.getByRole("option", { name: /Start a capture session/ }).count(), 1);
    await input.fill("S14");
    await dialog.getByRole("option", { name: /^S14/ }).first().waitFor();
    await input.fill("L12");
    assert.match(await dialog.getByRole("option").first().innerText(), /^L12/);
    await input.fill("roadmap");
    await page.keyboard.press("Enter");
    await page.waitForURL("**/control/roadmap");
    await page.getByRole("heading", { name: "Stages & Gates", level: 1 }).waitFor();
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await page.keyboard.press("Escape");
    assert.equal(await page.locator("#palette[open]").count(), 0);
    const theme = page.locator("[data-theme-toggle]");
    assert.equal(await theme.getAttribute("aria-label"), "Theme: system");
    await theme.click();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "light");
    await theme.click();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
    await page.reload();
    assert.equal(await page.evaluate(() => document.documentElement.dataset.theme), "dark");
    assert.equal(await theme.getAttribute("aria-label"), "Theme: dark");
  });
});

test("Research & AI pages hold capture, saved levels, QR state and research in one place", async () => {
  await withPage(async (page) => {
    await page.goto("/ai");
    await page.getByRole("heading", { name: "Latest results" }).waitFor();
    assert.ok(await page.locator(".result-card").count() >= 1);
    await page.getByRole("link", { name: /Start a new experiment/ }).click();
    await page.getByRole("heading", { name: "AI Studio", level: 1 }).waitFor();
    await page.getByRole("list", { name: "AI Studio workflow" }).waitFor();
    await page.getByLabel("Choose the first two JPEGs in capture order").waitFor();
    await page.goto("/ai/evolution#level-L12-real-food-burger-pilot");
    const card = page.locator("#level-L12-real-food-burger-pilot");
    assert.equal(await card.evaluate((node) => node.open), true);
    await card.getByText("Real food · reported").waitFor();
    assert.equal(await page.locator(".level-card").count(), await page.locator(".level-card[open]").count() + await page.locator(".level-card:not([open])").count());
    await page.goto("/ai/qr");
    await page.getByText("Phone sharing is off", { exact: true }).waitFor();
    await page.goto("/ai/experiments");
    await page.getByRole("heading", { name: "Research", level: 1 }).waitFor();
    await page.getByRole("heading", { name: "Algorithms tried" }).waitFor();
  });
});

test("saved 3D packages open in the viewer and the gallery filters every saved level", async () => {
  await withPage(async (page) => {
    await page.goto("/ai/3d-ar");
    const canvas = page.locator("#model-view");
    await page.locator("#model-view[data-ready='true']").waitFor();
    await page.getByText(/^223 of 223 saved points shown$/).waitFor();
    await page.getByText("Synthetic fixture").first().waitFor();
    const before = await canvas.evaluate((node) => node.toDataURL());
    const box = await canvas.boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width / 2 + 120, box.y + box.height / 2 + 30, { steps: 4 });
    await page.mouse.up();
    assert.notEqual(await canvas.evaluate((node) => node.toDataURL()), before, "dragging turns the model");
    await page.locator(".viewer-frame").focus();
    await page.keyboard.press("ArrowLeft");
    await page.getByRole("button", { name: "Turn" }).click();
    assert.equal(await page.getByRole("button", { name: "Turn" }).getAttribute("aria-pressed"), "true");
    const download = await page.request.get("/ai/models/l05-authored-sparse/download/glb");
    assert.equal(download.status(), 200);
    assert.equal((await download.body()).subarray(0, 4).toString(), "glTF");
    assert.equal((await page.request.get("/ai/models/absent-model/points")).status(), 404);
    await page.goto("/ai/evolution");
    const cards = page.locator("#gallery .result-card");
    const total = await cards.count();
    assert.ok(total >= 14);
    await page.locator("#gallery canvas").scrollIntoViewIfNeeded();
    await page.locator("#gallery canvas[data-ready='true']").waitFor();
    await page.getByRole("button", { name: "Real food" }).click();
    const real = await page.locator("#gallery .result-card:visible").count();
    assert.ok(real > 0 && real < total);
    assert.equal(await page.locator("[data-filter-status]").innerText(), `${real} of ${total} saved levels`);
    await page.getByRole("button", { name: "With 3D" }).click();
    assert.equal(await page.locator("#gallery .result-card:visible").count(), 1);
    await page.getByRole("button", { name: "Timeline" }).click();
    assert.equal(await page.locator("#gallery").isHidden(), true);
    await page.locator("#timeline .level-card").first().waitFor();
    await page.setViewportSize(mobile);
    await page.goto("/ai");
    const quick = page.getByRole("navigation", { name: "Quick pages" });
    await quick.getByRole("link", { name: "3D" }).click();
    await page.getByRole("heading", { name: "3D & AR", level: 1 }).waitFor();
    await page.waitForLoadState("load");
    assert.equal(await quick.getByRole("link", { name: "3D" }).getAttribute("aria-current"), "true");
    await quick.getByRole("button", { name: "Search" }).click();
    await page.getByRole("dialog", { name: "Search and quick actions" }).waitFor();
    await page.keyboard.press("Escape");
    await page.setViewportSize(desktop);
    assert.equal(await quick.isVisible(), false);
    for (const path of ["/ai/3d-ar", "/ai/evolution", "/ai", "/ai/compare", "/ai/studio"]) {
      for (const viewport of [desktop, mobile]) {
        await page.setViewportSize(viewport);
        await page.goto(path);
        await page.evaluate(axe.source);
        const result = await page.evaluate(() => window.axe.run({ runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }));
        assert.deepEqual(result.violations.map(({ id }) => id), [], path + " " + viewport.width);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path);
      }
    }
  });
});

test("Control Center groups every page into six sections with tabs, pipeline and honest status", async () => {
  await withPage(async (page) => {
    await page.goto("/control");
    const navigation = page.getByRole("navigation", { name: "Workspace" });
    assert.deepEqual(await navigation.getByRole("link").allInnerTexts(),
      ["Overview", "AI Engines", "Data Center", "Learning Center", "Experiments", "System"]);
    await page.getByRole("heading", { name: "Tasks" }).waitFor();
    await page.getByRole("row", { name: /^Q1 / }).waitFor();
    assert.equal(await page.locator(".stage-track .track-cell").count(), 35);
    assert.equal(await page.locator(".stage-track .track-gate").count(), 7);
    await navigation.getByRole("link", { name: "AI Engines" }).click();
    await page.getByRole("heading", { name: "AI Engines", level: 1 }).waitFor();
    await page.getByRole("button", { name: /E03/ }).first().click();
    await page.locator("#pipe-detail h3").getByText(/^E03 · /).waitFor();
    await page.getByRole("navigation", { name: "AI Engines pages" }).getByRole("link", { name: "Model Registry" }).click();
    await page.getByRole("heading", { name: "Model Registry", level: 1 }).waitFor();
    await page.goto("/control/rdls");
    await page.getByText("Not in active development").first().waitFor();
    await page.goto("/control/faar");
    await page.getByRole("heading", { name: "FAAR", level: 1 }).waitFor();
    await page.goto("/control/datasets");
    await page.getByRole("row", { name: /NU FOOD 360x10 CC BY-SA 4.0/ }).first().waitFor();
    await page.goto("/control/experiments");
    assert.ok(await page.locator(".bars meter").count() > 0);
    for (const path of ["/control/engines", "/control/datasets", "/control/experiments", "/control/rdls", "/control/backup", "/control/evolution"]) {
      for (const viewport of [desktop, mobile]) {
        await page.setViewportSize(viewport);
        await page.goto(path);
        await page.evaluate(axe.source);
        const result = await page.evaluate(() => window.axe.run({ runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } }));
        assert.deepEqual(result.violations.map(({ id }) => id), [], path + " " + viewport.width);
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path);
      }
    }
  });
});

test("desktop, tablet and mobile layouts reflow and the mobile menu supports Escape", async () => {
  await withPage(async (page) => {
    for (const path of ["/ai", "/control"]) {
      for (const width of [1440, 1024, 820, 390, 320]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(path);
        await page.locator("h1").waitFor();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path + " at " + width + "px");
      }
    }
    await page.goto("/control");
    const toggle = page.getByRole("button", { name: "Menu", exact: true });
    const navigation = page.getByRole("navigation", { name: "Workspace" });
    assert.equal(await toggle.getAttribute("aria-expanded"), "false");
    await toggle.focus();
    await page.keyboard.press("Enter");
    assert.equal(await toggle.getAttribute("aria-expanded"), "true");
    await navigation.getByRole("link", { name: "Data Center", exact: true }).focus();
    await page.keyboard.press("Escape");
    assert.equal(await toggle.getAttribute("aria-expanded"), "false");
    assert.equal(await toggle.evaluate((button) => document.activeElement === button), true);
    await page.evaluate(() => { document.documentElement.dir = "rtl"; });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  });
});

test("landmarks, keyboard skip link and automated accessibility by platform", async () => {
  const scan = async (page, label) => {
    await page.evaluate(axe.source);
    const result = await page.evaluate(() => window.axe.run({
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] },
    }));
    assert.deepEqual(result.violations.map(({ id, nodes }) => ({ id, targets: nodes.map((node) => node.target) })), [], label);
  };
  await withPage(async (page) => {
    for (const path of ["/ai", "/control"]) {
      await page.setViewportSize(desktop);
      await page.goto(path);
      await sessionsReady(page);
      assert.equal(await page.getByRole("main").count(), 1);
      assert.equal(await page.getByRole("heading", { level: 1 }).count(), 1);
      await page.keyboard.press("Tab");
      assert.equal(await page.evaluate(() => document.activeElement.textContent), "Skip to content");
      await page.keyboard.press("Enter");
      assert.equal(await page.evaluate(() => document.activeElement.id), "main-content");
      await scan(page, path + " desktop");
      await page.setViewportSize(mobile);
      await scan(page, path + " mobile");
    }
  });
});

test("desktop and mobile screenshots show both local workspaces and context recovery", { skip: !process.env.MENUAR_SCREENSHOTS }, async () => {
  const path = resolve(process.env.MENUAR_SCREENSHOTS);
  await mkdir(path, { recursive: true });
  for (const [name, viewport] of [["desktop", desktop], ["mobile", mobile]]) {
    await withPage(async (page) => {
      for (const [platform, root] of [["research", "/ai"], ["control", "/control"]]) {
        await page.goto(root);
        await sessionsReady(page);
        await page.screenshot({ path: resolve(path, platform + "-" + name + ".png") });
      }
      await page.route("**" + api + "/control/context", (route) => route.fulfill({
        status: 409, json: { error: { code: "workspace_context_stale" } },
      }));
      await page.evaluate(() => dispatchEvent(new Event("focus")));
      await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
      await page.screenshot({ path: resolve(path, "workspace-context-changed-" + name + ".png") });
    }, viewport);
    await withPage(async (page) => {
      await page.goto("/control/monitoring");
      await page.getByText("Local evidence loaded.", { exact: true }).waitFor();
      await page.screenshot({ path: resolve(path, "monitoring-" + name + ".png") });
    }, viewport);
  }
});
