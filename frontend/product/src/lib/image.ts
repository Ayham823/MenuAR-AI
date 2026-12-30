import { ServiceError } from "../contracts/services";

export const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 12_000_000;

/** Check a chosen picture and shrink it in the browser before it is saved. Some systems don't name a file's type. Then reading it decides. */
export const prepareImage = (file: File) => shrink(file, 1200, "image/webp", 0.82);
/** A capture photo. 1600 pixels is the most the server keeps. Drawing it again also drops location data. */
export const FRAME = { side: 1600, type: "image/jpeg", quality: 0.93 } as const;
export const prepareFrame = (file: File) => shrink(file, FRAME.side, FRAME.type, FRAME.quality);

async function shrink(file: File, side: number, type: string, quality: number): Promise<Blob> {
  if (file.type && !IMAGE_TYPES.includes(file.type)) throw new ServiceError("invalid", "image");
  if (file.size > MAX_BYTES) throw new ServiceError("too_large", "image");
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file);
  } catch {
    throw new ServiceError("invalid", "image");
  }
  try {
    return await encode(bitmap, bitmap.width, bitmap.height, side, type, quality);
  } finally {
    bitmap.close();
  }
}
/** The canvas is emptied at once: a phone browser runs out of canvas memory long before it collects ninety of them. */
export function encode(source: CanvasImageSource, width: number, height: number, side: number, type: string, quality: number): Promise<Blob> {
  const scale = Math.min(1, side / Math.max(width, height)), canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d")!.drawImage(source, 0, 0, canvas.width, canvas.height);
  return new Promise((resolve, reject) => canvas.toBlob((blob) => { canvas.width = canvas.height = 0; return blob ? resolve(blob) : reject(new ServiceError("invalid", "image")); }, type, quality));
}
