// Screenshots for a visual check: node tools/shots.mjs <outDir> <width> <path> [<path> ...]
import { chromium } from "@playwright/test";
const [out, width, ...paths] = process.argv.slice(2), base = process.env.PRODUCT_URL ?? "http://127.0.0.1:5180";
const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: Number(width), height: Number(width) < 800 ? 844 : 900 }, hasTouch: Number(width) < 800, deviceScaleFactor: Number(process.env.SCALE ?? 1) });
await context.addInitScript(() => localStorage.setItem("menuar.product.demo.options", JSON.stringify({ latencyMs: 0 })));
const first = await context.newPage();
await first.goto(`${base}/sign-in`);
await first.getByRole("button", { name: "Fill in demo details" }).click();
await first.getByRole("button", { name: "Sign in", exact: true }).click();
await first.getByRole("heading", { name: "Good to see you" }).waitFor();
await Promise.all(paths.map(async (path) => {
  const page = await context.newPage();
  page.on("console", (m) => { if (["error", "warning"].includes(m.type())) console.log(path, m.type(), m.text().slice(0, 300)); });
  page.on("pageerror", (e) => console.log(path, "pageerror", e.message));
  await page.goto(`${base}/${path === "." ? "" : path}`);
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.locator('.viewer[data-phase="ready"]').first().waitFor({ timeout: 20000 }).catch(() => {});
  await page.waitForTimeout(500);
  const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  if (wide > 0) console.log(path, "overflows by", wide);
  await page.screenshot({ path: `${out}/${width}-${path.replace(/\W+/g, "_") || "home"}.png`, fullPage: process.env.FULL !== "0" });
}));
await browser.close();
