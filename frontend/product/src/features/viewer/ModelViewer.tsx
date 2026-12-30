import { Camera, Maximize, Minimize, Minus, Pause, Play, Plus, RotateCcw, SlidersHorizontal } from "lucide-react";
import type { ModelViewerElement } from "@google/model-viewer";
import { useEffect, useEffectEvent, useImperativeHandle, useLayoutEffect, useRef, useState, type CSSProperties, type Ref } from "react";
import type { ModelVersion } from "../../contracts/types";
import { Button, IconButton, Progress, Segmented, Switch } from "../../design";
import { t } from "../../i18n";
import type { ArPath } from "../../lib/ar";
import { saveFile } from "../../lib/file";
import { megabytes, slugify } from "../../lib/format";
import { isServed } from "../../lib/picture";
import { trustedSize } from "../../lib/rules";
import { inspect, paint, remember, type Inspection, type Surface } from "./inspect";
import { drawPoster, posterOf } from "./posters";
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
/** Why there is no 3D: this browser can't draw it, the network is gone, or the file is missing or damaged. */
type Fault = "webgl" | "offline" | "file";
type Phase = { kind: "loading"; progress: number } | { kind: "ready" } | { kind: "failed"; fault: Fault };
const fault = (): Fault => (navigator.onLine ? "file" : "offline");
type Light = "studio" | "bright" | "evening";
const LIGHT: Record<Light, { exposure: number; shadow: number }> = { studio: { exposure: 1, shadow: 0.9 }, bright: { exposure: 1.3, shadow: 0.6 }, evening: { exposure: 0.6, shadow: 1.2 } };
/** The same positions for every model, so that two can be compared. */
export const VIEWS = { perspective: "30deg 65deg auto", front: "0deg 80deg auto", right: "90deg 80deg auto", back: "180deg 80deg auto", left: "270deg 80deg auto", top: "0deg 10deg auto" } as const;
export type View = keyof typeof VIEWS;
const HOME = VIEWS.perspective;
export function look(element: ModelViewerElement | null | undefined, orbit: string) {
  if (!element) return;
  element.resetTurntableRotation(0);
  element.cameraTarget = "auto auto auto";
  element.cameraOrbit = orbit;
  element.fieldOfView = "auto";
}
export const BACKDROPS = ["dark", "light", "brand"] as const;
export type Backdrop = (typeof BACKDROPS)[number];

interface Props {
  model: ModelVersion;
  name: string;
  arPath?: ArPath | null;
  /** For reviewers: gloss and saving a picture. */
  tools?: boolean;
  backdrop?: Backdrop;
  spin?: boolean;
  ref?: Ref<ViewerHandle>;
  surface?: Surface;
  /** What the loaded file contains. */
  onInspect?: (found: Inspection) => void;
  /** The person moved the camera. `fov` is the zoom. */
  onOrbit?: (orbit: string, fov: string) => void;
  onArStatus?: (status: string) => void;
  /** A picture of a model that has none yet. Only for people who may change the model. */
  onPoster?: (picture: Blob) => void;
  style?: CSSProperties;
}

export function ModelViewer({ model, name, arPath = null, tools = false, spin = false, surface = "colour", backdrop: first = "dark", ref, onInspect, onOrbit, onArStatus, onPoster, style }: Props) {
  const box = useRef<HTMLDivElement>(null), viewer = useRef<ModelViewerElement>(null);
  const [attempt, setAttempt] = useState(0), [ready, setReady] = useState(false), [phase, setPhase] = useState<Phase>({ kind: "loading", progress: 0 });
  const [full, setFull] = useState(false), [turning, setTurning] = useState(spin && !matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [panel, setPanel] = useState(false), [light, setLight] = useState<Light>("studio"), [shadow, setShadow] = useState(true), [gloss, setGloss] = useState(1), [backdrop, setBackdrop] = useState<Backdrop>(first);
  const roughness = useRef<number[]>([]), original = useRef<{ model: unknown; restore(): void }>({ model: null, restore: () => {} });
  const { glbUrl, glbBytes, usdzUrl } = model.assets, posterUrl = posterOf(model), fixed = trustedSize(model) !== null;

  useImperativeHandle(ref, () => ({ get element() { return viewer.current; } }), []);

  useEffect(() => {
    let live = true;
    setPhase({ kind: "loading", progress: 0 });
    if (!hasWebGl()) { setPhase({ kind: "failed", fault: "webgl" }); return; }
    loadViewer().then(() => live && setReady(true), () => live && setPhase({ kind: "failed", fault: fault() }));
    return () => { live = false; };
  }, [glbUrl, attempt]);

  // Before the browser draws: a file that fails at once, or comes from the cache, would be finished before anyone listens.
  useLayoutEffect(() => {
    const element = viewer.current;
    if (!element || !ready) return;
    const on = (type: string, handle: (event: CustomEvent) => void) => { element.addEventListener(type, handle as EventListener); return () => element.removeEventListener(type, handle as EventListener); };
    const off = [
      on("progress", (event) => setPhase((now) => (now.kind === "loading" ? { kind: "loading", progress: Math.max(now.progress, event.detail.totalProgress) } : now))),
      on("load", () => { roughness.current = element.model?.materials.map((m) => m.pbrMetallicRoughness.roughnessFactor) ?? []; setGloss(1); setPhase({ kind: "ready" }); }),
      on("error", () => setPhase({ kind: "failed", fault: fault() })),
      on("camera-change", (event) => { if (event.detail.source === "user-interaction") { setTurning(false); onOrbit?.(element.getCameraOrbit().toString(), `${element.getFieldOfView()}deg`); } }),
      on("ar-status", (event) => onArStatus?.(event.detail.status)),
    ];
    if (element.loaded) setPhase({ kind: "ready" });
    return () => off.forEach((stop) => stop());
  }, [ready, attempt, glbUrl, onOrbit, onArStatus]);

  useEffect(() => {
    const element = viewer.current, scene = element?.model;
    if (phase.kind !== "ready" || !element || !scene) return;
    if (original.current.model !== scene) { original.current = { model: scene, restore: remember(scene) }; onInspect?.(inspect(element)); }
    original.current.restore();
    paint(element, surface);
  }, [surface, phase.kind, onInspect]);

  const savePoster = useEffectEvent((picture: Blob) => onPoster?.(picture));
  useEffect(() => { // The first drawn picture stands in where the server has none.
    if (phase.kind !== "ready" || surface !== "colour") return;
    const timer = setTimeout(() => { if (viewer.current) void drawPoster(model, viewer.current, savePoster); }, 600);
    return () => clearTimeout(timer);
  }, [phase.kind, model, surface]);

  const again = () => { setReady(false); setAttempt((n) => n + 1); }, offline = phase.kind === "failed" && phase.fault === "offline";
  useEffect(() => { // The network is back: go on without being asked.
    if (!offline) return;
    window.addEventListener("online", again, { once: true });
    return () => window.removeEventListener("online", again);
  }, [offline]);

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
  function show(view: View) {
    look(viewer.current, VIEWS[view]);
    onOrbit?.(VIEWS[view], "auto");
  }
  async function picture() {
    const blob = await viewer.current?.toBlob({ mimeType: "image/png", idealAspect: true });
    if (blob) saveFile(blob, `${slugify(name) || "model"}-v${model.revision}.png`);
  }
  function changeGloss(value: number) {
    setGloss(value);
    viewer.current?.model?.materials.forEach((material, i) => material.pbrMetallicRoughness.setRoughnessFactor(Math.min(1, Math.max(0.04, (roughness.current[i] ?? 0.6) * (2 - value)))));
  }

  const loaded = phase.kind === "ready";
  return (
    <div ref={box} className={`viewer on-night ${full ? "is-full" : ""}`} style={style} data-phase={phase.kind} data-surface={surface} data-backdrop={backdrop} onKeyDown={(event) => { if (event.key === "Escape" && full && !document.fullscreenElement) setFull(false); }}>
      {posterUrl && !loaded && <img className={`viewer-poster ${isServed(posterUrl) ? "solid" : ""}`} src={posterUrl} alt="" />}
      {ready && phase.kind !== "failed" && (
        <model-viewer
          key={attempt} ref={viewer} src={attempt ? `${glbUrl}#${attempt}` : glbUrl /* The library remembers a failed address, so another try needs another key. */} alt={t("viewer.label", { name })}
          camera-controls touch-action="pan-y" camera-orbit={HOME} min-camera-orbit="auto 10deg auto" max-camera-orbit="auto 92deg auto"
          interaction-prompt="none" environment-image="neutral" tone-mapping="neutral" loading="eager" reveal="auto"
          exposure={LIGHT[light].exposure} shadow-intensity={shadow ? LIGHT[light].shadow : 0} shadow-softness="0.8"
          auto-rotate={turning ? "" : undefined} auto-rotate-delay="0" rotation-per-second="20deg"
          {...(arPath ? { ar: "", "ar-modes": arPath, "ar-scale": fixed ? "fixed" : "auto", "ar-placement": "floor", ...(usdzUrl ? { "ios-src": usdzUrl } : {}) } : {})}
        ><span slot="ar-button" hidden /><span slot="progress-bar" hidden /><i slot="pan-target" className="pan-mark" aria-hidden /></model-viewer>
      )}
      {phase.kind === "loading" && <div className="viewer-status" role="status"><span className="small">{t("viewer.loading", { percent: Math.round(phase.progress * 100) })}{glbBytes > 0 && ` · ${megabytes(glbBytes)}`}</span><Progress value={phase.progress} label={t("common.loading")} /></div>}
      {phase.kind === "failed" && <div className="viewer-failed" role="alert"><strong>{t("viewer.failed")}</strong><span className="small">{t(`viewer.fault.${phase.fault}`)} {posterUrl && t("viewer.failedDetail")}</span>{phase.fault !== "webgl" && <Button look="lime" onClick={again}>{t("common.retry")}</Button>}</div>}
      {loaded && <>
        <div className="viewer-bar">
          <IconButton look="night" label={t("viewer.reset")} icon={RotateCcw} onClick={() => show("perspective")} />
          <IconButton look="night" label={t("viewer.zoomOut")} icon={Minus} onClick={() => viewer.current?.zoom(-2)} />
          <IconButton look="night" label={t("viewer.zoomIn")} icon={Plus} onClick={() => viewer.current?.zoom(2)} />
          <IconButton look="night" label={turning ? t("viewer.stop") : t("viewer.rotate")} icon={turning ? Pause : Play} onClick={() => setTurning(!turning)} />
          <IconButton look="night" label={t("viewer.controls")} icon={SlidersHorizontal} aria-expanded={panel} onClick={() => setPanel(!panel)} />
          <IconButton look="night" label={full ? t("viewer.exitFullscreen") : t("viewer.fullscreen")} icon={full ? Minimize : Maximize} onClick={toggleFull} />
        </div>
        {panel && <div className="viewer-panel">
          <div className="row views" role="group" aria-label={t("models.sides")}>{(["perspective", "front", "right", "top"] as const).map((view) => <Button key={view} look="night" onClick={() => show(view)}>{t(`side.${view}`)}</Button>)}</div>
          <Segmented label={t("viewer.backdrop")} value={backdrop} onChange={setBackdrop} options={BACKDROPS.map((value) => ({ value, label: t(`viewer.backdrop.${value}`) }))} />
          <Segmented label={t("viewer.light")} value={light} onChange={setLight} options={[{ value: "studio", label: t("viewer.lightStudio") }, { value: "bright", label: t("viewer.lightWarm") }, { value: "evening", label: t("viewer.lightDim") }]} />
          <Switch label={t("viewer.shadow")} checked={shadow} onChange={setShadow} />
          {tools && <><label className="row nowrap small">{t("viewer.gloss")}<input type="range" min={0} max={2} step={0.05} value={gloss} onChange={(event) => changeGloss(Number(event.target.value))} /></label><Button look="night" onClick={picture}><Camera size={18} aria-hidden />{t("viewer.picture")}</Button></>}
        </div>}
      </>}
    </div>
  );
}
