/** Shared browser-test setup. tests/product_ui/e2e takes Playwright from here. */
import AxeBuilder from "@axe-core/playwright";
import { expect, test as base, type Page } from "@playwright/test";
import decode from "jsqr";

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
    const problems: string[] = [], reading: Promise<void>[] = [];
    page.on("pageerror", (error) => problems.push(`page error: ${error.message}`));
    page.on("console", (message) => {
      if (message.type() !== "error") return;
      if (message.text().includes("status=2152398850")) return; // Firefox: a font was still loading when the test left the page.
      // Firefox names an error object without its message, so the message is read from the object.
      reading.push(Promise.all(message.args().map((part) => part.evaluate((value: unknown) => (value instanceof Error ? value.message : "")).catch(() => ""))).then((parts) => { const text = [message.text(), ...parts].filter(Boolean).join(" "); if (!expectedErrors?.test(text)) problems.push(text); }));
    });
    await page.addInitScript((pace) => {
      const key = "menuar.product.demo.options";
      if (!localStorage.getItem(key)) localStorage.setItem(key, JSON.stringify({ speed: pace, latencyMs: 0 }));
    }, speed);
    await run(page);
    await Promise.all(reading);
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

/** Approving asks every question first. */
export async function approve(page: Page, button = "Approve") {
  await page.getByRole("button", { name: button, exact: button === "Approve" }).click();
  const dialog = page.getByRole("dialog", { name: /^Approve version/ });
  for (const row of await dialog.getByRole("group").all()) await row.getByText("Looks right", { exact: true }).click();
  await dialog.getByRole("button", { name: "Yes, approve it" }).click();
  await expect(dialog).toBeHidden();
}
/** What a decoder that knows nothing about the generator reads in a saved picture. `part` is a share of it: left, top, width, height. */
export async function readQr(page: Page, data: Buffer, type: string, part = [0, 0, 1, 1]): Promise<string | undefined> {
  const { width, height, pixels } = await page.evaluate(async ({ url, part: [x, y, w, h] }) => {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!, [across, down] = [image.naturalWidth * w!, image.naturalHeight * h!];
    canvas.width = 900;
    canvas.height = Math.round((900 * down) / across);
    pen.drawImage(image, image.naturalWidth * x!, image.naturalHeight * y!, across, down, 0, 0, canvas.width, canvas.height);
    const bytes = pen.getImageData(0, 0, canvas.width, canvas.height).data;
    let text = "";
    for (let at = 0; at < bytes.length; at += 0x8000) text += String.fromCharCode(...bytes.subarray(at, at + 0x8000));
    return { width: canvas.width, height: canvas.height, pixels: btoa(text) };
  }, { url: `data:${type};base64,${data.toString("base64")}`, part });
  return decode(new Uint8ClampedArray(Buffer.from(pixels, "base64")), width, height)?.data;
}
