import QRCode from "qrcode";

const MARGIN = 4; // Quiet zone in modules, as ISO/IEC 18004 asks.

/** A standalone SVG document: it has xmlns, a viewBox and a size, so the saved file opens anywhere. */
export function qrSvg(text: string, { dark = "#23101f", light = "#ffffff", size = 1024 } = {}): string {
  const { modules } = QRCode.create(text, { errorCorrectionLevel: "M" }), n = modules.size, full = n + MARGIN * 2;
  let path = "";
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (modules.get(y, x)) path += `M${x + MARGIN} ${y + MARGIN}h1v1h-1z`;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${full} ${full}" shape-rendering="crispEdges"><rect width="${full}" height="${full}" fill="${light}"/><path d="${path}" fill="${dark}"/></svg>`;
}
export async function qrPng(text: string, size = 1024): Promise<Blob> {
  const canvas = document.createElement("canvas");
  await QRCode.toCanvas(canvas, text, { errorCorrectionLevel: "M", margin: MARGIN, width: size, color: { dark: "#23101f", light: "#ffffff" } });
  return new Promise((resolve, reject) => canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("PNG export failed"))), "image/png"));
}
export function saveFile(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob), link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
