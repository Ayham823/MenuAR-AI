import { spawn } from "node:child_process";
import { once } from "node:events";
import { performance } from "node:perf_hooks";
import { createInterface } from "node:readline";
import { setTimeout as wait } from "node:timers/promises";
import { fileURLToPath } from "node:url";

import { chromium } from "playwright";

const repo = fileURLToPath(new URL("../../", import.meta.url));

async function within(operation, ms, reason) {
  const timer = new AbortController();
  try {
    return await Promise.race([
      operation,
      wait(ms, undefined, { signal: timer.signal, ref: false }).then(() => { throw new Error(reason); }),
    ]);
  } finally {
    timer.abort();
  }
}

export async function startWorkspaceFixture(stage) {
  const started = performance.now();
  const diagnose = (phase, fields = {}) => {
    console.error(JSON.stringify({
      fixture: stage, phase, elapsed_ms: Math.round(performance.now() - started),
      node_rss_bytes: process.memoryUsage().rss, ...fields,
    }));
  };
  const explicit = Boolean(process.env.MENUAR_TEST_PYTHON);
  diagnose("select_interpreter", { selection: explicit ? "explicit" : "path" });
  const python = process.env.MENUAR_TEST_PYTHON || "python";
  const args = stage === "p03"
    ? ["-m", "backend.spatial_study_demo"]
    : ["-m", "frontend.demo", "--stdio-shutdown", "--fixture-diagnostics"];
  if (stage === "stage09") args.push("--stage09");
  if (stage === "stage07") args.push("--authored-model", "--authored-trials");
  const child = spawn(python, args, {
    cwd: repo, stdio: ["pipe", "pipe", "inherit"], windowsHide: true,
  });
  child.once("spawn", () => diagnose("spawn"));
  const exited = new Promise((resolve, reject) => {
    child.once("close", (code, signal) => resolve({ code, signal }));
    child.on("error", reject);
  });
  // An early exit can happen while tests are running or during cleanup.
  exited.catch(() => {});
  let pipeError;
  child.stdin.on("error", (error) => { pipeError = error; });
  let browser;
  let ready = false;
  const stop = async () => {
    diagnose("cleanup_start");
    try {
      if (browser) await within(browser.close(), 10_000, "Chromium shutdown timed out");
    } finally {
      child.stdin.end();
      let exit;
      try {
        exit = await within(exited, 5_000, "fixture graceful shutdown timed out");
      } catch (error) {
        if (child.pid && child.exitCode === null && child.signalCode === null) {
          child.kill();
          await within(exited, 5_000, "fixture forced shutdown timed out");
        }
        diagnose("cleanup_failure");
        throw error;
      }
      diagnose("cleanup_complete", exit);
      if (ready && (pipeError || exit.code !== 0 || exit.signal)) {
        throw new Error("fixture did not exit cleanly");
      }
    }
  };

  const lines = createInterface({ input: child.stdout });
  try {
    const [line] = await within(
      Promise.race([
        once(lines, "line"),
        exited.then(({ code, signal }) => { throw new Error("fixture exited before origin (" + (code ?? signal) + ")"); }),
      ]),
      stage === "stage07" ? 90_000 : 120_000,
      stage + " fixture did not announce its origin before the startup deadline",
    );
    const { origin, study_path: studyPath } = JSON.parse(line);
    if (typeof origin !== "string" || !/^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}$/.test(origin)) {
      throw new Error("invalid fixture origin");
    }
    if (stage === "p03" && !/^\/ai\/studio\/spatial-studies\/[a-f0-9]{32}$/.test(studyPath)) {
      throw new Error("invalid authored spatial study path");
    }
    diagnose("origin");
    const deadline = performance.now() + 10_000;
    let attempts = 0;
    while (performance.now() < deadline) {
      attempts++;
      const signal = AbortSignal.timeout(Math.max(1, Math.ceil(deadline - performance.now())));
      const response = await fetch(origin + "/health/ready", { signal }).catch(() => null);
      if (response?.ok) {
        await response.body?.cancel();
        ready = true;
        break;
      }
      await response?.body?.cancel();
      await wait(125);
    }
    if (!ready) throw new Error(stage + " fixture did not become ready");
    diagnose("ready", { attempts });
    browser = await chromium.launch({
      executablePath: process.env.MENUAR_BROWSER_EXECUTABLE, timeout: 30_000,
    });
    diagnose("browser_ready", { browser_version: browser.version() });
    return { browser, origin, studyPath, stop };
  } catch (error) {
    try {
      await stop();
    } catch (cleanup) {
      throw new AggregateError([error, cleanup], "fixture setup and cleanup failed");
    }
    throw error;
  } finally {
    lines.close();
  }
}
