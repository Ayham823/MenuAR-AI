import type { ModelViewerElement } from "@google/model-viewer";
import type { Id, ModelVersion } from "../../contracts/types";

/** The server draws no preview pictures. One is taken from each model that was opened, for this visit only. */
const drawn = new Map<Id, string>();
export const posterOf = (model: ModelVersion) => model.assets.posterUrl ?? drawn.get(model.id) ?? null;
export async function drawPoster(model: ModelVersion, element: ModelViewerElement) {
  if (posterOf(model)) return;
  const blob = await element.toBlob({ mimeType: "image/webp", qualityArgument: 0.8 }).catch(() => null);
  if (blob && !drawn.has(model.id)) drawn.set(model.id, URL.createObjectURL(blob));
}
