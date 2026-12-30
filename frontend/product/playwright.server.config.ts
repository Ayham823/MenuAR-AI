import { defineConfig } from "@playwright/test";
import base from "./playwright.config";

const PORT = 5183; // Apart from Codex's server on 5182, whose data these tests never touch.

export default defineConfig({
  ...base,
  testDir: "../../tests/product_ui/server",
  outputDir: "node_modules/.cache/playwright-server",
  workers: 3,
  projects: base.projects!.slice(0, 1), // The server behaves the same for every browser.
  use: { ...base.use, baseURL: `http://127.0.0.1:${PORT}` },
  webServer: { command: `node testing/product-server.mjs ${PORT}`, url: `http://127.0.0.1:${PORT}/product/v1/account`, reuseExistingServer: false, timeout: 90_000 },
});
