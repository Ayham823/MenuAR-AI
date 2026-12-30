import { describe, expect, it } from "../../../frontend/product/testing/unit";
import { chooseAr, type ArEnvironment } from "../../../frontend/product/src/lib/ar";
import { initials, money, parsePrice, slugify } from "../../../frontend/product/src/lib/format";
import { qrSvg } from "../../../frontend/product/src/lib/qr";
import { publishIssues, trustedSize } from "../../../frontend/product/src/lib/rules";
import { seed } from "../../../frontend/product/src/services/mock/seed";
import type { ModelVersion } from "../../../frontend/product/src/contracts/types";

describe("true size", () => {
  // Invented numbers for this test only. No real dish was measured.
  const measured: ModelVersion = {
    ...seed().models[0]!,
    assets: { ...seed().models[0]!.assets, scale: "metric" },
    measurement: { status: "verified", reference: "test marker sheet", dimensionsM: { value: [0.2, 0.2, 0.08], knowledge: "measured" } },
  };
  it("is claimed only when the file, scale, reference and dimensions all hold", () => {
    expect(trustedSize(measured)).toEqual([0.2, 0.2, 0.08]);
    const broken: [string, ModelVersion][] = [
      ["display-only file", { ...measured, assets: { ...measured.assets, scale: "display_only" } }],
      ["estimated scale", { ...measured, measurement: { ...measured.measurement, status: "estimated" } }],
      ["no calibration", { ...measured, measurement: { ...measured.measurement, status: "needs_calibration" } }],
      ["no reference", { ...measured, measurement: { ...measured.measurement, reference: null } }],
      ["inferred dimensions", { ...measured, measurement: { ...measured.measurement, dimensionsM: { value: [0.2, 0.2, 0.08], knowledge: "inferred" } } }],
      ["missing dimensions", { ...measured, measurement: { ...measured.measurement, dimensionsM: { value: null, knowledge: "measured" } } }],
      ["zero side", { ...measured, measurement: { ...measured.measurement, dimensionsM: { value: [0.2, 0, 0.08], knowledge: "measured" } } }],
    ];
    for (const [why, model] of broken) expect(trustedSize(model), why).toBeNull();
  });
  it("is never claimed for a demo model", () => {
    for (const model of seed().models) { expect(trustedSize(model)).toBeNull(); expect(model.provenance).toBe("synthetic_demo"); }
  });
});

describe("publishing rules", () => {
  const dish = seed().dishes[0]!;
  it("blocks a dish without a price or a confirmed allergen list", () => {
    const blocking = (change: object) => publishIssues({ ...dish, ...change }).filter((i) => i.blocking).map((i) => i.issue);
    expect(blocking({})).toEqual([]);
    expect(blocking({ priceMinor: 0 })).toEqual(["no_price"]);
    expect(blocking({ allergensConfirmed: false })).toEqual(["allergens_unconfirmed"]);
  });
  it("only advises a photo and a model", () => {
    expect(publishIssues({ ...dish, images: [], approvedModelId: null })).toEqual([{ issue: "no_image", blocking: false }, { issue: "no_model", blocking: false }]);
  });
});

describe("AR path", () => {
  const phone: ArEnvironment = { userAgent: "", touchPoints: 5, secure: true, quickLook: false, immersiveAr: false };
  const android = "Mozilla/5.0 (Linux; Android 16; Pixel 9) Chrome/143.0 Mobile Safari/537.36", iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 19_0 like Mac OS X) Version/19.0 Mobile Safari/604.1";
  it.each<[string, Partial<ArEnvironment>, boolean, string | null, string | null]>([
    ["iPhone Safari", { userAgent: iphone, quickLook: true }, true, "quick-look", null],
    ["iPhone without a USDZ file", { userAgent: iphone, quickLook: true }, false, null, "no_usdz"],
    ["iPhone in another browser", { userAgent: iphone }, true, null, "ios_browser"],
    ["iPad that reports a Mac", { userAgent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", quickLook: true }, true, "quick-look", null],
    ["Android with WebXR", { userAgent: android, immersiveAr: true }, true, "webxr", null],
    ["Android without WebXR", { userAgent: android }, true, "scene-viewer", null],
    ["Android over http", { userAgent: android, secure: false, immersiveAr: true }, true, null, "insecure"],
    ["Android Firefox", { userAgent: "Mozilla/5.0 (Android 16; Mobile; rv:146.0) Gecko/146.0 Firefox/146.0" }, true, null, "unsupported"],
    ["a computer", { userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", touchPoints: 0 }, true, null, "desktop"],
    ["a headset", { userAgent: "Mozilla/5.0 (X11; Linux x86_64) OculusBrowser/40", immersiveAr: true }, true, "webxr", null],
  ])("%s", (_, env, usdz, path, block) => { expect(chooseAr({ ...phone, ...env }, { usdz })).toEqual({ path, block }); });
});

describe("formats", () => {
  it("keeps prices in whole cents", () => {
    expect([parsePrice("12.5"), parsePrice("12,50"), parsePrice(" 7 "), parsePrice("0.07")]).toEqual([1250, 1250, 700, 7]);
    for (const bad of ["", "-1", "1.234", "1e3", "abc", "1 000"]) expect(parsePrice(bad), bad).toBeNull();
    expect(money(1650, "USD")).toBe("$16.50");
  });
  it("makes link-safe names", () => {
    expect(slugify("  Café Zoë & Sons ")).toBe("cafe-zoe-sons");
    expect(slugify("مطعم")).toBe("");
    expect(initials("copper fig kitchen")).toBe("CF");
  });
});

describe("QR file", () => {
  it("is a standalone SVG document with a four-module quiet zone", () => {
    const text = qrSvg("https://menu.example/m/copper-fig"), doc = new DOMParser().parseFromString(text, "image/svg+xml"), root = doc.documentElement;
    expect(doc.querySelector("parsererror")).toBeNull();
    expect(root.namespaceURI).toBe("http://www.w3.org/2000/svg");
    expect([root.getAttribute("width"), root.getAttribute("height")]).toEqual(["1024", "1024"]);
    const side = Number(root.getAttribute("viewBox")!.split(" ")[2]), cells = [...text.matchAll(/M(\d+) (\d+)h1/g)].flatMap((m) => [Number(m[1]), Number(m[2])]);
    expect(Math.min(...cells)).toBe(4);
    expect(Math.max(...cells)).toBe(side - 5);
  });
});
