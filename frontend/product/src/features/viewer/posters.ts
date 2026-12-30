import type { ModelViewerElement } from "@google/model-viewer";
import type { Id, ModelVersion } from "../../contracts/types";

/** The server draws no preview pictures. One is taken from each model that is opened. It lasts for this visit, and longer where the studio saves it. */
const drawn = new Map<Id, string>();
export const posterOf = (model: ModelVersion) => model.assets.posterUrl ?? drawn.get(model.id) ?? null;
export async function drawPoster(model: ModelVersion, element: ModelViewerElement, save?: (picture: Blob) => void) {
  if (posterOf(model)) return;
  const blob = await element.toBlob({ mimeType: "image/webp", qualityArgument: 0.8 }).catch(() => null);
  if (!blob || drawn.has(model.id)) return;
  drawn.set(model.id, URL.createObjectURL(blob));
  const solid = save && (await onBackdrop(blob, element).catch(() => null));
  if (solid) save(solid);
}
/** The server stores JPEG, which has no transparency: without a painted backdrop the food would stand on black. */
async function onBackdrop(picture: Blob, element: HTMLElement) {
  const side = 800, food = await createImageBitmap(picture), canvas = document.createElement("canvas"), pen = canvas.getContext("2d")!, colours = getComputedStyle(element);
  canvas.width = canvas.height = side;
  const glow = pen.createRadialGradient(side / 2, side * 0.38, 0, side / 2, side * 0.38, side * 0.85), scale = Math.min(side / food.width, side / food.height), width = food.width * scale, height = food.height * scale;
  glow.addColorStop(0, "#75556c"); glow.addColorStop(0.55, colours.getPropertyValue("--night-3").trim()); glow.addColorStop(1, colours.getPropertyValue("--night").trim());
  pen.fillStyle = glow;
  pen.fillRect(0, 0, side, side);
  pen.drawImage(food, (side - width) / 2, (side - height) / 2, width, height);
  food.close();
  return new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.88));
}
