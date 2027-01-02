import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Camera, Check, CircleAlert, CircleCheckBig, Hand, Lightbulb, Pause, Play, SwitchCamera, VideoOff, WifiOff, X, ZoomIn, ZoomOut, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { Navigate, useLocation, useNavigate, useParams } from "react-router";
import type { CaptureSession, Dish, GuidanceCode, GuidanceEvent, Level } from "../../contracts/types";
import { Button, Confirm, IconButton, LinkButton, Loaded, Notice, Progress, Segmented, useAction, usePageTitle } from "../../design";
import { t, type TextKey } from "../../i18n";
import { canBuild, engineOf, engineText, engineTitle } from "../../lib/engines";
import { jobProblem, JobProgress } from "../studio/shared";
import { useRefresh, useServices } from "../../services";
import { useAccount, useDish, useEngines, useFeatures, useJob, useSession } from "../../services/hooks";
import { StartCapture } from "../studio/work";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { PROBLEM, useCamera } from "./camera";
import { AllCaptures, Another, DirectModel, EarlierModels } from "./direct";
import { useGuidance } from "./guidance";
import { AgreeStart, consentText, Intro } from "./intro";
import { Consent, PhotoCapture } from "./PhotoCapture";
import { giveConsent, hasConsent } from "./photos";
import { Ring } from "./Ring";
import { WalkCapture } from "./WalkCapture";
import "./capture.css";

const DIRECT = import.meta.env.VITE_DIRECT_CAPTURE === "1"; // Written here and not imported: only then does the build leave the page away.

export const CapturePage = () => <Capture direct={false} />;
/** The same capture without the restaurant around it: see lib/direct.ts. */
export const DirectCapturePage = () => <Capture direct />;
function Capture({ direct }: { direct: boolean }) {
  const { sessionId = "" } = useParams(), account = useAccount(), session = useSession(sessionId);
  if (account.data === null) return <Navigate to={direct ? "/start" : `/sign-in?next=${encodeURIComponent(`/capture/${sessionId}`)}`} replace />;
  return <div className="capture on-night"><main id="main"><Loaded of={[account, session]}>{(_, item) => <WithDish key={item.id} session={item} direct={direct} />}</Loaded></main></div>;
}
function WithDish({ session, direct }: { session: CaptureSession; direct: boolean }) {
  const dish = useDish(session.dishId), engines = useEngines(); // The engine decides how the photos are taken.
  return <Loaded of={[dish, engines]}>{(item) => <Flow session={session} dish={item} direct={direct} />}</Loaded>;
}

function Flow({ session, dish, direct }: { session: CaptureSession; dish: Dish; direct: boolean }) {
  const agreed = (useLocation().state as { agreed?: boolean } | null)?.agreed === true && session.status === "active"; // On the start page, a moment ago.
  const services = useServices(), refresh = useRefresh(), go = useNavigate(), { busy, run } = useAction(), over = session.status === "completed" || session.status === "incomplete" || session.status === "cancelled", real = Boolean(services.captureSessions.addFrame), walk = engineOf(useFeatures(), session)?.walk;
  const [stage, setStage] = useState<"intro" | "live" | "done">(over ? "done" : direct && agreed ? "live" : "intro"), [last, setLast] = useState<GuidanceEvent | null>(null), [leaving, setLeaving] = useState(false), [fresh] = useState(!over); // Finished here, and not opened again later.
  usePageTitle(direct ? t("direct.title") : t("capture.title", { dish: dish.name }));
  const finish = useCallback((event: GuidanceEvent) => { setLast(event); setStage("done"); void refresh(); }, [refresh]);
  const finishPhotos = useCallback(() => { void refresh().then(() => setStage("done")); }, [refresh]);
  const start = () => run(() => services.captureSessions.setStatus(session.id, "active"), () => setStage("live"));
  const leave = () => run(async () => { if (stage === "live") await services.captureSessions.setStatus(session.id, "paused"); }, async () => { await refresh(); go(direct ? "/start" : "/studio/capture"); });
  return <>
    <header className="capture-top"><IconButton look="night" label={t("capture.exit")} icon={X} onClick={() => (stage === "live" ? setLeaving(true) : void leave())} /><h1 className="truncate">{direct ? t("direct.title") : dish.name}</h1><span style={{ width: 44 }} /></header>
    {stage === "intro" && <section className="capture-panel"><h2>{t("capture.introTitle")}</h2><Intro walk={walk} photos={session.plannedCount} card={Boolean(session.sizeCardMm)} real={real} />{real && !direct && <div className="engine-note"><strong>{engineTitle(session.scenario)}</strong><p className="small">{engineText(session.scenario)?.limits}</p></div>}{services.simulator && <Notice tone="warn">{t("capture.simulatedNote")}</Notice>}{session.acceptedCount > 0 && <p>{t("sessions.photos", { done: session.acceptedCount, total: session.plannedCount })}</p>}{direct && !hasConsent(session.id) ? <AgreeStart walk={walk} busy={busy} onStart={() => { giveConsent(session.id); void start(); }} /> : real && !direct ? <Consent session={session} detail={consentText(walk)}>{(ready, agree) => <Button look="lime" busy={busy} disabled={!ready} onClick={() => { agree(); void start(); }}>{t(session.acceptedCount ? "capture.resume" : "capture.start")}</Button>}</Consent> : <Button look="lime" busy={busy} onClick={start}>{t(session.acceptedCount ? "capture.resume" : "capture.start")}</Button>}</section>}
    {stage === "live" && (real && walk ? <WalkCapture session={session} dish={dish} plan={walk} held={leaving} onDone={finishPhotos} /> : real ? <PhotoCapture session={session} dish={dish} held={leaving} onDone={finishPhotos} /> : <Live session={session} dish={dish} held={leaving} onDone={finish} />)}
    {stage === "done" && <Result session={session} dish={dish} direct={direct} fresh={fresh} onMore={() => void refresh().then(() => setStage("live"))} complete={last ? last.action === "stop_complete" : session.status === "completed"} />}
    <Confirm open={leaving} danger={false} busy={busy} title={t("capture.exitTitle")} detail={t("capture.exitDetail")} confirm={t("capture.exitConfirm")} onClose={() => setLeaving(false)} onConfirm={leave} />
  </>;
}

const ARROWS: Partial<Record<GuidanceCode, [LucideIcon, string]>> = { move_left: [ArrowLeft, "left"], move_right: [ArrowRight, "right"], capture_back: [ArrowRight, "right"], extra_view: [ArrowRight, "right"], raise: [ArrowUp, "up"], lower: [ArrowDown, "down"], closer: [ZoomIn, "mid"], farther: [ZoomOut, "mid"], improve_light: [Lightbulb, "mid"], too_blurry: [CircleAlert, "mid"], hold_still: [Hand, "none"] };

function Live({ session, dish, held, onDone }: { session: CaptureSession; dish: Dish; held: boolean; onDone(event: GuidanceEvent): void }) {
  const { simulator } = useServices(), { event, connection, send } = useGuidance(session.id, true), [source, setSource] = useState<"simulated" | "camera">(simulator ? "simulated" : "camera"), [automatic, setAutomatic] = useState(true), [paused, setPaused] = useState(false);
  const camera = useCamera(source === "camera"), sender = useRef(send), wasHeld = useRef(false);
  sender.current = send;
  const pause = useCallback((next: boolean) => { setPaused(next); sender.current({ type: next ? "pause" : "resume" }); }, []);
  useEffect(() => { // A phone call or another app must not lose the session.
    const hide = () => { if (document.hidden) pause(true); };
    document.addEventListener("visibilitychange", hide);
    return () => document.removeEventListener("visibilitychange", hide);
  }, [pause]);
  useEffect(() => { if (held === wasHeld.current) return; wasHeld.current = held; if (!paused) sender.current({ type: held ? "pause" : "resume" }); }, [held, paused]);
  const finished = event?.action === "stop_complete" || event?.action === "stop_incomplete";
  useEffect(() => { if (finished && event) onDone(event); }, [finished, event, onDone]);
  const photo = event?.photo, photoId = photo?.id;
  useEffect(() => { if (photoId) navigator.vibrate?.(photo?.disposition === "accepted" ? 40 : [60, 60, 60]); }, [photoId, photo?.disposition]);

  if (!event) return <section className="capture-panel" role="status">{t("common.loading")}</section>;
  const done = event.viewpoints.filter((point) => point.state === "accepted").length, arrow = photo || paused ? undefined : ARROWS[event.code], [Arrow, side] = arrow ?? [], problem = source === "camera" ? PROBLEM[camera.state] : undefined, lost = connection === "interrupted", stopped = paused || lost;
  const text = photo ? t(photo.disposition === "accepted" ? "capture.accepted" : `guide.${photo.code ?? "hold_still"}`) : t(`guide.${event.code}`);
  return <div className="live">
    <p className={`say ${photo?.disposition ?? event.action}`} role="status" aria-live="polite">{photo ? photo.disposition === "accepted" ? <Check size={24} aria-hidden /> : <CircleAlert size={24} aria-hidden /> : null}{text}</p>
    <div className="scope">
      <div className={`lens ${event.light} ${photo?.disposition === "accepted" ? "flash" : ""}`} data-sharpness={event.sharpness}>
        {source === "simulated" && simulator ? <SimulatedView dish={dish} event={event} /> : <video ref={camera.video} muted playsInline aria-label={t("capture.camera")} />}
        {source === "camera" && camera.state === "asking" && <div className="cover"><p>{t("capture.asking")}</p></div>}
        {problem && <div className="cover" role="alert"><VideoOff size={28} aria-hidden /><strong>{t(problem[0])}</strong><p className="small">{t(problem[1])}</p><Button look="lime" onClick={camera.retry}>{t("common.retry")}</Button>{simulator && <Button look="night" onClick={() => setSource("simulated")}>{t("capture.useSimulated")}</Button>}</div>}
        {!problem && lost && <div className="cover" role="alert"><WifiOff size={28} aria-hidden /><strong>{t("capture.lost")}</strong><p className="small">{t("capture.lostDetail")}</p></div>}
        {!problem && !lost && paused && <div className="cover"><strong>{t("capture.paused")}</strong><p className="small">{t("capture.pausedDetail")}</p><Button look="lime" onClick={() => pause(false)}><Play size={18} aria-hidden />{t("capture.resume")}</Button></div>}
        {!stopped && !problem && Arrow && side !== "none" && <span className={`arrow ${side}`}><Arrow size={44} aria-hidden /></span>}
        {!stopped && !problem && event.countdown !== null && !photo && <span className="count num" aria-label={t("capture.countdown", { seconds: Math.ceil(event.countdown) })}>{Math.max(1, Math.ceil(event.countdown))}</span>}
      </div>
      <Ring event={event} />
    </div>
    <div className="tally"><strong className="num">{t("capture.progress", { done, total: event.viewpoints.length })}</strong><ul className="legend">{([["accepted", "Done"], ["target", "Next"], ["missing", "Missing"], ["rejected", "Retake"]] as const).map(([state, word]) => <li key={state}><i className={state} />{t(`capture.legend${word}`)}</li>)}</ul></div>
    <ul className="gauges">{([["distance", event.distance], ["height", event.height], ["sharpness", event.sharpness], ["light", event.light]] as [string, Level][]).map(([name, level]) => <li key={name} className={level}><span>{t(`capture.${name}` as TextKey)}</span><strong>{t(`level.${level}`)}</strong></li>)}</ul>
    <div className="shutter-row"><Button look="night" onClick={() => pause(!paused)} disabled={lost}>{paused ? <Play size={18} aria-hidden /> : <Pause size={18} aria-hidden />}{t(paused ? "capture.resume" : "capture.pause")}</Button>
      <button type="button" className="shutter" aria-label={t("capture.shutter")} disabled={stopped || Boolean(photo) || event.action === "calibrate"} onClick={() => send({ type: "shutter" })}><Camera size={26} aria-hidden /></button>
      <Segmented label={t("capture.mode")} value={automatic ? "auto" : "manual"} onChange={(mode) => { setAutomatic(mode === "auto"); send({ type: "set_mode", automatic: mode === "auto" }); }} options={[{ value: "auto", label: t("capture.auto") }, { value: "manual", label: t("capture.manual") }]} /></div>
    <div className="source">{event.code === "improve_light" && !stopped && <Button look="lime" onClick={() => send({ type: "accept_light" })}>{t("capture.lightAnyway")}</Button>}{simulator && <Segmented label={t("capture.source")} value={source} onChange={setSource} options={[{ value: "simulated", label: t("capture.simulated") }, { value: "camera", label: t("capture.camera") }]} />}{source === "camera" && camera.canSwitch && <Button look="night" onClick={camera.next}><SwitchCamera size={18} aria-hidden />{t("capture.switch")}</Button>}<p className="small">{t(source === "camera" ? (camera.front && camera.state === "live" ? "capture.front" : "capture.cameraNote") : "capture.simulatedNote")}</p></div>
  </div>;
}

/** Moves the sample dish with the scripted pose, as a camera would see it. */
function SimulatedView({ dish, event }: { dish: Dish; event: GuidanceEvent }) {
  const { simulator } = useServices(), [model] = useState(() => simulator!.previewModel(dish)), viewer = useRef<ViewerHandle>(null), pose = event.pose.value;
  useEffect(() => {
    const element = viewer.current?.element;
    if (!element || !pose) return;
    element.minCameraOrbit = "auto 5deg 0.2m";
    element.maxCameraOrbit = "auto 95deg 3m";
    element.cameraOrbit = `${pose.azimuthDeg}deg ${90 - pose.elevationDeg}deg ${pose.distanceCm / 46}m`;
    element.jumpCameraToGoal();
  }, [pose]);
  return <div className="simulated" inert><ModelViewer ref={viewer} model={model} name={dish.name} /></div>;
}

function Result({ session, dish, direct, fresh, complete, onMore }: { session: CaptureSession; dish: Dish; direct: boolean; fresh: boolean; complete: boolean; onMore(): void }) {
  const services = useServices(), refresh = useRefresh(), { busy, run } = useAction(), [started, setStarted] = useState<string | null>(null), jobId = started ?? session.jobId, job = useJob(jobId), [again, setAgain] = useState(false), current = job.data, title = useRef<HTMLHeadingElement>(null);
  const features = useFeatures(), engine = engineOf(features, session), enough = canBuild(features, session);
  const phase = session.status === "cancelled" && !jobId ? "discarded" : !jobId ? (complete ? "complete" : engine && enough ? "ready" : "incomplete") : (current?.status ?? "queued");
  useEffect(() => { title.current?.focus(); }, [phase]);
  const build = () => run(() => services.reconstruction.start(session.id), (next) => { setStarted(next.id); void refresh(); });
  const retry = () => run(() => services.reconstruction.retry(current!.id), (next) => { setStarted(next.id); void refresh(); }), problem = current?.error && jobProblem(current.error);
  const begun = useRef(false), beginBuild = useEffectEvent(() => { if (direct && fresh && !begun.current) { begun.current = true; void build(); } });
  useEffect(() => { if (phase === "ready" || phase === "complete") beginBuild(); }, [phase]); // Without the restaurant around it, a capture has only one next step.
  const further = services.captureSessions.resume && session.status !== "cancelled" && session.acceptedCount > 0 && session.acceptedCount < (session.maximumPhotos ?? 0) && phase !== "queued" && phase !== "running", earlier = [...new Set((session.corrections ?? []).map((item) => item.after).filter((id): id is string => id !== null && id !== jobId))];
  const more = () => run(() => services.captureSessions.resume!(session.id), onMore, { conflict: "result.moreBusy" });
  const repeat = DIRECT && direct ? <Another guided={!engine?.walk} /> : <Button look="night" onClick={() => setAgain(true)}>{t("result.again")}</Button>, h = (key: TextKey) => <h2 ref={title} tabIndex={-1}>{t(key)}</h2>;
  const end = session.operationalStatus === "RESEARCH_COMPLETE" ? "result.byResearch" : session.operationalStatus === "OPERATIONAL_LIMIT_REACHED" ? (session.stop?.detail && session.stop.detail !== "photo_plan_full" ? "result.byTechnical" : "result.byLimit") : session.operationalStatus === "USER_FINISHED" ? "result.byYou" : null;
  return <section className="capture-panel result">
    {end && (phase === "ready" || phase === "incomplete" || phase === "complete") && <p className="small" data-end={session.operationalStatus}>{t(end)}</p>}
    {phase === "complete" && <><CircleCheckBig size={64} className="good" aria-hidden />{h("guide.complete")}<p>{t("result.completeDetail", { count: session.acceptedCount })}</p><Button look="lime" busy={busy} onClick={build}>{t("result.build")}</Button></>}
    {phase === "discarded" && <>{h("result.discarded")}<p>{t("result.discardedDetail")}</p>{repeat}</>}
    {phase === "ready" && <><CircleCheckBig size={64} className="good" aria-hidden />{h("result.enough")}<p>{t("result.enoughDetail", { count: session.acceptedCount })}</p><Button look="lime" busy={busy} onClick={build}>{t("result.build")}</Button>{repeat}</>}
    {phase === "incomplete" && <><CircleAlert size={64} className="poor" aria-hidden />{h("guide.not_enough_views")}<p>{engine ? t(direct ? "direct.tooFew" : "result.tooFew", { count: session.acceptedCount, minimum: engine.minimum }) : t("result.incompleteDetail", { count: session.acceptedCount })}</p>{DIRECT && direct ? <Another look="lime" guided={!engine?.walk} /> : <Button look="lime" onClick={() => setAgain(true)}>{t("result.again")}</Button>}{!(direct && !enough) && <Button look="night" busy={busy} disabled={!session.acceptedCount || !enough} onClick={build}>{t("result.buildAnyway")}</Button>}</>}
    {(phase === "queued" || phase === "running") && <>{h("result.building")}{current ? <JobProgress job={current} engine={engine?.id} /> : <Progress value={null} label={t("result.building")} />}<p className="small">{t("result.leave")}</p>{services.kind === "mock" && <p className="small">{t("jobs.simulated")}</p>}{DIRECT && direct ? <AllCaptures /> : <LinkButton look="night" to="/studio/jobs">{t("nav.jobs")}</LinkButton>}</>}
    {DIRECT && direct && phase === "succeeded" && <>{h("direct.readyTitle")}<DirectModel modelId={current!.modelId!} />{repeat}<AllCaptures /></>}
    {phase === "succeeded" && !direct && <><CircleCheckBig size={64} className="good" aria-hidden />{h("result.ready")}<p>{t("result.readyDetail")}</p><LinkButton look="lime" to={`/studio/models/${current!.modelId}`}>{t("result.review")}</LinkButton></>}
    {phase === "failed" && <><CircleAlert size={64} className="poor" aria-hidden />{h("result.failed")}<p>{problem!.what} {direct ? t("direct.failed") : problem!.fix}</p>{current!.error!.retryable ? <Button look="lime" busy={busy} onClick={retry}>{t("common.retry")}</Button> : null}{repeat}</>}
    {phase === "cancelled" && <>{h("result.cancelled")}<Button look="lime" busy={busy} onClick={retry}>{t("result.build")}</Button>{repeat}</>}
    {further && <><Button look="night" busy={busy} onClick={more}>{t("result.more")}</Button><p className="small">{t("result.moreDetail", { done: session.acceptedCount, most: session.maximumPhotos! })}</p></>}
    {phase === "succeeded" && earlier.length > 0 && (DIRECT && direct ? <EarlierModels jobs={earlier} /> : <LinkButton look="night" to={`/studio/models/compare/${dish.id}`}>{t("result.compare")}</LinkButton>)}
    {again && <StartCapture open dishId={dish.id} onClose={() => setAgain(false)} />}
  </section>;
}
