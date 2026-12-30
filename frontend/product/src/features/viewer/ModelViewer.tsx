import { Maximize, Minimize, Minus, Pause, Play, Plus, RotateCcw, SlidersHorizontal } from "lucide-react";
import type { ModelViewerElement } from "@google/model-viewer";
import { useEffect, useImperativeHandle, useRef, useState, type CSSProperties, type Ref } from "react";
import type { ModelVersion } from "../../contracts/types";
import { Button, IconButton, Progress, Segmented, Switch } from "../../design";
import { t } from "../../i18n";
import type { ArPath } from "../../lib/ar";
import { trustedSize } from "../../lib/rules";
import "./viewer.css";

declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "model-viewer": React.HTMLAttributes<HTMLElement> & { ref?: Ref<ModelViewerElement>; [attribute: string]: unknown };
    }
  }
}

/** Loaded once, on first use, so menus without an open model stay light. */
let library: Promise<void> | null = null;
export function loadViewer(): Promise<void> {
  library ??= import("@google/model-viewer").then(({ ModelViewerElement }) => {
    ModelViewerElement.modelCacheSize = 2; // Free older models when switching.
  }).catch((error: unknown) => { library = null; throw error; });
  return library;
}
function hasWebGl(): boolean {
  try {
    return Boolean(document.createElement("canvas").getContext("webgl2"));
  } catch {
    return false;
  }
}

export interface ViewerHandle {
  element: ModelViewerElement | null;
}
type Phase = { kind: "loading"; progress: number } | { kind: "ready" } | { kind: "failed" };
type Light = "studio" | "bright" | "evening";
const LIGHT: Record<Light, { exposure: number; shadow: number }> = { studio: { exposure: 1, shadow: 0.9 }, bright: { exposure: 1.3, shadow: 0.6 }, evening: { exposure: 0.6, shadow: 1.2 } };
const HOME = "30deg 65deg auto";

interface Props {
  model: ModelVersion;
  name: string;
  arPath?: ArPath | null;
  /** Show the light and material panel. */
  tools?: boolean;
  spin?: boolean;
  ref?: Ref<ViewerHandle>;
  /** Grey, without the colours, so that only the form is judged. */
  plain?: boolean;
  /** The person moved the camera. `fov` is the zoom. */
  onOrbit?: (orbit: string, fov: string) => void;
  onArStatus?: (status: string) => void;
  style?: CSSProperties;
}

export function ModelViewer({ model, name, arPath = null, tools = false, spin = false, plain = false, ref, onOrbit, onArStatus, style }: Props) {
  const box = useRef<HTMLDivElement>(null), viewer = useRef<ModelViewerElement>(null);
  const [attempt, setAttempt] = useState(0), [ready, setReady] = useState(false), [phase, setPhase] = useState<Phase>({ kind: "loading", progress: 0 });
  const [full, setFull] = useState(false), [turning, setTurning] = useState(spin && !matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [panel, setPanel] = useState(false), [light, setLight] = useState<Light>("studio"), [shadow, setShadow] = useState(true), [gloss, setGloss] = useState(1);
  const roughness = useRef<number[]>([]), colours = useRef<{ model: unknown; saved: (() => void)[] }>({ model: null, saved: [] });
  const { glbUrl, usdzUrl, posterUrl } = model.assets, fixed = trustedSize(model) !== null;

  useImperativeHandle(ref, () => ({ get element() { return viewer.current; } }), []);

  useEffect(() => {
    let live = true;
    setPhase({ kind: "loading", progress: 0 });
    if (!hasWebGl()) { setPhase({ kind: "failed" }); return; }
    loadViewer().then(() => live && setReady(true), () => live && setPhase({ kind: "failed" }));
    return () => { live = false; };
  }, [glbUrl, attempt]);

  useEffect(() => {
    const element = viewer.current;
    if (!element || !ready) return;
    const on = (type: string, handle: (event: CustomEvent) => void) => { element.addEventListener(type, handle as EventListener); return () => element.removeEventListener(type, handle as EventListener); };
    const off = [
      on("progress", (event) => setPhase((now) => (now.kind === "loading" ? { kind: "loading", progress: Math.max(now.progress, event.detail.totalProgress) } : now))),
      on("load", () => { roughness.current = element.model?.materials.map((m) => m.pbrMetallicRoughness.roughnessFactor) ?? []; setGloss(1); setPhase({ kind: "ready" }); }),
      on("error", () => setPhase({ kind: "failed" })),
      on("camera-change", (event) => { if (event.detail.source === "user-interaction") { setTurning(false); onOrbit?.(element.getCameraOrbit().toString(), `${element.getFieldOfView()}deg`); } }),
      on("ar-status", (event) => onArStatus?.(event.detail.status)),
    ];
    if (element.loaded) setPhase({ kind: "ready" });
    return () => off.forEach((stop) => stop());
  }, [ready, attempt, glbUrl, onOrbit, onArStatus]);

  useEffect(() => {
    const scene = viewer.current?.model;
    if (phase.kind !== "ready" || !scene) return;
    if (colours.current.model !== scene) {
      colours.current = { model: scene, saved: scene.materials.map((material) => {
        const { baseColorTexture, metallicRoughnessTexture, baseColorFactor, metallicFactor, roughnessFactor } = material.pbrMetallicRoughness, texture = baseColorTexture?.texture ?? null, shine = metallicRoughnessTexture?.texture ?? null, factor = [...baseColorFactor] as [number, number, number, number];
        return () => { baseColorTexture?.setTexture(texture); metallicRoughnessTexture?.setTexture(shine); material.pbrMetallicRoughness.setRoughnessFactor(roughnessFactor); material.pbrMetallicRoughness.setBaseColorFactor(factor); material.pbrMetallicRoughness.setMetallicFactor(metallicFactor); };
      }) };
    }
    if (!plain) { colours.current.saved.forEach((restore) => restore()); return; }
    for (const { pbrMetallicRoughness: surface } of scene.materials) { surface.baseColorTexture?.setTexture(null); surface.metallicRoughnessTexture?.setTexture(null); surface.setRoughnessFactor(1); surface.setBaseColorFactor([0.24, 0.23, 0.22, 1]); surface.setMetallicFactor(0); }
  }, [plain, phase.kind]);

  useEffect(() => {
    const change = () => setFull(document.fullscreenElement === box.current);
    document.addEventListener("fullscreenchange", change);
    return () => document.removeEventListener("fullscreenchange", change);
  }, []);
  async function toggleFull() {
    if (document.fullscreenElement) return document.exitFullscreen();
    try {
      await box.current!.requestFullscreen();
    } catch {
      setFull((now) => !now); // iPhone browsers have no element full screen: fill the page instead.
    }
  }
  function reset() {
    const element = viewer.current;
    if (!element) return;
    element.cameraOrbit = HOME;
    element.cameraTarget = "auto auto auto";
    element.fieldOfView = "auto";
    element.resetTurntableRotation(0);
    onOrbit?.(HOME, "auto");
  }
  function changeGloss(value: number) {
    setGloss(value);
    viewer.current?.model?.materials.forEach((material, i) => material.pbrMetallicRoughness.setRoughnessFactor(Math.min(1, Math.max(0.04, (roughness.current[i] ?? 0.6) * (2 - value)))));
  }

  const loaded = phase.kind === "ready";
  return (
    <div ref={box} className={`viewer on-night ${full ? "is-full" : ""}`} style={style} data-phase={phase.kind} data-plain={plain || undefined} onKeyDown={(event) => { if (event.key === "Escape" && full && !document.fullscreenElement) setFull(false); }}>
      {posterUrl && !loaded && <img className="viewer-poster" src={posterUrl} alt="" />}
      {ready && phase.kind !== "failed" && (
        <model-viewer
          key={attempt} ref={viewer} src={attempt ? `${glbUrl}#${attempt}` : glbUrl /* The library remembers a failed address, so another try needs another key. */} alt={t("viewer.label", { name })}
          camera-controls touch-action="pan-y" camera-orbit={HOME} min-camera-orbit="auto 10deg auto" max-camera-orbit="auto 92deg auto"
          interaction-prompt="none" environment-image="neutral" tone-mapping="neutral" loading="eager" reveal="auto"
          exposure={LIGHT[light].exposure} shadow-intensity={shadow ? LIGHT[light].shadow : 0} shadow-softness="0.8"
          auto-rotate={turning ? "" : undefined} auto-rotate-delay="0" rotation-per-second="20deg"
          {...(arPath ? { ar: "", "ar-modes": arPath, "ar-scale": fixed ? "fixed" : "auto", "ar-placement": "floor", ...(usdzUrl ? { "ios-src": usdzUrl } : {}) } : {})}
        ><span slot="ar-button" hidden /><span slot="progress-bar" hidden /></model-viewer>
      )}
      {phase.kind === "loading" && <div className="viewer-status" role="status"><span className="small">{t("viewer.loading", { percent: Math.round(phase.progress * 100) })}</span><Progress value={phase.progress} label={t("common.loading")} /></div>}
      {phase.kind === "failed" && <div className="viewer-failed" role="alert"><strong>{t("viewer.failed")}</strong><span className="small">{t("viewer.failedDetail")}</span><Button look="lime" onClick={() => { setReady(false); setAttempt((n) => n + 1); }}>{t("common.retry")}</Button></div>}
      {loaded && <>
        <div className="viewer-bar">
          <IconButton look="night" label={t("viewer.reset")} icon={RotateCcw} onClick={reset} />
          <IconButton look="night" label={t("viewer.zoomOut")} icon={Minus} onClick={() => viewer.current?.zoom(-2)} />
          <IconButton look="night" label={t("viewer.zoomIn")} icon={Plus} onClick={() => viewer.current?.zoom(2)} />
          <IconButton look="night" label={turning ? t("viewer.stop") : t("viewer.rotate")} icon={turning ? Pause : Play} onClick={() => setTurning(!turning)} />
          {tools && <IconButton look="night" label={t("viewer.controls")} icon={SlidersHorizontal} aria-expanded={panel} onClick={() => setPanel(!panel)} />}
          <IconButton look="night" label={full ? t("viewer.exitFullscreen") : t("viewer.fullscreen")} icon={full ? Minimize : Maximize} onClick={toggleFull} />
        </div>
        {panel && <div className="viewer-panel">
          <Segmented label={t("viewer.light")} value={light} onChange={setLight} options={[{ value: "studio", label: t("viewer.lightStudio") }, { value: "bright", label: t("viewer.lightWarm") }, { value: "evening", label: t("viewer.lightDim") }]} />
          <Switch label={t("viewer.shadow")} checked={shadow} onChange={setShadow} />
          <label className="row nowrap small">{t("viewer.gloss")}<input type="range" min={0} max={2} step={0.05} value={gloss} onChange={(event) => changeGloss(Number(event.target.value))} /></label>
        </div>}
      </>}
    </div>
  );
}
