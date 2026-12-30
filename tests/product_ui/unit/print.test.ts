import { describe, expect, it } from "../../../frontend/product/testing/unit";
import { drawPages, perPage, TEMPLATES, wrap, type PrintLook } from "../../../frontend/product/src/lib/print";
import { MIN_CONTRAST, qrContrast } from "../../../frontend/product/src/lib/qr";
import { canDraw, readSide } from "../../../frontend/product/src/lib/sizeCard";

const look: PrintLook = { dark: "#23101f", light: "#ffffff", border: "line", heading: 'Tom & "Jerry" <Grill>', hint: "Scan me", monogram: "TJ", address: true };
const codes = (n: number) => Array.from({ length: n }, (_, i) => ({ url: `https://menu.example/m/x/${i}`, title: `Dish ${i}` }));

describe("print sheets", () => {
  it.each(TEMPLATES)("%s keeps every code on the page and is valid SVG", (template) => {
    const count = perPage(template) + 1, pages = drawPages(template, codes(count), look);
    expect(pages).toHaveLength(2);
    expect(pages.flatMap((page) => page.spots.map((spot) => spot.url)).filter((url, i, all) => all.indexOf(url) === i)).toHaveLength(count);
    for (const { svg, spots, width, height } of pages) {
      expect(new DOMParser().parseFromString(svg, "image/svg+xml").querySelector("parsererror")).toBeNull();
      for (const spot of spots) { expect(Math.min(spot.x, spot.y)).toBeGreaterThan(0); expect(spot.x + spot.size).toBeLessThan(width); expect(spot.y + spot.size).toBeLessThan(height); }
    }
  });
  it("prints long texts in the room it has", () => {
    expect(wrap("Slow roasted beetroot with goat cheese and walnuts", 40, 5, 2)).toEqual(["Slow roasted", "beetroot with…"].map((line) => expect.stringMatching(new RegExp(`^${line.slice(0, 4)}`))));
    expect(wrap("", 40, 5, 2)).toEqual([]);
  });
});
describe("contrast", () => {
  it("knows good, weak and inverted colours", () => {
    expect(qrContrast("#000000", "#ffffff")).toBeCloseTo(21, 1);
    expect(qrContrast("#d9a066", "#ffffff")).toBeLessThan(MIN_CONTRAST);
    expect(qrContrast("#ffffff", "#000000")).toBeLessThan(0);
  });
});

describe("size card", () => {
  it.each([["50", 50], [" 49,5 ", 49.5], ["40", 40], ["60", 60], ["39.9", null], ["61", null], ["5", null], ["", null], ["five", null]])("reads a measured side of %j as %j", (text, side) => expect(readSide(text)).toBe(side));
  it("draws only the marker it knows", () => { expect([canDraw(0), canDraw(1)]).toEqual([true, false]); });
});
