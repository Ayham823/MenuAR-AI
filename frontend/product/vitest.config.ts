import { defineConfig } from "vitest/config";

// Tests live in tests/product_ui and take packages from here through testing/unit.ts.
export default defineConfig({
  server: { fs: { allow: ["../.."] } },
  test: { environment: "jsdom", include: ["../../tests/product_ui/unit/**/*.test.ts"], restoreMocks: true, unstubGlobals: true },
});
