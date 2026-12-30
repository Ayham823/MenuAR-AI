import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, it } from "../../../frontend/product/testing/unit";
import { seed } from "../../../frontend/product/src/services/mock/seed";

const demo = resolve(process.cwd(), "public/demo");
interface Entry { classification: string; files: { file: string; bytes: number; sha256: string }[] }
const manifest = JSON.parse(readFileSync(`${demo}/manifest.json`, "utf8")) as Record<string, Entry>;

it("ships only synthetic samples that match their recorded hashes", () => {
  for (const [name, entry] of Object.entries(manifest)) {
    expect(entry.classification, name).toBe("synthetic_demo");
    for (const { file, bytes, sha256 } of entry.files) {
      const data = readFileSync(`${demo}/${file}`);
      expect(data.length, file).toBe(bytes);
      expect(createHash("sha256").update(data).digest("hex"), file).toBe(sha256);
      if (file.endsWith(".glb")) expect(data.toString("latin1", 0, 4), file).toBe("glTF");
      if (file.endsWith(".usdz")) expect([data.toString("latin1", 0, 2), data.readUInt16LE(8)], `${file} is an uncompressed zip`).toEqual(["PK", 0]);
    }
  }
});
it("has every file the demo menu names", () => {
  const { dishes, models } = seed(), urls = [...dishes.flatMap((d) => d.images.map((i) => i.url)), ...models.flatMap((m) => [m.assets.glbUrl, m.assets.usdzUrl!, m.assets.posterUrl!])];
  for (const url of urls) expect(existsSync(`${demo}/${url.split("/demo/")[1]}`), url).toBe(true);
});
