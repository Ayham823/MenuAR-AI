import type { ModelViewerElement } from "@google/model-viewer";

/** How the surface is drawn. Only "colour" is what guests see; the others help to judge a model. */
export const SURFACES = ["colour", "shape", "mesh", "flat"] as const;
export type Surface = (typeof SURFACES)[number];
type Model = NonNullable<ModelViewerElement["model"]>;
type Factor = [number, number, number, number];

/** Remembers every material, so a look can be undone exactly. */
export function remember(model: Model): () => void {
  const saved = model.materials.map((material) => {
    const { pbrMetallicRoughness: surface, emissiveTexture } = material, { baseColorTexture, metallicRoughnessTexture, metallicFactor, roughnessFactor } = surface;
    const colour = baseColorTexture?.texture ?? null, shine = metallicRoughnessTexture?.texture ?? null, glow = emissiveTexture?.texture ?? null, factor = [...surface.baseColorFactor] as Factor, emissive = [...material.emissiveFactor] as [number, number, number];
    return () => { baseColorTexture?.setTexture(colour); metallicRoughnessTexture?.setTexture(shine); emissiveTexture?.setTexture(glow); surface.setBaseColorFactor(factor); surface.setMetallicFactor(metallicFactor); surface.setRoughnessFactor(roughnessFactor); material.setEmissiveFactor(emissive); };
  });
  return () => saved.forEach((restore) => restore());
}
export function paint(element: ModelViewerElement, surface: Surface) {
  if (surface === "shape" || surface === "mesh") for (const { pbrMetallicRoughness: paint } of element.model!.materials) { paint.baseColorTexture?.setTexture(null); paint.metallicRoughnessTexture?.setTexture(null); paint.setRoughnessFactor(1); paint.setBaseColorFactor([0.24, 0.23, 0.22, 1]); paint.setMetallicFactor(0); }
  // The photo texture gives off its own colour and takes no light, so shine and shadow can't hide a fault in it.
  if (surface === "flat") for (const material of element.model!.materials) {
    const paint = material.pbrMetallicRoughness, texture = paint.baseColorTexture?.texture ?? null, [r, g, b] = paint.baseColorFactor;
    if (texture) material.emissiveTexture?.setTexture(texture);
    material.setEmissiveFactor([r, g, b]);
    paint.setBaseColorFactor([0, 0, 0, 1]); paint.setMetallicFactor(0); paint.setRoughnessFactor(1);
  }
  wires(element, surface === "mesh");
}

interface Node { isMesh?: boolean; material?: Skin | Skin[]; geometry?: { index: { count: number } | null; attributes: { position?: { count: number } } } }
interface Skin { wireframe: boolean; map?: { image?: { width?: number; height?: number } } | null }
interface Scene { traverse(visit: (node: Node) => void): void; queueRender(): void }
/** model-viewer has no public way to its scene. When a later version hides it, the mesh view is simply not offered. */
function sceneOf(element: ModelViewerElement): Scene | null {
  const key = Object.getOwnPropertySymbols(element).find((symbol) => symbol.description === "scene"), scene = key && (element as unknown as Record<symbol, Partial<Scene>>)[key];
  return scene && typeof scene.traverse === "function" && typeof scene.queueRender === "function" ? (scene as Scene) : null;
}
function skins(scene: Scene): Skin[] {
  const all = new Set<Skin>();
  scene.traverse((node) => { if (node.isMesh && node.material) for (const skin of [node.material].flat()) all.add(skin); });
  return [...all];
}
function wires(element: ModelViewerElement, on: boolean) {
  const scene = sceneOf(element);
  if (!scene) return;
  // The ground shadow is drawn in the same scene; only textured or lit materials belong to the model.
  for (const skin of skins(scene)) if ("roughness" in skin) skin.wireframe = on;
  scene.queueRender();
}

export interface Inspection { meshes: number; materials: number; /** Longest side of the largest texture in pixels, or null without one. */ texture: number | null; mesh: boolean }
/** Counted in the loaded file. It describes the file and says nothing about how good the model is. */
export function inspect(element: ModelViewerElement): Inspection {
  const scene = sceneOf(element), own = scene ? skins(scene).filter((skin) => "roughness" in skin) : [], sides = own.map((skin) => Math.max(skin.map?.image?.width ?? 0, skin.map?.image?.height ?? 0)).filter(Boolean);
  let meshes = 0;
  scene?.traverse((node) => { if (node.isMesh && [node.material].flat().some((skin) => skin && "roughness" in skin)) meshes++; });
  return { meshes, materials: element.model?.materials.length ?? 0, texture: sides.length ? Math.max(...sides) : null, mesh: scene !== null };
}
