// One command from a fresh checkout: npm --prefix frontend/product start   (add -- --phone for a phone on the same Wi-Fi, or -- --api for the real local server)
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), ".."), phone = process.argv.includes("--phone"), api = process.argv.includes("--api");
if (phone && api) { console.error("The product server only answers this computer, so --phone works with demo data only."); process.exit(1); }
if (api) Object.assign(process.env, { VITE_SERVICES: "http", VITE_API_BASE_URL: "/product/v1" });
const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 22 || (major === 22 && minor < 12)) { console.error(`Node 22.12 or newer is needed. This is ${process.version}.`); process.exit(1); }
if (!existsSync(resolve(root, "node_modules/vite"))) {
  console.log("Installing packages into frontend/product/node_modules (first run only)…");
  const { status } = spawnSync("npm ci --no-audit --no-fund", { cwd: root, stdio: "inherit", shell: true });
  if (status) process.exit(status);
}
const { createServer } = await import("vite");
const server = await createServer({ root, configFile: resolve(root, "vite.config.ts"), mode: phone ? "phone" : "development", ...(phone ? { server: { host: true } } : {}) });
try {
  await server.listen();
} catch (error) {
  console.error(/already in use/.test(String(error)) ? "Port 5180 is in use. The app may already be running at http://127.0.0.1:5180" : error);
  process.exit(1);
}
server.printUrls();
console.log(api ? "\n  Real data from the product server on port 5182. Start that first: scripts/start_product.ps1\n  Restaurant workspace  /sign-up\n" : "\n  Restaurant workspace  /sign-in  (press “Fill in demo details”)\n  Guest menu            /m/copper-fig\n");
