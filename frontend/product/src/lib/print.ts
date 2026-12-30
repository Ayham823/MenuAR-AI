import { qrPath } from "./qr";

/** Sheets for printing, drawn as SVG in millimetres. The same drawing is shown, checked and saved. */
export const TEMPLATES = ["code", "tent", "cards", "stickers", "poster"] as const;
export type Template = (typeof TEMPLATES)[number];
export const BORDERS = ["none", "line", "frame"] as const;
export interface PrintLook { dark: string; light: string; border: (typeof BORDERS)[number]; heading: string; hint: string; monogram: string; address: boolean }
export interface PrintCode { url: string; title: string }
/** Where a code lies on its page, so that it can be read back. */
export interface Spot { url: string; x: number; y: number; size: number; turned: boolean }
export interface Page { width: number; height: number; svg: string; spots: Spot[] }

const A4 = [210, 297] as const;
const LAYOUT: Record<Template, { page: readonly [number, number]; columns: number; rows: number; code: number; text: number }> = {
  code: { page: [90, 118], columns: 1, rows: 1, code: 66, text: 6 },
  tent: { page: A4, columns: 1, rows: 2, code: 82, text: 9 },
  cards: { page: A4, columns: 2, rows: 2, code: 70, text: 7 },
  stickers: { page: A4, columns: 3, rows: 4, code: 43, text: 4.2 },
  poster: { page: A4, columns: 1, rows: 1, code: 140, text: 15 },
};
export const isSheet = (template: Template) => template !== "code";
/** Codes on one sheet. A table tent shows the same code on both sides. */
export const perPage = (template: Template) => (template === "tent" ? 1 : LAYOUT[template].columns * LAYOUT[template].rows);

const safe = (text: string) => text.replace(/[&<>"]/g, (sign) => `&#${sign.charCodeAt(0)};`);
/** SVG text has no line breaks. Widths are estimated, so a line keeps some room. */
export function wrap(text: string, room: number, size: number, most: number): string[] {
  const letters = Math.max(4, Math.floor(room / (size * 0.56))), lines: string[] = [];
  for (const word of text.trim().split(/\s+/).filter(Boolean)) {
    const last = lines.at(-1);
    if (last !== undefined && last.length + word.length < letters) lines[lines.length - 1] = `${last} ${word}`; else lines.push(word);
  }
  const kept = lines.slice(0, most).map((line) => (line.length > letters ? `${line.slice(0, letters - 1)}…` : line));
  if (lines.length > most) kept[most - 1] = `${kept[most - 1]!.slice(0, letters - 1)}…`;
  return kept;
}
function tile({ url, title }: PrintCode, look: PrintLook, [w, h]: readonly [number, number], code: number, text: number): { svg: string; x: number; y: number } {
  const { path, width } = qrPath(url), pad = Math.min(w, h) * 0.05, room = w - pad * 4, middle = w / 2, address = look.address ? url.replace(/^https?:\/\//, "") : "";
  const heading = wrap(look.heading, room, text, 1), name = wrap(title, room, text * 1.15, 2), hint = wrap(look.hint, room, text * 0.72, 2), link = address ? wrap(address, room, text * 0.5, 1) : [];
  const parts: string[] = [], mark = look.monogram && h - code > text * 9 ? text * 2.4 : 0;
  const tall = (lines: string[], size: number) => lines.length * size * 1.22;
  const total = (mark ? mark + text * 0.7 : 0) + tall(heading, text) + tall(name, text * 1.15) + text * 0.5 + code + text * 0.5 + tall(hint, text * 0.72) + tall(link, text * 0.5);
  let y = (h - total) / 2;
  const write = (lines: string[], size: number, weight: number, family = "display") => { for (const line of lines) { y += size * 1.22; parts.push(`<text class="${family}" x="${middle}" y="${(y - size * 0.3).toFixed(2)}" font-size="${size}" font-weight="${weight}">${safe(line)}</text>`); } };
  if (look.border !== "none") parts.push(`<rect x="${pad}" y="${pad}" width="${w - pad * 2}" height="${h - pad * 2}" rx="${pad * 1.1}" fill="none" stroke="${look.dark}" stroke-width="${look.border === "frame" ? Math.min(w, h) * 0.022 : 0.35}"/>`);
  if (mark) { parts.push(`<rect x="${middle - mark / 2}" y="${y}" width="${mark}" height="${mark}" rx="${mark * 0.28}" fill="${look.dark}"/><text class="display" x="${middle}" y="${y + mark * 0.64}" font-size="${mark * 0.42}" font-weight="700" style="fill:${look.light}">${safe(look.monogram)}</text>`); y += mark + text * 0.7; }
  write(heading, text, 600);
  write(name, text * 1.15, 750);
  y += text * 0.5;
  const at = { x: middle - code / 2, y };
  parts.push(`<g transform="translate(${at.x} ${at.y}) scale(${code / width})" shape-rendering="crispEdges"><rect width="${width}" height="${width}" fill="${look.light}"/><path d="${path}" fill="${look.dark}"/></g>`);
  y += code + text * 0.5;
  write(hint, text * 0.72, 550, "body");
  write(link, text * 0.5, 500, "body");
  return { svg: parts.join(""), ...at };
}
/** `fonts` is a style sheet with embedded fonts, so that a saved file looks the same on another computer. */
export function drawPages(template: Template, codes: PrintCode[], look: PrintLook, fonts = ""): Page[] {
  const { page: [width, height], columns, rows, code, text } = LAYOUT[template], each = perPage(template), cell = [width / columns, height / rows] as const, pages: Page[] = [];
  for (let start = 0; start < codes.length; start += each) {
    const items = codes.slice(start, start + each), slots = template === "tent" ? [items[0]!, items[0]!] : items, spots: Spot[] = [], parts: string[] = [];
    slots.forEach((item, index) => {
      const left = (index % columns) * cell[0], top = Math.floor(index / columns) * cell[1], drawn = tile(item, look, cell, code, text), turned = template === "tent" && index === 0;
      parts.push(`<g transform="translate(${left} ${top})${turned ? ` rotate(180 ${cell[0] / 2} ${cell[1] / 2})` : ""}">${drawn.svg}</g>`);
      spots.push({ url: item.url, size: code, turned, x: left + (turned ? cell[0] - drawn.x - code : drawn.x), y: top + (turned ? cell[1] - drawn.y - code : drawn.y) });
    });
    // Light lines show where to cut, and for the tent where to fold.
    for (let column = 1; column < columns; column++) parts.push(`<path d="M${column * cell[0]} 0V${height}" class="cut"/>`);
    for (let row = 1; row < rows; row++) parts.push(`<path d="M0 ${row * cell[1]}H${width}" class="cut"/>`);
    pages.push({ width, height, spots, svg: `<svg xmlns="http://www.w3.org/2000/svg" width="${width}mm" height="${height}mm" viewBox="0 0 ${width} ${height}"><style>${fonts}text{text-anchor:middle;fill:${look.dark}}.display{font-family:"Bricolage Grotesque Variable","Segoe UI",sans-serif}.body{font-family:"Figtree Variable","Segoe UI",sans-serif}.cut{stroke:#999;stroke-width:.15;stroke-dasharray:2 2;fill:none}</style><rect width="${width}" height="${height}" fill="${look.light}"/>${parts.join("")}</svg>` });
  }
  return pages;
}

const DPI = 300, dots = (mm: number) => Math.round((mm / 25.4) * DPI);
export async function rasterize(page: Page): Promise<HTMLCanvasElement> {
  const url = URL.createObjectURL(new Blob([page.svg], { type: "image/svg+xml" })), image = new Image(), canvas = document.createElement("canvas");
  try {
    image.src = url;
    await image.decode();
    canvas.width = dots(page.width);
    canvas.height = dots(page.height);
    canvas.getContext("2d", { willReadFrequently: true })!.drawImage(image, 0, 0, canvas.width, canvas.height);
    return canvas;
  } finally { URL.revokeObjectURL(url); }
}
/**
 * Reads every code back from the finished picture with a decoder that shares nothing with the generator.
 * It proves that the file is right. It says nothing about paper, glare or a certain phone.
 */
export async function readBack(page: Page, canvas: HTMLCanvasElement): Promise<boolean> {
  const { default: decode } = await import("jsqr"), pen = canvas.getContext("2d")!;
  return page.spots.every((spot) => { const side = dots(spot.size), area = pen.getImageData(dots(spot.x), dots(spot.y), side, side); return decode(area.data, side, side, { inversionAttempts: "dontInvert" })?.data === spot.url; });
}
export const toPng = (canvas: HTMLCanvasElement) => new Promise<Blob>((resolve, reject) => canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("PNG export failed"))), "image/png"));

/** A PDF with one lossless 300 dpi picture per page in its true size. Every font and script prints as it is shown. */
export async function toPdf(pages: { page: Page; canvas: () => Promise<HTMLCanvasElement> }[]): Promise<Blob> {
  const chunks: BlobPart[] = [], offsets: number[] = [], encoder = new TextEncoder(), points = (mm: number) => ((mm / 25.4) * 72).toFixed(2);
  let length = 0;
  const put = (part: Uint8Array<ArrayBuffer>) => { chunks.push(part); length += part.length; }, text = (value: string) => put(encoder.encode(value)), object = (id: number, body: string) => { offsets[id] = length; text(`${id} 0 obj\n${body}\nendobj\n`); };
  text("%PDF-1.4\n");
  object(1, "<</Type/Catalog/Pages 2 0 R>>");
  object(2, `<</Type/Pages/Count ${pages.length}/Kids[${pages.map((_, i) => `${3 + i * 3} 0 R`).join(" ")}]>>`);
  for (const [index, { page, canvas }] of pages.entries()) {
    const id = 3 + index * 3, sheet = await canvas(), { data } = sheet.getContext("2d")!.getImageData(0, 0, sheet.width, sheet.height), rgb = new Uint8Array(sheet.width * sheet.height * 3), [w, h] = [points(page.width), points(page.height)];
    for (let from = 0, to = 0; from < data.length; from += 4) { rgb[to++] = data[from]!; rgb[to++] = data[from + 1]!; rgb[to++] = data[from + 2]!; }
    const packed = new Uint8Array(await new Response(new Blob([rgb]).stream().pipeThrough(new CompressionStream("deflate"))).arrayBuffer()), draw = `q ${w} 0 0 ${h} 0 0 cm /I Do Q`;
    object(id, `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${w} ${h}]/Resources<</XObject<</I ${id + 1} 0 R>>>>/Contents ${id + 2} 0 R>>`);
    offsets[id + 1] = length;
    text(`${id + 1} 0 obj\n<</Type/XObject/Subtype/Image/Width ${sheet.width}/Height ${sheet.height}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/FlateDecode/Length ${packed.length}>>\nstream\n`);
    put(packed);
    text("\nendstream\nendobj\n");
    object(id + 2, `<</Length ${draw.length}>>\nstream\n${draw}\nendstream`);
    sheet.width = 0; // Frees the picture at once on phones.
  }
  const start = length, size = 3 + pages.length * 3;
  text(`xref\n0 ${size}\n0000000000 65535 f \n${offsets.slice(1).map((offset) => `${String(offset).padStart(10, "0")} 00000 n \n`).join("")}trailer\n<</Size ${size}/Root 1 0 R>>\nstartxref\n${start}\n%%EOF\n`);
  return new Blob(chunks, { type: "application/pdf" });
}
