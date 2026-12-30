import { expect, signIn, test } from "../../../frontend/product/testing/e2e";

test("sign-in says it is a demo and checks its fields", async ({ page }) => {
  await page.goto("/sign-in");
  await expect(page.getByText("protects nothing")).toBeVisible();
  await page.getByLabel("Email").fill("not-an-email");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByText("Enter an email address like name@example.com")).toBeVisible();
  await expect(page.getByText("Use at least 8 characters")).toBeVisible();
  await expect(page.getByLabel("Email")).toBeFocused();
  await expect(page.getByLabel("Email")).toHaveAttribute("aria-invalid", "true");
});

test("studio pages ask for sign-in, then return to the page", async ({ page }) => {
  await page.goto("/studio/models");
  await expect(page).toHaveURL(/sign-in\?next=%2Fstudio%2Fmodels/);
  await page.getByRole("button", { name: "Fill in demo details" }).click();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "3D models" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Let guests see the dish" })).toBeVisible();
  await page.goto("/studio");
  await expect(page).toHaveURL(/sign-in/);
});

test("sign-in never sends people to another site", async ({ page }) => {
  await page.goto("/sign-in?next=https%3A%2F%2Fevil.example%2Fstudio");
  await page.getByRole("button", { name: "Fill in demo details" }).click();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Good to see you" })).toBeVisible();
  expect(new URL(page.url()).hostname).toBe("127.0.0.1");
});

test("profile and branding changes reach the guest menu", async ({ page }) => {
  await signIn(page, "/studio/restaurant");
  await page.getByLabel("Restaurant name").fill("");
  await page.getByLabel("Menu address").fill("Bad Address!");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Restaurant name is required")).toBeVisible();
  await expect(page.getByText("Use lowercase letters, numbers and dashes")).toBeVisible();
  await page.getByLabel("Restaurant name").fill("Basil House");
  await page.getByLabel("Menu address").fill("basil-house");
  await page.getByRole("radio", { name: "Basil" }).check();
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Changes saved")).toBeVisible();
  await page.goto("/m/basil-house");
  await expect(page.getByRole("heading", { level: 1, name: "Basil House" })).toBeVisible();
  await expect(page.locator(".guest")).toHaveAttribute("data-theme", "basil");
});

test("demo data can be reset", async ({ page }) => {
  await signIn(page, "/studio/restaurant");
  await page.getByLabel("Restaurant name").fill("Changed");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.locator(".studio-side").getByText("Changed")).toBeVisible();
  await page.goto("/studio/settings");
  await page.getByRole("button", { name: "Reset demo data" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Reset demo data" }).click();
  await expect(page.locator(".studio-side").getByText("Copper Fig Kitchen")).toBeVisible();
});
