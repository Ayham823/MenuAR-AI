import { DISH, expect, signIn, test, type Page } from "../../../frontend/product/testing/e2e";

test("categories can be added, renamed, moved and deleted, but not while in use", async ({ page }) => {
  await signIn(page, "/studio/menu");
  await page.getByRole("button", { name: "Edit categories" }).click();
  const drawer = page.getByRole("dialog", { name: "Categories" }), names = drawer.locator("li strong");
  await drawer.getByLabel("Category name").fill("pizza");
  await drawer.getByRole("button", { name: "Add category" }).click();
  await expect(drawer.getByText("You already have a category with this name.")).toBeVisible();
  await drawer.getByLabel("Category name").fill("Soups");
  await drawer.getByRole("button", { name: "Add category" }).click();
  await expect(names).toHaveText(["Burgers", "Pizza", "From the sea", "Brunch and sweets", "Drinks", "Soups"]);
  await drawer.getByRole("button", { name: "Move Soups up" }).click();
  await expect(names.nth(4)).toHaveText("Soups");
  await drawer.getByRole("button", { name: "Rename Soups" }).click();
  await drawer.locator("li input").fill("Warm soups");
  await drawer.getByRole("button", { name: "Save changes" }).click();
  await expect(names.nth(4)).toHaveText("Warm soups");
  await drawer.getByRole("button", { name: "Delete Pizza" }).click();
  await expect(drawer.getByRole("alert")).toContainText("Move or delete the dishes in this category first.");
  await drawer.getByRole("button", { name: "Delete Warm soups" }).click();
  await expect(names).toHaveCount(5);
});

test("the dish form checks its fields and warns before losing changes", async ({ page }) => {
  await signIn(page, "/studio/dishes/new");
  await page.getByRole("button", { name: "Create dish" }).click();
  await expect(page.getByText("Name is required")).toBeVisible();
  await page.getByLabel("Name").fill("Tomato Soup");
  for (const bad of ["0", "-3", "4.999", "free"]) {
    await page.getByLabel("Price").fill(bad);
    await page.getByRole("button", { name: "Create dish" }).click();
    await expect(page.getByText("Enter a price above zero, like 12.50"), bad).toBeVisible();
  }
  await page.getByRole("link", { name: "Overview" }).click();
  await page.getByRole("dialog", { name: "Leave without saving?" }).getByRole("button", { name: "Keep editing" }).click();
  await expect(page.getByLabel("Name")).toHaveValue("Tomato Soup");
  await page.getByRole("link", { name: "Overview" }).click();
  await page.getByRole("button", { name: "Leave", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Good to see you" })).toBeVisible();
});

test("editing allergens asks for a new confirmation", async ({ page }) => {
  await signIn(page, `/studio/dishes/${DISH.burger}`);
  const confirm = page.getByLabel("I checked this list, and it is complete");
  await expect(confirm).toBeChecked();
  await page.getByText("Mustard", { exact: true }).click();
  await expect(confirm).not.toBeChecked();
  await confirm.check();
  await page.getByLabel("Price").fill("17,25");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Changes saved").first()).toBeVisible();
  await page.goto(`/m/copper-fig/${DISH.burger}`);
  await expect(page.getByText("$17.25")).toBeVisible();
  await expect(page.getByText("Mustard")).toBeVisible();
});

test("search, status and availability", async ({ page }) => {
  await signIn(page, "/studio/menu");
  await page.getByLabel("Search dishes").fill("salmon");
  await expect(page.locator(".table tbody tr")).toHaveCount(3);
  await page.getByLabel("Status").selectOption("soldout");
  await expect(page.locator(".table tbody tr")).toHaveCount(1);
  await page.getByRole("switch", { name: "Available to order: Classic Salmon Maki" }).click();
  await expect(page.getByText("No dish matches")).toBeVisible();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await expect(page.locator(".table tbody tr")).toHaveCount(12);
});

test("photos: wrong type, upload, new cover, remove", async ({ page }) => {
  await signIn(page, `/studio/dishes/${DISH.burger}?tab=photos`);
  const input = page.getByTestId("photo-input");
  await input.setInputFiles({ name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("text") });
  await expect(page.getByRole("alert")).toContainText("Choose a JPEG, PNG or WebP picture.");
  await input.setInputFiles({ name: "broken.png", mimeType: "image/png", buffer: Buffer.from("not a picture") });
  await expect(page.getByRole("alert")).toContainText("Choose a JPEG, PNG or WebP picture.");
  await input.setInputFiles("public/demo/images/pizza.webp");
  await expect(page.locator(".photo")).toHaveCount(2);
  await page.getByRole("button", { name: "Make cover" }).click();
  await expect(page.locator(".photo img").first()).toHaveAttribute("src", /^data:image\/webp/);
  await page.getByRole("button", { name: "Remove photo" }).first().click();
  await expect(page.locator(".photo")).toHaveCount(1);
});

test("a deleted dish disappears everywhere", async ({ page }) => {
  await signIn(page, `/studio/dishes/${DISH.burger}`);
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("dialog", { name: "Delete Copper Fig Burger?" }).getByRole("button", { name: "Delete" }).click();
  await expect(page.getByText("11 dishes")).toBeVisible();
  await page.goto(`/m/copper-fig/${DISH.burger}`);
  await expect(page.getByText("This dish is no longer on the menu")).toBeVisible();
});

test("a failed request offers another try", async ({ page }) => {
  await signIn(page, "/studio/settings");
  await page.getByRole("button", { name: "Fail the next page load" }).click();
  await page.goto("/studio/menu");
  await expect(page.getByRole("alert")).toContainText("This didn't load");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("12 dishes")).toBeVisible();
});

const row = (page: Page, name: string) => page.locator(".table tbody tr").filter({ hasText: name });
test("several dishes change at once, and a dish that is not ready stays hidden", async ({ page }) => {
  await signIn(page, "/studio/menu?status=hidden");
  await page.getByLabel("Select Dark Chocolate Donuts").check();
  await expect(page.getByRole("button", { name: "Show to guests" })).toBeDisabled(); // Its allergens are not confirmed.
  await page.goto("/studio/menu");
  await page.getByLabel("Category").selectOption({ label: "Pizza" });
  await page.getByLabel("Select all").check();
  await page.getByRole("button", { name: "Sold out" }).click();
  await expect(page.getByText("2 dishes changed")).toBeVisible();
  await expect(page.getByRole("switch", { name: "Available to order: Funghi" })).not.toBeChecked();
  await page.getByLabel("Select Funghi").check();
  await page.getByLabel("Move to category").selectOption({ label: "Drinks" });
  await expect(row(page, "Funghi")).toHaveCount(0);
  await page.getByLabel("Select Margherita").check();
  await page.getByRole("button", { name: "Hide", exact: true }).click();
  await expect(row(page, "Margherita")).toContainText("Hidden");
  await page.goto("/m/copper-fig");
  await expect(page.getByRole("region", { name: "Drinks" })).toContainText("Funghi");
  await expect(page.getByText("Margherita")).toHaveCount(0);
});

test("a copy starts hidden, without photos, model or confirmed allergens", async ({ page }) => {
  await signIn(page, "/studio/menu");
  await page.getByRole("button", { name: "Duplicate Copper Fig Burger" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Copy of Copper Fig Burger" })).toBeVisible();
  await expect(page.getByLabel("I checked this list, and it is complete")).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Show to guests" })).toBeDisabled();
  await page.goto("/studio/menu?status=gaps");
  await expect(row(page, "Copy of")).toContainText("Missing: confirmed allergens, photo");
  await expect(row(page, "Copy of")).toContainText("No 3D yet");
});

test("the publish page says what is missing", async ({ page }) => {
  await signIn(page, "/studio/publish");
  const list = page.locator(".ready li");
  await expect(list.filter({ hasText: "Public address set" })).toContainText("Needed");
  await expect(list.filter({ hasText: "Menu published" })).toContainText("Done");
  await list.filter({ hasText: "Photo for every dish" }).getByRole("link").click();
  await expect(row(page, "Mint Lemonade")).toContainText("Missing: photo");
});
