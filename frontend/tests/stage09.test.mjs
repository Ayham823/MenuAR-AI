import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { after, before, test } from "node:test";
import { crc32, deflateSync } from "node:zlib";

import axe from "axe-core";

import { startWorkspaceFixture } from "./workspace-fixture.mjs";

const api = "/api/v1/workspace";
const desktop = { width: 1440, height: 1000 };
const mobile = { width: 390, height: 844 };
let browser, fixture, origin;

before(async () => {
  fixture = await startWorkspaceFixture("stage09");
  ({ browser, origin } = fixture);
});

after(async () => {
  await fixture?.stop();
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
const diagnostics = (page) => page.locator("[data-capture-diagnostics]");

test("Research checks a JPEG pair and an additional view without publishing media", async () => {
  await visit(async (page) => {
    await page.goto("/control/training");
    const control = await binding(page);
    await page.goto("/ai/studio/pair-check");
    await page.getByRole("heading", {name: "Check a food photo pair"}).waitFor();
    const research = await page.locator("#food-pair").getAttribute("data-context");
    const endpoint = api + "/research/capture-pair";
    const raster = {width: 24, height: 24, pixels: Buffer.alloc(576).toString("base64")};
    const otherRaster = {...raster, pixels: Buffer.alloc(576, 100).toString("base64")};
    assert.equal((await page.request.post(endpoint, {
      headers: {"X-Workspace-Context": control}, data: {views: [raster, otherRaster]},
    })).status(), 409);
    assert.equal((await page.request.post(endpoint, {
      headers: {"X-Workspace-Context": research}, data: {views: [raster, raster]},
    })).status(), 422);
    const jpeg = await page.evaluate(async () => {
      const canvas = document.createElement("canvas");
      canvas.width = 104;
      canvas.height = 92;
      const ctx = canvas.getContext("2d");
      const frames = [];
      for (let view = 0; view < 3; view++) {
        ctx.fillStyle = "#484011";
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        for (let j = 0; j < 55; j++) {
          ctx.fillStyle = j % 3 ? "#e2bd3f" : "#23251b";
          ctx.fillRect(9 + (j * 17 + view * 3) % 81, 9 + (j * j * 3 + view * 5) % 68, 4, 3);
        }
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg"));
        frames.push(Array.from(new Uint8Array(await blob.arrayBuffer())));
      }
      return frames;
    });
    const pictures = jpeg.map((pixels, i) => ({
      name: "authored-" + i + ".jpg", mimeType: "image/jpeg", buffer: Buffer.from(pixels),
    }));
    const files = page.locator("#food-photo");
    await files.setInputFiles(pictures.slice(0, 2));
    // Each comparison starts an isolated worker with its own 20 s deadline.
    // Wait for the real responses before applying the shorter UI assertion timeout.
    async function checkOverlap(expectedPairs) {
      const statuses = [];
      const responses = page.waitForResponse((response) => {
        if (new URL(response.url()).pathname !== endpoint || response.request().method() !== "POST") {
          return false;
        }
        statuses.push(response.status());
        return !response.ok() || statuses.length === expectedPairs;
      }, {timeout: 25000 * expectedPairs});
      await Promise.all([responses, page.getByRole("button", {name: "Check overlap"}).click()]);
      assert.deepEqual(statuses, Array(expectedPairs).fill(200));
    }
    await checkOverlap(1);
    await page.getByText("camera calibration unverified.", {exact: false}).waitFor();
    assert.equal(await page.locator("#pair-history li").count(), 1);
    await files.setInputFiles(pictures[2]);
    await checkOverlap(2);
    await page.getByRole("heading", {name: "Photo 3"}).waitFor();
    await page.getByText("Pair checked. Use the capture guidance or add another view.").waitFor();
    assert.equal(await page.locator("#pair-history li").count(), 2);
    await files.setInputFiles(pictures[0]);
    await page.getByRole("button", {name: "Check overlap"}).click();
    await page.getByText("The decoded pixels match an earlier photo. Choose a different viewpoint.").waitFor();
    assert.equal(await page.locator("#pair-history li").count(), 2);
    const session = page.locator("#session-panel");
    await session.getByRole("heading", {name: "Capture session"}).waitFor();
    assert.equal(await page.locator("#session-matrix tr").count(), 4);
    assert.match(await page.locator("#session-coverage").textContent(), /^3 photos /);
    assert.ok((await page.locator("#session-request").textContent()).length > 20);
    await session.getByRole("button", {name: "Remove photo 3"}).click();
    await page.getByText("Photo 3 removed. Its checks no longer count toward coverage.").waitFor();
    await session.getByText("Photo 3 · removed from the session").waitFor();
    assert.equal(await page.locator("#session-matrix tr").count(), 3);
    assert.equal(await files.isEnabled(), true);
    const saved = page.waitForEvent("download");
    await page.getByRole("button", {name: "Save session"}).click();
    const chunks = [];
    for await (const chunk of await (await saved).createReadStream()) chunks.push(chunk);
    const summaryBytes = Buffer.concat(chunks);
    const summary = JSON.parse(summaryBytes.toString("utf-8"));
    assert.deepEqual(summary.reports.map((entry) => entry.photo_numbers), [[1, 2], [2, 3]]);
    assert.ok(summary.reports.every((entry) => !Object.hasOwn(entry, "pairs")));
    assert.equal(summary.profile, "menuar.capture-session.v1");
    assert.deepEqual(summary.views.map((view) => [view.number, view.removed]), [[1, false], [2, false], [3, true]]);
    assert.deepEqual(summary.links.map((link) => [link.a, link.b]), [[1, 2], [2, 3], [1, 3]]);
    assert.ok(!JSON.stringify(summary).includes("pixels"));
    await page.locator("#saved-session summary").click();
    await page.locator("#pair-summary-file").setInputFiles({
      name: "summary.json", mimeType: "application/json", buffer: summaryBytes,
    });
    await page.locator("#pair-summary-digest").fill("0".repeat(64));
    await page.getByRole("button", {name: "Open session"}).click();
    await page.getByText("SHA-256 mismatch. Summary was not opened.").waitFor();
    await page.locator("#pair-summary-digest").fill(createHash("sha256").update(summaryBytes).digest("hex"));
    await page.getByRole("button", {name: "Open session"}).click();
    await page.getByText("Saved summary verified. No new matching was run.").waitFor();
    assert.equal(await page.locator("#pair-summary-rows li").count(), 3);
    await page.locator("#pair-summary-rows").getByText(/^Session: 3 photos, removed 3, \d of 3 checks linked$/).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.route("**" + api + "/research/context", (route) => route.fulfill({
      status: 409, json: {error: {code: "workspace_context_stale"}},
    }));
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await page.getByText("Workspace access changed. Reload this page.").waitFor();
    assert.equal(await page.locator("#pair-evidence").isVisible(), false);
  }, mobile);
});

function pngChunk(type, payload = Buffer.alloc(0)) {
  const named = Buffer.concat([Buffer.from(type, "ascii"), payload]);
  const size = Buffer.alloc(4);
  const crc = Buffer.alloc(4);
  size.writeUInt32BE(payload.length);
  crc.writeUInt32BE(crc32(named));
  return Buffer.concat([size, named, crc]);
}

function localPNG(pixels, { width = pixels.length, description, scanline, compressed } = {}) {
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width);
  header.writeUInt32BE(1, 4);
  header[8] = 8;
  header[9] = 6;
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    pngChunk("IHDR", header),
    ...(description ? [pngChunk("tEXt", Buffer.concat([Buffer.from([100, 0]), Buffer.from(description)]))] : []),
    pngChunk("IDAT", compressed ?? deflateSync(Buffer.from(scanline ?? [0, ...pixels.flat()]))),
    pngChunk("IEND"),
  ]);
}

async function choosePNG(page, buffer, name = "local.png", mimeType = "image/png") {
  await diagnostics(page).getByLabel("PNG image").setInputFiles({ name, mimeType, buffer });
}

const expectDiagnostic = (page, line) => diagnostics(page).getByText(line, { exact: true }).waitFor();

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

test("authored thumbnails match session sequence and missing previews preserve scoped evidence", async () => {
  await visit(async (page) => {
    await page.goto("/ai/studio");
    await ready(page);
    const research = await binding(page);
    const headers = { "X-Workspace-Context": research };
    const response = await page.request.get(api + "/research/integration", { headers });
    const { capture } = await response.json();
    const endpoint = api + "/research/integration/thumbnails/" + capture.session_id;
    const previews = await page.request.get(endpoint, { headers });
    assert.equal(previews.status(), 200);
    assert.equal(previews.headers()["cache-control"], "no-store");
    const images = await previews.json();
    assert.deepEqual(Object.keys(images), ["1", "2", "3"]);
    const digests = [
      "f94c66f181574c4ab0145ccd7c38e92862cf4150356a5092fd19dd27bd819de2",
      "6d13ac0a0d5aa57c82a7a06fb3dcf08a219a0d1f018deff05e4fa7da352dc1a6",
      "b1744d3c3bdaafb294dbeb9710dcda8f1f8e99c3ae73299b620543145defcafd",
    ];
    for (const sequence of [1, 2, 3]) {
      const row = report(page).locator('[data-capture-sequence="' + sequence + '"]');
      const image = row.getByRole("img", { name: "Authored fixture image " + sequence });
      await image.waitFor();
      assert.deepEqual(await image.evaluate((img) => [img.naturalWidth, img.naturalHeight]), [8, 6]);
      assert.equal(createHash("sha256").update(Buffer.from(images[sequence], "base64")).digest("hex"), digests[sequence - 1]);
    }
    assert.equal((await page.request.get(endpoint)).status(), 409);
    assert.equal((await page.request.get(endpoint.replace(capture.session_id, "0".repeat(32)), { headers })).status(), 404);

    await page.route("**" + endpoint, (route) => route.fulfill({ json: { 1: images[1], 3: "A".repeat(33) } }));
    await page.reload();
    await ready(page);
    await report(page).getByRole("img", { name: "Authored fixture image 1" }).waitFor();
    assert.equal(await report(page).getByRole("img").count(), 1);
    await report(page).getByText("Image 3 · Rejected", { exact: true }).waitFor();
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);

    await page.goto("/control/training");
    await ready(page);
    assert.equal(await diagnostics(page).count(), 0);
    assert.equal(await report(page).getByRole("img").count(), 0);
    const control = await binding(page);
    assert.equal((await page.request.get(endpoint, { headers: { "X-Workspace-Context": control } })).status(), 409);
  }, mobile);
});

test("local PNG diagnostics validate decoded pixels, alpha, exact duplicates and resource bounds", async () => {
  await visit(async (page) => {
    await page.goto("/ai/studio");
    await ready(page);
    await diagnostics(page).waitFor();
    const posted = [];
    page.on("request", (request) => {
      if (request.method() !== "GET") posted.push(request.method());
    });
    const gray = [[128, 128, 128, 255]];
    const grayResult = "Mean luma 128.0/255. Dark 0.0%, bright 0.0%. Non-opaque pixels 0.0%.";
    await choosePNG(page, localPNG(gray));
    await expectDiagnostic(page, "Exact file bytes are new in this tab. " + grayResult);
    await choosePNG(page, localPNG(gray), "renamed.png");
    await expectDiagnostic(page, "Exact file bytes match a recent image. " + grayResult);
    await choosePNG(page, localPNG(gray, { description: "Same pixels and different file bytes." }));
    await expectDiagnostic(page, "Exact file bytes are new in this tab. " + grayResult);

    await choosePNG(page, localPNG([[0, 0, 0, 255], [255, 255, 255, 255]], {
      scanline: [1, 0, 0, 0, 255, 255, 255, 255, 0],
    }));
    await expectDiagnostic(page, "Exact file bytes are new in this tab. Mean luma 127.5/255. Dark 50.0%, bright 50.0%. Non-opaque pixels 0.0%.");
    await choosePNG(page, localPNG([[255, 255, 255, 0]]));
    await expectDiagnostic(page, "Exact file bytes are new in this tab. No visible pixels to measure. Non-opaque pixels 100.0%.");

    const crcMismatch = localPNG(gray);
    crcMismatch[crcMismatch.length - 1] ^= 1;
    for (const invalid of [Buffer.from("not a PNG"), crcMismatch,
      localPNG(gray, { compressed: Buffer.from([1, 2, 3]) }),
      localPNG(gray, { scanline: [0, 1, 2, 3, 4, 5] })]) {
      await choosePNG(page, invalid);
      await expectDiagnostic(page, "Choose a valid, non-animated 8-bit PNG.");
    }
    await choosePNG(page, localPNG(gray), "wrong-type.png", "image/jpeg");
    await expectDiagnostic(page, "Choose a valid, non-animated 8-bit PNG.");
    await choosePNG(page, localPNG(gray, { width: 1025 }));
    await expectDiagnostic(page, "Image dimensions exceed the 1024 × 1024 pixel limit.");
    await choosePNG(page, Buffer.alloc(2 * 1024 * 1024 + 1));
    await expectDiagnostic(page, "PNG files must be at most 2 MiB.");
    await choosePNG(page, localPNG(gray));
    await expectDiagnostic(page, "Exact file bytes match a recent image. " + grayResult);
    assert.deepEqual(posted, []);
  });
});

test("pending local PNG results and thumbnails are discarded when Research authorization changes", async () => {
  await visit(async (page) => {
    await page.addInitScript(() => {
      const digest = SubtleCrypto.prototype.digest;
      SubtleCrypto.prototype.digest = async function (...args) {
        await new Promise((resolve) => { window.releaseImageDigest = resolve; });
        return digest.call(this, ...args);
      };
    });
    await page.goto("/ai/studio");
    await ready(page);
    await report(page).getByRole("img", { name: "Authored fixture image 1" }).waitFor();
    await choosePNG(page, localPNG([[128, 128, 128, 255]]));
    await page.waitForFunction(() => typeof window.releaseImageDigest === "function");
    await page.route("**" + api + "/research/context", (route) => route.fulfill({
      status: 409, json: { error: { code: "workspace_context_changed" } },
    }));
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await page.getByRole("heading", { name: "Workspace context changed" }).waitFor();
    await page.evaluate(() => window.releaseImageDigest());
    assert.equal(await diagnostics(page).count(), 0);
    assert.equal(await report(page).count(), 0);
    assert.equal(await page.getByText("Exact file bytes", { exact: false }).count(), 0);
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
