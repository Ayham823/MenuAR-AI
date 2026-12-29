import { expect, test, viewerReady } from "../../../frontend/product/testing/e2e";

test.use({ speed: 40 });
test("a new restaurant goes from sign-up to a dish guests can turn around", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/sign-up");
  await page.getByLabel("Your name").fill("Test Owner");
  await page.getByLabel("Email").fill("new@example.com");
  await page.getByLabel("Password").fill("demo-only-1");
  await page.getByRole("button", { name: "Create account" }).click();

  await page.getByLabel("Restaurant name").fill("North Table");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("radio", { name: "Ember" }).check();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByText("Pizza", { exact: true }).click();
  await page.getByRole("button", { name: "Open my workspace" }).click();
  await expect(page.getByText("Your menu is not published")).toBeVisible();

  await page.goto("/m/north-table");
  await expect(page.getByText("This menu isn't available")).toBeVisible();

  await page.goto("/studio/dishes/new");
  await page.getByLabel("Name").fill("House Pizza");
  await page.getByLabel("Price").fill("13.50");
  await page.getByLabel("Category").selectOption({ label: "Pizza" });
  await page.getByText("Gluten", { exact: true }).click();
  await page.getByLabel("I checked this list, and it is complete").check();
  await page.getByRole("button", { name: "Create dish" }).click();
  await page.getByTestId("photo-input").setInputFiles("public/demo/images/pizza.webp");
  await expect(page.locator(".photo")).toHaveCount(1);

  await page.getByRole("link", { name: "3D model", exact: true }).click();
  await page.getByRole("button", { name: "Start capture" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Start capture" }).click();
  await expect(page.getByRole("heading", { name: "Get the dish ready" })).toBeVisible();
  await page.getByRole("button", { name: "Start capture" }).click();
  await expect(page.getByRole("heading", { name: "Capture complete" })).toBeVisible({ timeout: 45_000 });
  await page.getByRole("button", { name: "Build 3D model" }).click();
  await page.getByRole("link", { name: "Review model" }).click();
  await viewerReady(page);
  await expect(page.getByText("Synthetic sample")).toBeVisible();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("On the menu")).toBeVisible();

  await page.goto("/studio/publish");
  await expect(page.getByRole("button", { name: "Publish menu" })).toBeDisabled();
  await page.getByRole("switch", { name: "Show to guests: House Pizza" }).click();
  await page.getByRole("button", { name: "Publish menu" }).click();
  await expect(page.getByText("Your menu is live")).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/m/north-table");
  await page.getByRole("link", { name: /House Pizza/ }).click();
  await expect(page.getByText("$13.50")).toBeVisible();
  await viewerReady(page);
  await expect(page.getByText("This dish hasn't been measured.")).toBeVisible();
});
