import QRCode from "qrcode";

const MARGIN = 4; // Quiet zone in modules, as ISO/IEC 18004 asks.

/** The dark modules as one path, and the width with the quiet zone, both in modules. */
export function qrPath(text: string): { path: string; width: number } {
  const { modules } = QRCode.create(text, { errorCorrectionLevel: "M" }), n = modules.size;
  let path = "";
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (modules.get(y, x)) path += `M${x + MARGIN} ${y + MARGIN}h1v1h-1z`;
  return { path, width: n + MARGIN * 2 };
}
/** A standalone SVG document: it has xmlns, a viewBox and a size, so the saved file opens anywhere. */
export function qrSvg(text: string, { dark = "#23101f", light = "#ffffff", size = 1024 } = {}): string {
  const { path, width } = qrPath(text);
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${width} ${width}" shape-rendering="crispEdges"><rect width="${width}" height="${width}" fill="${light}"/><path d="${path}" fill="${dark}"/></svg>`;
}
export async function qrPng(text: string, size = 1024): Promise<Blob> {
  const canvas = document.createElement("canvas");
  await QRCode.toCanvas(canvas, text, { errorCorrectionLevel: "M", margin: MARGIN, width: size, color: { dark: "#23101f", light: "#ffffff" } });
  return new Promise((resolve, reject) => canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("PNG export failed"))), "image/png"));
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
/** WCAG contrast. Negative when the code would be lighter than its background, which many scanners refuse. */
export function qrContrast(dark: string, light: string): number {
  const [d, l] = [luminance(dark), luminance(light)], ratio = (Math.max(d, l) + 0.05) / (Math.min(d, l) + 0.05);
  return d > l ? -ratio : ratio;
}
/** The limit of this app. Printing and poor light take contrast away, so it is above the 4.5 used for text. */
export const MIN_CONTRAST = 6;
