/** Shared browser-test setup. tests/product_ui/e2e takes Playwright from here. */
import AxeBuilder from "@axe-core/playwright";
import { expect, test as base, type Page } from "@playwright/test";

export { devices, expect, type Page } from "@playwright/test";
export const id = (n: number) => n.toString(16).padStart(32, "0");
export const DISH = { burger: id(257), doubleBurger: id(258), margherita: id(259), funghi: id(260), bowl: id(262), pancakes: id(264), donuts: id(267), lemonade: id(268) };
export const VIEWPORTS = [[360, 740], [390, 844], [430, 932], [768, 1024], [1440, 900]] as const;

interface Fixtures {
  /** Simulation pace. 1 is what a person sees. */
  speed: number;
  /** Console errors a test causes on purpose. */
  expectedErrors: RegExp | null;
}
export const test = base.extend<Fixtures>({
  speed: [12, { option: true }],
  expectedErrors: [null, { option: true }],
  page: async ({ page, speed, expectedErrors }, run) => {
    const problems: string[] = [];
    page.on("pageerror", (error) => problems.push(`page error: ${error.message}`));
    page.on("console", (message) => { if (message.type() === "error" && !expectedErrors?.test(message.text())) problems.push(message.text()); });
    await page.addInitScript((pace) => {
      const key = "menuar.product.demo.options";
      if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify({ speed: pace, latencyMs: 0 }));
    }, speed);
    await run(page);
    expect(problems, "console and page errors").toEqual([]);
  },
});

export async function signIn(page: Page, path = "/studio") {
  await page.goto(`/sign-in?next=${encodeURIComponent(path)}`);
  await page.getByRole("button", { name: "Fill in demo details" }).click();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).not.toHaveURL(/sign-in/);
}
export const viewerReady = (page: Page) => expect(page.locator(".viewer").first()).toHaveAttribute("data-phase", "ready", { timeout: 25_000 });

/** WCAG 2.2 A and AA findings, as short lines. The cast bridges two copies of the same Playwright types. */
export async function accessibilityIssues(page: Page) {
  const { violations } = await new AxeBuilder({ page: page as never }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).exclude("model-viewer").exclude("iframe").analyze();
  return violations.map((v) => `${v.id}: ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
}
export const overflow = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
