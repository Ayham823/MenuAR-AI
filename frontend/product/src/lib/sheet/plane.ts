/** Small linear algebra for one flat sheet. Matrices are row by row. */
export type Point = readonly [number, number];

/** Solves A x = b in place, with pivoting. Null when it has no single answer. */
export function solve(a: number[][], b: number[]): number[] | null {
  const n = b.length;
  for (let i = 0; i < n; i++) {
    let best = i;
    for (let r = i + 1; r < n; r++) if (Math.abs(a[r]![i]!) > Math.abs(a[best]![i]!)) best = r;
    if (!(Math.abs(a[best]![i]!) > 1e-12)) return null;
    [a[i], a[best]] = [a[best]!, a[i]!]; [b[i], b[best]] = [b[best]!, b[i]!];
    for (let r = i + 1; r < n; r++) { const k = a[r]![i]! / a[i]![i]!; if (k) { for (let c = i; c < n; c++) a[r]![c]! -= k * a[i]![c]!; b[r]! -= k * b[i]!; } }
  }
  for (let i = n - 1; i >= 0; i--) { for (let c = i + 1; c < n; c++) b[i]! -= a[i]![c]! * b[c]!; b[i]! /= a[i]![i]!; }
  return b;
}

/** Plane to plane, least squares over four or more points. Both sides are centred and scaled first, or the sums lose digits. */
export function homography(from: readonly Point[], to: readonly Point[]): number[] | null {
  const centred = (points: readonly Point[]) => { const n = points.length, x = points.reduce((s, p) => s + p[0], 0) / n, y = points.reduce((s, p) => s + p[1], 0) / n, k = n / (points.reduce((s, p) => s + Math.hypot(p[0] - x, p[1] - y), 0) || 1); return { x, y, k }; };
  const f = centred(from), g = centred(to), a = Array.from({ length: 8 }, () => new Array<number>(8).fill(0)), b = new Array<number>(8).fill(0);
  from.forEach(([px, py], i) => {
    const x = (px - f.x) * f.k, y = (py - f.y) * f.k, u = (to[i]![0] - g.x) * g.k, v = (to[i]![1] - g.y) * g.k;
    for (const [row, value] of [[[x, y, 1, 0, 0, 0, -u * x, -u * y], u], [[0, 0, 0, x, y, 1, -v * x, -v * y], v]] as [number[], number][]) for (let r = 0; r < 8; r++) { b[r]! += row[r]! * value; for (let c = 0; c < 8; c++) a[r]![c]! += row[r]! * row[c]!; }
  });
  const h = solve(a, b);
  if (!h) return null;
  // Undo the two scalings: T(to)^-1 * h * T(from)
  const m = [h[0]! * f.k, h[1]! * f.k, h[2]! - f.k * (h[0]! * f.x + h[1]! * f.y), h[3]! * f.k, h[4]! * f.k, h[5]! - f.k * (h[3]! * f.x + h[4]! * f.y), h[6]! * f.k, h[7]! * f.k, 1 - f.k * (h[6]! * f.x + h[7]! * f.y)];
  const out = [0, 1, 2].flatMap((c) => [[m[c]! / g.k + g.x * m[6 + c]!], [m[3 + c]! / g.k + g.y * m[6 + c]!], [m[6 + c]!]]).flat();
  return [out[0]!, out[3]!, out[6]!, out[1]!, out[4]!, out[7]!, out[2]!, out[5]!, out[8]!];
}
export function map(h: readonly number[], [x, y]: Point): [number, number] {
  const w = h[6]! * x + h[7]! * y + h[8]!;
  return [(h[0]! * x + h[1]! * y + h[2]!) / w, (h[3]! * x + h[4]! * y + h[5]!) / w];
}
