import { parseAmount } from "./format";
import type { Page } from "./print";

/**
 * The card that lets the server estimate a real size. It holds one ArUco marker (OpenCV, DICT_4X4_50), which the engine finds by
 * itself. Only the markers written here can be drawn. tests/product_ui/server reads the printed file back with OpenCV.
 */
const MARKERS: Record<number, readonly string[]> = { 0: ["1011", "0101", "0011", "0010"] };
export const canDraw = (marker: number) => marker in MARKERS;
/** What the server accepts as the measured side, in millimetres. */
export const CARD_MM = [40, 60] as const;
export const readSide = (text: string) => { const side = parseAmount(text); return side && side >= CARD_MM[0] && side <= CARD_MM[1] ? side : null; };

const WIDTH = 210, HEIGHT = 297;
/** A4 with four equal cards. `words` are the title, the line for the measured side and what to do. */
export function sizeCards(marker: number, side: number, words: { title: string; measured: string; steps: string[] }, fonts = ""): Page {
  const cell = side / 6, [w, h] = [WIDTH / 2, HEIGHT / 2], left = (w - side) / 2, top = 34;
  const white = MARKERS[marker]!.flatMap((row, y) => [...row].flatMap((bit, x) => (bit === "1" ? [`M${left + (x + 1) * cell} ${top + (y + 1) * cell}h${cell}v${cell}h${-cell}z`] : []))).join("");
  const line = (text: string, y: number, size: number, family = "body", weight = 500) => `<text class="${family}" x="${w / 2}" y="${y}" font-size="${size}" font-weight="${weight}">${text}</text>`;
  const card = `${line(words.title, 17, 7, "display", 700)}<rect x="${left}" y="${top}" width="${side}" height="${side}"/><path d="${white}" fill="#fff"/>${line(words.measured, top + side + 17, 4.6, "body", 650)}${words.steps.map((text, i) => line(text, top + side + 27 + i * 5.6, 3.5)).join("")}`;
  const cards = [[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y]) => `<g transform="translate(${x! * w} ${y! * h})">${card}</g>`).join("");
  return { width: WIDTH, height: HEIGHT, spots: [], svg: `<svg xmlns="http://www.w3.org/2000/svg" width="${WIDTH}mm" height="${HEIGHT}mm" viewBox="0 0 ${WIDTH} ${HEIGHT}"><style>${fonts}text{text-anchor:middle}.display{font-family:"Bricolage Grotesque Variable","Segoe UI",sans-serif}.body{font-family:"Figtree Variable","Segoe UI",sans-serif}</style><rect width="${WIDTH}" height="${HEIGHT}" fill="#fff"/>${cards}<path d="M${w} 0V${HEIGHT}M0 ${h}H${WIDTH}" stroke="#999" stroke-width=".15" stroke-dasharray="2 2" fill="none"/></svg>` };
}
