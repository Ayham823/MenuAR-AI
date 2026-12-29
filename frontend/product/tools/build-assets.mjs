// Rebuild the synthetic demo models and photos: npm run assets [-- burger pizza]
import { mkdir, writeFile, readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { createServer } from "vite";

const root = fileURLToPath(new URL("..", import.meta.url)), out = `${root}public/demo`;
const PLUM = { ground: "#4a2542", surfaceTone: "#6b4160" }, SAGE = { ground: "#69735a", surfaceTone: "#8b957a" }, CLAY = { ground: "#8d5a44", surfaceTone: "#ad7a62" }, INK = { ground: "#2b303b", surfaceTone: "#474e5c" }, SAND = { ground: "#b39c80", surfaceTone: "#cdb99f" };
const dishes = [
  { id: "burger", food: "burger", model: true, view: { elevation: 14, azimuth: 24, zoom: 1.62, ...PLUM } },
  { id: "burger-draft", food: "burger", options: { draft: true }, model: true, view: { elevation: 14, azimuth: 24, zoom: 1.62, ...PLUM } },
  { id: "pizza", food: "pizza", model: true, view: { elevation: 42, azimuth: 18, zoom: 1.4, ...INK } },
  { id: "sushi", food: "sushi", model: true, view: { elevation: 30, azimuth: -24, zoom: 1.5, ...SAND } },
  { id: "bowl", food: "bowl", model: true, view: { elevation: 42, azimuth: 40, zoom: 1.35, ...CLAY } },
  { id: "pancakes", food: "pancakes", model: true, view: { elevation: 18, azimuth: 20, zoom: 1.5, ...SAGE } },
  { id: "donuts", food: "donuts", model: true, view: { elevation: 30, azimuth: 8, zoom: 1.45, ...SAND } },
  { id: "cheesecake", food: "cheesecake", model: true, view: { elevation: 20, azimuth: -28, zoom: 1.5, ...PLUM } },
  { id: "double-burger", food: "burger", options: { patties: 2 }, view: { elevation: 10, azimuth: -18, zoom: 1.45, ...INK } },
  { id: "funghi", food: "pizza", options: { topping: "mushroom" }, view: { elevation: 46, azimuth: -20, zoom: 1.4, ...SAGE } },
  { id: "salmon-maki", food: "sushi", options: { filling: "salmon" }, view: { elevation: 24, azimuth: 28, zoom: 1.7, ...INK } },
  { id: "chocolate-donuts", food: "donuts", options: { look: "chocolate" }, view: { elevation: 26, azimuth: -14, zoom: 1.5, ...CLAY } },
];
const only = process.argv.slice(2), jobs = dishes.filter((d) => !only.length || only.includes(d.id));
await mkdir(`${out}/models`, { recursive: true });
await mkdir(`${out}/images`, { recursive: true });
const server = await createServer({ root, configFile: false, logLevel: "error", server: { port: 5199, strictPort: false } });
await server.listen();
const browser = await chromium.launch({ channel: "chromium", args: ["--ignore-gpu-blocklist", "--enable-gpu"] });
const manifestPath = `${out}/manifest.json`, manifest = JSON.parse(await readFile(manifestPath, "utf8").catch(() => "{}"));
for (const dish of jobs) {
  const started = Date.now(), page = await browser.newPage();
  page.on("pageerror", (e) => console.error("page:", e.message));
  await page.goto(`${server.resolvedUrls.local[0]}tools/assets/index.html`);
  await page.waitForFunction(() => window.ready, null, { timeout: 60000 });
  {
    const save = async (file, data) => { const bytes = Buffer.from(data, "base64"); await writeFile(`${out}/${file}`, bytes); return { file, bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") }; };
    const entry = { classification: "synthetic_demo", generator: "tools/assets/foods.js", files: [] };
    if (dish.model) {
      const m = await page.evaluate(([f, o]) => window.exportModel(f, o), [dish.food, dish.options]);
      entry.files.push(await save(`models/${dish.id}.glb`, m.glb), await save(`models/${dish.id}.usdz`, m.usdz));
      Object.assign(entry, { triangles: m.triangles, displayExtentM: m.extent, scale: "display_only" });
      const poster = { ...dish.view, width: 800, height: 800, zoom: 1.25, elevation: 25, azimuth: 30, transparent: true, lights: 50 };
      entry.files.push(await save(`images/${dish.id}-poster.webp`, await page.evaluate(([f, o, v]) => window.renderPhoto(f, o, v), [dish.food, dish.options, poster])));
    }
    if (!dish.options?.draft) entry.files.push(await save(`images/${dish.id}.webp`, await page.evaluate(([f, o, v]) => window.renderPhoto(f, o, v), [dish.food, dish.options, { width: 1200, height: 900, ...dish.view }])));
    manifest[dish.id] = entry;
    console.log(dish.id, entry.triangles ?? "", entry.files.map((f) => `${f.file} ${(f.bytes / 1e6).toFixed(2)}MB`).join(", "), `${((Date.now() - started) / 1000).toFixed(0)}s`);
    await writeFile(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  }
  await page.close();
}
await browser.close();
await server.close();
