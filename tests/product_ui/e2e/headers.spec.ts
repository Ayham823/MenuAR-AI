import { readFile } from "node:fs/promises";
import { DISH, expect, id, signIn, test, viewerReady } from "../../../frontend/product/testing/e2e";

/** The headers docs/product-ui/INTEGRATION.md asks the server to send. This proves the app works under them. */
test("the app works under the documented headers and loads nothing from other hosts", async ({ page, baseURL, browserName }) => {
  const text = await readFile("../../docs/product-ui/INTEGRATION.md", "utf8");
  const headers = Object.fromEntries([...text.matchAll(/^((?:Content-Security|Permissions)-Policy|X-Frame-Options): (.+)$/gm)].map((m) => [m[1]!, m[2]!.trim()]));
  expect(Object.keys(headers)).toHaveLength(3);
  const outside: string[] = [];
  page.on("request", (request) => { if (/^(https?|wss?):/.test(request.url()) && !request.url().startsWith(baseURL!)) outside.push(request.url()); });
  await page.route("**/*", async (route) => {
    if (route.request().resourceType() !== "document") return route.continue();
    const response = await route.fetch();
    await route.fulfill({ response, headers: { ...response.headers(), ...headers } });
  });
  await signIn(page, `/studio/models/${id(1026)}`);
  await viewerReady(page);
  await page.goto("/studio/publish");
  await expect(page.locator(".qr svg")).toBeVisible();
  await page.goto("/studio/print");
  await expect(page.getByText("Every code on this page was read back correctly")).toBeVisible();
  await page.goto("/studio/preview");
  await expect(page.frameLocator("iframe").getByRole("heading", { level: 1 })).toBeVisible();
  if (browserName !== "webkit") { // Playwright's WebKit has no camera interface.
    await page.goto(`/capture/${id(773)}`);
    await page.getByRole("button", { name: "Resume" }).click();
    await page.getByText("Manual", { exact: true }).click(); // One view is left. By itself the demo would take it and close the camera.
    await page.getByText("This device's camera").click();
    await expect.poll(() => page.locator("video").evaluate((video: HTMLVideoElement) => video.videoWidth)).toBeGreaterThan(0);
  }
  await page.goto(`/m/copper-fig/${DISH.margherita}`);
  await viewerReady(page);
  expect(outside).toEqual([]);
});
