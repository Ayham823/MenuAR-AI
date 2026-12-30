import { expect, it } from "../../../frontend/product/testing/unit";
import { t } from "../../../frontend/product/src/i18n";
import { en } from "../../../frontend/product/src/i18n/en";

it("has English wording for every key", () => {
  for (const [key, entry] of Object.entries(en)) for (const text of typeof entry === "string" ? [entry] : Object.values(entry)) {
    expect(text.trim(), key).not.toBe("");
    expect(/^[\x20-\x7e×…]+$/.test(text), `${key}: ${text}`).toBe(true);
  }
});
it("fills values and picks the plural", () => {
  expect(t("menu.dishCount", { count: 1 })).toBe("1 dish");
  expect(t("menu.dishCount", { count: 0 })).toBe("0 dishes");
  expect(t("field.required", { field: "Name" })).toBe("Name is required");
});
