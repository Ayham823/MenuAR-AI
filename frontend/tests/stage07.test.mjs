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
let browser;
let processHandle;
let fixture;

before(async () => {
  processHandle = spawn(process.env.MENUAR_TEST_PYTHON || "python", ["-m", "frontend.demo", "--stdio-shutdown"], {
    cwd: repo, stdio: ["pipe", "pipe", "inherit"], windowsHide: true,
  });
  const lines = createInterface({ input: processHandle.stdout });
  const [result] = await Promise.race([
    once(lines, "line"),
    once(processHandle, "exit").then(([code]) => { throw new Error("Fixture exited during setup (" + code + ")"); }),
    wait(15000, undefined, { ref: false }).then(() => { throw new Error("Fixture timed out"); }),
  ]);
  fixture = JSON.parse(result);
  lines.close();
  for (let attempt = 0; attempt < 80; attempt += 1) {
    if (await fetch(fixture.origin + "/health/ready").then((response) => response.ok).catch(() => false)) break;
    if (attempt === 79) throw new Error("Fixture server never became ready");
    await wait(125);
  }
  browser = await chromium.launch({ executablePath: process.env.MENUAR_BROWSER_EXECUTABLE });
});

after(async () => {
  try {
    await browser?.close();
  } finally {
    if (processHandle && processHandle.exitCode === null && processHandle.signalCode === null) {
      const exited = once(processHandle, "exit");
      processHandle.stdin.end();
      await Promise.race([exited, wait(3000, undefined, { ref: false }).then(() => processHandle.kill())]);
    }
  }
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

async function enter(page, platform) {
  const response = await page.request.post(api + "/session", {
    headers: { Origin: fixture.origin }, data: fixture.grants[platform],
  });
  assert.equal(response.status(), 200);
  return (await response.json()).path;
}

async function sessionsReady(page) {
  await page.locator("[data-sessions][aria-busy='false']").first().waitFor();
}

async function signInInBrowser(page, account) {
  const grant = fixture.grants[account];
  await page.goto("/workspace/sign-in?platform=" + grant.platform);
  await page.getByLabel("Scope ID").fill(grant.scope);
  await page.getByLabel("Development access token").fill(grant.token);
  await page.getByRole("button", { name: "Sign in" }).click();
  const path = { restaurant: "/restaurants/" + grant.scope, research: "/ai", control: "/control" };
  await page.waitForURL("**" + path[grant.platform]);
}

function contextId(page) {
  return page.locator('meta[name="workspace-context"]').getAttribute("content");
}

test("sign-in, canonical lookup, logout and private history", async () => {
  await withPage(async (page) => {
    assert.equal((await page.goto("/control")).status(), 401);
    await page.getByRole("link", { name: "Go to sign-in" }).click();
    assert.equal(await page.getByLabel("Workspace", { exact: true }).inputValue(), "control");
    await page.getByLabel("Scope ID").fill(fixture.grants.control.scope);
    await page.getByLabel("Development access token").fill(fixture.grants.control.token);
    await page.getByRole("button", { name: "Sign in" }).click();
    await page.getByRole("heading", { name: "Project Overview", level: 1 }).waitFor();
    await sessionsReady(page);
    await page.getByRole("link", { name: /Synthetic plate capture/ }).click();
    await page.getByText("Scoped development record loaded.").waitFor();
    assert.match(await page.locator("[data-record-output]").innerText(), /Awaiting capture/);
    await page.getByLabel("Session ID").fill("f".repeat(32));
    await page.getByRole("button", { name: "Look up" }).click();
    await page.getByText("No record was found in your authorized view.").waitFor();
    assert.equal(await page.locator("[data-record-output]").isVisible(), false);
    await page.getByRole("button", { name: "Sign out" }).click();
    await page.waitForURL("**/workspace/sign-in");
    await page.goBack();
    await page.getByRole("heading", { name: "Workspace sign-in required" }).waitFor();
  });
});

test("restaurant capture stays tenant-scoped and public AR stays unavailable", async () => {
  await withPage(async (page) => {
    const root = await enter(page, "restaurant");
    await page.goto(root);
    await sessionsReady(page);
    const nav = page.getByRole("navigation", { name: "Workspace" });
    assert.equal(await nav.getByText("Dataset Registry").count(), 0);
    await page.getByRole("link", { name: /Synthetic starter capture/ }).click();
    await page.getByText("Capture only", { exact: true }).waitFor();
    assert.equal((await page.goto("/control")).status(), 403);
    assert.equal((await page.goto("/restaurants/" + fixture.grants.control.scope)).status(), 404);
    await page.goto("/menu/" + "c".repeat(32) + "/ar/" + "d".repeat(32));
    await page.getByRole("heading", { name: "Customer 3D and AR" }).waitFor();
    await page.getByText("Unavailable", { exact: true }).waitFor();
  });
});

test("loading, malformed projection, retry and empty list", async () => {
  await withPage(async (page) => {
    await enter(page, "control");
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
    await page.getByText("There are no sessions in this view yet.").waitFor();
  });
});

test("readiness distinguishes a failed check from a ready store", async () => {
  await withPage(async (page) => {
    await enter(page, "control");
    await page.route("**" + api + "/control/readiness", (route) => route.fulfill({ status: 503 }), { times: 1 });
    await page.goto("/control/infrastructure");
    await page.getByText("Local readiness could not be confirmed.").waitFor();
    await page.getByRole("button", { name: "Retry" }).click();
    await page.getByText("Local storage and database are ready.").waitFor();
  });
});

test("a second tab switching restaurant tenants clears the old tenant view", async () => {
  await withPage(async (page) => {
    const root = await enter(page, "restaurant");
    await page.goto(root);
    await page.getByRole("link", { name: /Synthetic starter capture/ }).click();
    await page.getByText("Scoped development record loaded.").waitFor();
    const originalContext = await contextId(page);
    const second = await page.context().newPage();
    await signInInBrowser(second, "restaurantOther");
    await second.getByRole("link", { name: /Synthetic second tenant/ }).waitFor();
    await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
    assert.equal(await page.locator("[data-record-output], [data-sessions]").count(), 0);
    assert.ok(page.url().includes(root));
    assert.equal(await page.getByText("Synthetic second tenant").count(), 0);
    const stale = await page.request.get(api + "/restaurant/overview", {
      headers: { "X-Workspace-Context": originalContext },
    });
    assert.equal(stale.status(), 409);
    await page.getByRole("link", { name: "Reload workspace" }).click();
    await page.getByRole("heading", { name: "Page unavailable" }).waitFor();
  });
});

test("a delayed authorized response is rechecked after a same-scope identity and role switch", async () => {
  await withPage(async (page) => {
    const second = await page.context().newPage();
    await enter(page, "control");
    let allowResponse;
    let captured;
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
      // A low-level sign-in changes the cookie without sending the UI notification.
      await enter(second, "controlReader");
      assert.equal(await page.getByRole("heading", { name: "Workspace context changed" }).count(), 0);
      const refused = page.waitForResponse((response) =>
        response.url().endsWith(api + "/control/context") &&
        response.request().headers()["x-workspace-context"] === oldContext &&
        response.status() === 409);
      allowResponse();
      await refused;
      await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
      assert.equal(await page.getByText("Synthetic plate capture").count(), 0);
      assert.equal(await page.getByRole("link", { name: "Security & Administration" }).count(), 0);
      await page.getByRole("link", { name: "Reload workspace" }).click();
      await page.getByText("There are no sessions in this view yet.").waitFor();
      assert.equal((await page.goto("/control/admin")).status(), 403);
    } finally {
      allowResponse();
    }
  });
});

test("logout in a second tab clears already rendered records", async () => {
  await withPage(async (page) => {
    await page.goto(await enter(page, "control"));
    await page.getByRole("link", { name: /Synthetic plate capture/ }).waitFor();
    const second = await page.context().newPage();
    await second.goto("/control");
    await second.getByRole("button", { name: "Sign out" }).click();
    await second.waitForURL("**/workspace/sign-in");
    await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
    assert.equal(await page.getByRole("link", { name: /Synthetic plate capture/ }).count(), 0);
    await page.getByRole("link", { name: "Reload workspace" }).click();
    await page.getByRole("heading", { name: "Workspace sign-in required" }).waitFor();
  });
});

test("desktop, tablet and mobile layouts reflow and the mobile menu supports Escape", async () => {
  await withPage(async (page) => {
    for (const platform of ["research", "control", "restaurant"]) {
      const path = await enter(page, platform);
      for (const width of [1440, 1024, 820, 390, 320]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(path);
        await page.locator("h1").waitFor();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), platform + " at " + width + "px");
      }
    }
    await enter(page, "control");
    await page.goto("/control");
    const toggle = page.getByRole("button", { name: "Menu", exact: true });
    const navigation = page.getByRole("navigation", { name: "Workspace" });
    assert.equal(await toggle.getAttribute("aria-expanded"), "false");
    await toggle.focus();
    await page.keyboard.press("Enter");
    assert.equal(await toggle.getAttribute("aria-expanded"), "true");
    await navigation.getByRole("link", { name: "Sessions", exact: true }).focus();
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
    for (const platform of ["research", "restaurant", "control"]) {
      await page.setViewportSize(desktop);
      await page.goto(await enter(page, platform));
      await sessionsReady(page);
      assert.equal(await page.getByRole("main").count(), 1);
      assert.equal(await page.getByRole("heading", { level: 1 }).count(), 1);
      await page.keyboard.press("Tab");
      assert.equal(await page.evaluate(() => document.activeElement.textContent), "Skip to content");
      await page.keyboard.press("Enter");
      assert.equal(await page.evaluate(() => document.activeElement.id), "main-content");
      await scan(page, platform + " desktop");
      await page.setViewportSize(mobile);
      await scan(page, platform + " mobile");
    }
    await page.goto("/workspace/sign-in");
    await scan(page, "local sign-in");
  });
});

test("desktop and mobile screenshots show the implemented scopes", { skip: !process.env.MENUAR_SCREENSHOTS }, async () => {
  const path = resolve(process.env.MENUAR_SCREENSHOTS);
  await mkdir(path, { recursive: true });
  for (const [name, viewport] of [["desktop", desktop], ["mobile", mobile]]) {
    await withPage(async (page) => {
      // The research screenshot is public. The other two use distinct synthetic grants.
      await page.goto("/ai");
      await page.screenshot({ path: resolve(path, "research-" + name + ".png") });
      for (const platform of ["control", "restaurant"]) {
        await page.goto(await enter(page, platform));
        await sessionsReady(page);
        await page.screenshot({ path: resolve(path, platform + "-" + name + ".png") });
      }
      const second = await page.context().newPage();
      await signInInBrowser(second, "restaurantOther");
      await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
      await page.screenshot({ path: resolve(path, "workspace-context-changed-" + name + ".png") });
    }, viewport);
  }
});
