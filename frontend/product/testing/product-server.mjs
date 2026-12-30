// Builds the app for the real API and serves it with Codex's product server. The data folder is new each time.
import { spawn } from "node:child_process";
import { existsSync, rmSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "vite";

const app = resolve(dirname(fileURLToPath(import.meta.url)), ".."), repo = resolve(app, "../.."), data = resolve(app, "node_modules/.cache/product-server");
Object.assign(process.env, { VITE_SERVICES: "http", VITE_API_BASE_URL: "/product/v1", VITE_DIRECT_CAPTURE: process.env.VITE_DIRECT_CAPTURE ?? "1" });
rmSync(data, { recursive: true, force: true });
await build({ root: app, configFile: resolve(app, "vite.config.ts"), logLevel: "warn", build: { outDir: resolve(data, "ui") } });
const python = [".venv/Scripts/python.exe", ".venv/bin/python"].map((path) => resolve(repo, path)).find(existsSync);
if (!python) throw new Error("The repository's .venv is missing. See docs/00-project/cr-017/DEVELOPMENT.md");
const server = spawn(python, ["-B", resolve(repo, "tests/product_ui/server/run.py"), data, process.argv[2]], { cwd: repo, stdio: "inherit" });
server.on("exit", (code) => process.exit(code ?? 1));
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => server.kill());
