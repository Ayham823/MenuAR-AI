/**
 * The printed sheet `menuar-sheet-v1`, as capture/sheet.py describes it. Millimetres, origin in the middle of the sheet,
 * x to the right, y towards the top of the page, z up. tests/product_ui/unit/sheet.test.ts compares both files.
 */
export const SHEET = { version: "menuar-sheet-v1", width: 420, height: 297, marker: 25, minMarkers: 6 } as const;
/** Inner 4 x 4 squares of OpenCV's DICT_4X4_50, row by row, white is 1. */
const BITS = [46386, 3994, 13101, 39238, 21662, 31181, 40494, 50418, 65242, 53078, 63889, 4519, 3767, 10767, 9393, 9790, 18021, 26112, 27742, 30383, 34443, 45099, 52437, 56706, 65095, 38001, 44260, 42324, 8483, 13423, 17429, 22450, 40655, 61643, 2222, 2345, 6261, 1279, 3574, 7258, 5912, 10792, 12940, 14514, 9448, 12011, 11583, 19300, 20526, 20499];

const centres = new Map<number, readonly [number, number]>();
for (let row = 0; row < 8; row++) for (const x of [-190, -156, -122, -88, -54, -20, 20, 54, 88, 122, 156, 190]) {
  const y = -128.5 + (row * 257) / 7;
  if (Math.abs(y) > 128 || Math.abs(x) > 150) centres.set(centres.size + 1, [x, y]);
}
centres.set(49, [25, 0]);
export const CENTRES: ReadonlyMap<number, readonly [number, number]> = centres;
/** Printed corners, from the top left clockwise. */
export function cornersOf(marker: number): [number, number][] {
  const [x, y] = centres.get(marker)!, h = SHEET.marker / 2;
  return [[x - h, y + h], [x + h, y + h], [x + h, y - h], [x - h, y - h]];
}

const ones = (n: number) => { let count = 0; for (; n; n &= n - 1) count++; return count; };
/** The same squares seen after the paper was turned a quarter clockwise. */
const turned = (bits: number) => { let out = 0; for (let r = 0; r < 4; r++) for (let c = 0; c < 4; c++) if (bits & (1 << (15 - (4 * (3 - c) + r)))) out |= 1 << (15 - (4 * r + c)); return out; };
/** The marker, and how many quarter turns clockwise it is away from upright. One wrong square is forgiven, because any two markers differ in at least four. */
export function decode(bits: number): { id: number; turns: number } | null {
  for (let turns = 0, seen = bits; turns < 4; turns++) {
    const id = BITS.findIndex((code) => ones(code ^ seen) <= 1);
    if (id >= 0) return { id, turns: (4 - turns) % 4 };
    seen = turned(seen);
  }
  return null;
}
export const patternOf = (id: number) => BITS[id]!;
