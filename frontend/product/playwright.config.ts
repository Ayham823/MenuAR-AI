import { availableParallelism } from "node:os";
import { defineConfig } from "@playwright/test";

const PORT = 5181; // Apart from the development server on 5180, so both can run.

export default defineConfig({
  testDir: "../../tests/product_ui/e2e",
  outputDir: "node_modules/.cache/playwright",
  fullyParallel: true,
  // Without a graphics card, 3D rendering uses several cores in each browser.
  workers: Math.max(1, Math.min(4, Math.floor(availableParallelism() / 3))),
  timeout: 45_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  forbidOnly: true,
  use: {
    baseURL: `http://127.0.0.1:${PORT}`, viewport: { width: 1440, height: 900 }, trace: "off",
  },
  // A test pattern stands in for the camera. No real camera is opened. WebKit has no such pattern, so tests that need a picture skip it.
  projects: [
    { name: "chromium", use: { browserName: "chromium", launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", ...(process.platform === "win32" && !process.env.CI ? ["--use-angle=d3d11", "--ignore-gpu-blocklist"] : [])] } } },
    { name: "firefox", use: { browserName: "firefox", launchOptions: { firefoxUserPrefs: { "media.navigator.streams.fake": true, "media.navigator.permission.disabled": true } } } },
    { name: "webkit", use: { browserName: "webkit" } },
  ],
  // The production build, not the development server.
  webServer: { command: `npx vite preview --port ${PORT}`, url: `http://127.0.0.1:${PORT}`, reuseExistingServer: false },
});
