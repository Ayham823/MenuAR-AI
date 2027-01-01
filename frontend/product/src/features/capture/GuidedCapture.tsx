import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, Camera, Check, CircleAlert, CircleCheckBig, CircleHelp, Download, Hand, Pause, Play, ScanSearch, SwitchCamera, ZoomIn, ZoomOut, type LucideIcon } from "lucide-react";
import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import type { DecisionState, SheetPose } from "../../contracts/e06";
import type { CaptureSession, Dish, GuidanceConnection, GuidanceEvent } from "../../contracts/types";
import { Button, Confirm, IconButton, Notice, Segmented, errorText, useAction } from "../../design";
import { t } from "../../i18n";
import { engineOf, engineText } from "../../lib/engines";
import { findCapability } from "../../lib/capability";
import { saveFile } from "../../lib/file";
import { Follower, followed, holdOf, offsetTo, TONE, type Instruction, type Now } from "../../lib/follow";
import { Meter } from "../../lib/meter";
import type { Tracked } from "../../lib/sheet/tracker";
import { useServices } from "../../services";
import { useFeatures } from "../../services/hooks";
import { useCamera, usePresence, useWakeLock } from "./camera";
import { Compass, type Taken } from "./Compass";
import { CameraCover, NotSent, refusedText } from "./PhotoCapture";
import { hasConsent, type Photos } from "./photos";
import { useTracking } from "./tracking";

const ARROW: Partial<Record<Instruction, [LucideIcon, string]>> = { right: [ArrowRight, "right"], right_little: [ArrowRight, "right"], left: [ArrowLeft, "left"], left_little: [ArrowLeft, "left"], raise: [ArrowUp, "up"], lower: [ArrowDown, "down"], closer: [ZoomIn, "mid"], farther: [ZoomOut, "mid"] };
const SIGN = { ready: CircleCheckBig, adjust: Hand, invalid: CircleAlert, unknown: CircleHelp };
/** A new answer changes the page at most this often, unless the instruction itself is new. */
const DRAW_MS = 120;
/** A photo must match the place that is sent with it. */
const FRESH_MS = 400;

interface View { instruction: Instruction; tracked: Tracked | null; lost: boolean; still: boolean }

/** Research names the place, this page leads there and takes the photo once the phone has arrived. One instruction at a time. */
export function GuidedCapture({ session, dish, held, event, connection, photos, onPlain, onDone }: { session: CaptureSession; dish: Dish; held: boolean; event: GuidanceEvent; connection: GuidanceConnection; photos: Photos; onPlain(): void; onDone(): void }) {
  const services = useServices(), { captureSessions } = services, engine = engineOf(useFeatures(), session), { asleep, offline } = usePresence(), { busy, run } = useAction();
  const [paused, setPaused] = useState(false), [automatic, setAutomatic] = useState(true), [ending, setEnding] = useState(false), [taking, setTaking] = useState(false), [taken, setTaken] = useState<Taken[]>([]), [view, setView] = useState<View>({ instruction: "waiting", tracked: null, lost: true, still: false }), [problem, setProblem] = useState<string | null>(null), [flash, setFlash] = useState(false);
  const camera = useCamera(!paused && !asleep && !held), [meter] = useState(() => new Meter()), [follower] = useState(() => new Follower());
  const research = event.research ?? null, done = Math.max(photos.counts.acceptedCount, event.viewpoints.filter((point) => point.state === "accepted").length), total = session.plannedCount, minimum = engine?.minimum ?? 1;
  const over = photos.counts.status === "incomplete" || event.action === "stop_incomplete" || event.action === "stop_complete", live = camera.state === "live" && !over;

  // The server's clock, as far as its last message tells. The message's own travel time stays unknown and small.
  const ahead = useRef({ sequence: -1, ms: 0 });
  if (event.sequence !== ahead.current.sequence) ahead.current = { sequence: event.sequence, ms: event.serverTime ? event.serverTime - Date.now() : 0 };
  const clock = useCallback(() => Date.now() + ahead.current.ms, []);
  const now = (): Now => ({ stateRevision: event.stateRevision ?? -1, capturesSha256: event.capturesSha256 ?? "", clock: clock() });
  const decision = followed(research, now()), latest = useRef<{ tracked: Tracked; time: number } | null>(null), drawn = useRef(0), lastPhoto = useRef(-Infinity), working = useRef(false);

  const report = useCallback(async (decisionId: string, state: DecisionState | "CANCELLED", pose?: SheetPose) => {
    const answer = await captureSessions.report!(session.id, { decisionId, event: state, ...(pose ? { pose } : {}) }).catch(() => null);
    meter.event(`${state.toLowerCase()}_${answer ? (answer.accepted ? "accepted" : answer.reason ?? "refused") : "not_sent"}`);
    return answer?.accepted ?? false;
  }, [captureSessions, session.id, meter]);

  /** The newest place, if it still belongs to the picture that the camera shows. */
  const placeNow = () => { const last = latest.current; return last && performance.now() - last.time < FRESH_MS && last.tracked.pose.azimuth !== null ? last.tracked.pose : null; };
  async function take(how: "automatic" | "pressed") {
    if (working.current || !live) return;
    working.current = true;
    setTaking(true);
    setProblem(null);
    const begun = performance.now();
    try {
      const aim = followed(research, now()), there = placeNow(), answers = aim && there && follower.arrived && (research?.state === "REACHED" || await report(aim.decisionId, "REACHED", there));
      if (how === "automatic" && !answers) return;
      const pose = placeNow();
      if (how === "automatic" && (!pose || follower.instruction !== "reached")) return; // The phone moved while the server answered.
      const picture = camera.shoot();
      setFlash(true);
      const blob = await picture, before = photos.counts.acceptedCount, after = await photos.send(blob, aim && answers && pose ? { decisionId: aim.decisionId, pose } : undefined), good = after !== null && after.acceptedCount > before;
      meter.photo(after === null ? "not_sent" : good ? "accepted" : "refused", how, performance.now() - begun, aim?.targetPose && pose ? offsetTo(aim.targetPose, { azimuth: pose.azimuth!, elevation: pose.elevation! }).total : null);
      if (good && pose) setTaken((all) => [...all, { azimuth: pose.azimuth!, elevation: pose.elevation! }]);
      navigator.vibrate?.(good ? 40 : [60, 60, 60]);
    } catch (error) {
      setProblem(errorText(error));
    } finally {
      lastPhoto.current = performance.now();
      working.current = false;
      setTaking(false);
      setFlash(false);
    }
  }

  const open = live && !offline && connection === "live" && !photos.failed && !ending;
  const step = (tracked: Tracked | null) => {
    const time = performance.now(), aim = followed(research, now()), before = follower.instruction, instruction = follower.next(research, now(), tracked, time);
    meter.target(aim?.decisionId ?? null, time);
    if (instruction !== before) meter.say(instruction);
    if (instruction !== before || time - drawn.current > DRAW_MS) { drawn.current = time; setView({ instruction, tracked, lost: follower.lost, still: follower.still }); }
    if (holdOf({ automatic, consent: hasConsent(session.id), open, busy: working.current || photos.sending, decision: aim, instruction, sinceLast: time - lastPhoto.current }) === null) void take("automatic");
  };
  const broken = useTracking(camera.video, live, research?.calibration ?? null, clock, (tracked, age) => { latest.current = { tracked, time: performance.now() - age }; meter.frame(tracked, age); step(tracked); });
  const idle = useEffectEvent(() => { if (!latest.current || performance.now() - latest.current.time > 600) step(null); });
  useEffect(() => { const timer = setInterval(() => idle(), 300); return () => clearInterval(timer); }, []); // Camera pictures can stop coming.

  // What became of the decision: lost from sight, found again, or left after an arrival.
  const moved = !follower.arrived && research?.state === "REACHED" && !view.lost, wish: DecisionState | null = !decision || !live || taking ? null : view.lost && research?.state !== "TRACKING_LOST" ? "TRACKING_LOST" : (!view.lost && research?.state === "TRACKING_LOST") || moved ? "ACTIVE" : null;
  useEffect(() => { if (wish && decision) void report(decision.decisionId, wish); }, [wish, decision?.decisionId, report]);

  useWakeLock(live);
  useEffect(() => { if (connection === "interrupted") meter.event("connection_lost"); }, [connection, meter]);
  useEffect(() => { if (camera.state !== "off" && camera.state !== "asking") meter.event(`camera_${camera.state}`); }, [camera.state, meter]);
  useEffect(() => { if (asleep) meter.event("page_hidden"); }, [asleep, meter]);
  useEffect(() => { if (!over) return; const timer = setTimeout(onDone, 900); return () => clearTimeout(timer); }, [over, onDone]);

  const download = () => run(async () => { const text = JSON.stringify(meter.report({ capability: await findCapability(), camera: camera.details() }), null, 1); saveFile(new Blob([text], { type: "application/json" }), "menuar-phone-report.json"); });
  const last = photos.shots.at(-1), fresh = last && performance.now() - lastPhoto.current < 1200, pose = view.tracked?.pose ?? null, tone = broken ? "invalid" : TONE[view.instruction], Sign = taking ? Camera : view.instruction === "find_sheet" ? ScanSearch : SIGN[tone], [Arrow, side] = ARROW[view.instruction] ?? [];
  const say = broken ? t("guided.broken") : photos.failed ? t("photos.notSent") : taking ? t("guided.taking") : fresh ? (last.accepted ? t("capture.accepted") : refusedText(last.code)) : view.instruction === "reached" && !automatic ? t("guided.press") : view.instruction === "waiting" && !done ? t("guided.first") : t(`guided.${view.instruction}`);
  const sure = pose?.trackingConfidence ?? null, off = decision?.targetPose && pose?.elevation !== null && pose ? decision.targetPose.elevation - pose.elevation : null;
  return <div className={`live photos guided ${tone}`}>
    <p className="say" role="status" aria-live="polite" data-instruction={view.instruction}><Sign size={24} aria-hidden />{say}</p>
    <div className="finder tall">
      <video ref={camera.video} muted playsInline aria-label={t("capture.camera")} />
      {live && !camera.front && <i className="frame-guide" aria-hidden />}
      {live && !taking && Arrow && <span className={`arrow ${side}`}><Arrow size={44} aria-hidden /></span>}
      {flash && <i className="shot-flash" aria-hidden />}
      <CameraCover camera={camera} offline={offline} paused={paused} files={false} />
      {!offline && paused && <div className="cover"><strong>{t("capture.paused")}</strong><p className="small">{t("photos.pausedDetail")}</p><Button look="lime" onClick={() => setPaused(false)}><Play size={18} aria-hidden />{t("capture.resume")}</Button></div>}
      {photos.failed && <NotSent code={photos.failed.code} onAgain={() => void photos.send(photos.failed!.blob, photos.failed!.answers)} onDiscard={photos.discard} />}
    </div>
    <div className="plan-row"><Compass pose={pose} target={decision?.targetPose ?? null} taken={taken} />
      <div className="tally wide"><strong className="num" data-testid="accepted">{t("photos.count", { done, total })}</strong><p className="small">{t("guided.coverage")}</p>
        <ul className="signals small"><li className={sure === null ? "unknown" : sure >= 0.5 ? "ready" : "adjust"}>{t("guided.place")}: <strong>{t(sure === null ? "guided.placeUnknown" : sure >= 0.5 ? "guided.placeGood" : "guided.placeWeak")}</strong></li><li className={view.still ? "ready" : "unknown"}>{t("guided.phone")}: <strong>{t(view.still ? "guided.phoneStill" : "guided.phoneMoving")}</strong></li><li className={off === null ? "unknown" : Math.abs(off) <= 4 ? "ready" : "adjust"}>{t("capture.height")}: <strong>{t(off === null ? "level.unknown" : Math.abs(off) <= 4 ? "level.ok" : off > 0 ? "guided.tooLow" : "guided.tooHigh")}</strong></li></ul></div></div>
    <div className="shutter-row"><Segmented label={t("capture.mode")} value={automatic ? "auto" : "manual"} onChange={(mode) => setAutomatic(mode === "auto")} options={[{ value: "auto", label: t("capture.auto") }, { value: "manual", label: t("capture.manual") }]} />
      <button type="button" className="shutter" aria-label={t("capture.shutter")} disabled={!open || taking || photos.sending} onClick={() => void take("pressed")}><Camera size={26} aria-hidden /></button>
      <Button look="night" disabled={done < minimum || taking || photos.sending || Boolean(photos.failed) || over} onClick={() => setEnding(true)}>{t("photos.finish")}</Button></div>
    <div className="source"><div className="row"><Button look="night" onClick={() => setPaused(!paused)}>{paused ? <Play size={18} aria-hidden /> : <Pause size={18} aria-hidden />}{t(paused ? "capture.resume" : "capture.pause")}</Button>{decision && <Button look="night" disabled={taking} onClick={() => void report(decision.decisionId, "CANCELLED")}>{t("guided.skip")}</Button>}{camera.canSwitch && <IconButton look="night" label={t("capture.switch")} icon={SwitchCamera} onClick={camera.next} />}</div>
      {problem && <Notice tone="bad" role="alert">{problem}</Notice>}
      {connection === "interrupted" && !offline && <p className="small" role="status">{t("photos.reconnecting")}</p>}
      {done < minimum && <p className="small">{t("photos.minimum", { count: minimum })}</p>}
      <p className="small">{t(camera.front && camera.state === "live" ? "capture.front" : "guided.note")}</p>
      <div className="row"><Button look="night" disabled={taking || photos.sending} onClick={onPlain}>{t("guided.plain")}</Button><Button look="night" busy={busy && !ending} onClick={download}><Download size={18} aria-hidden />{t("guided.report")}</Button></div></div>
    <Confirm open={ending} danger={false} busy={busy} title={t("photos.finishTitle")} detail={`${t("photos.finishDetail", { done, total })} ${engine ? engineText(engine.id)?.limits ?? "" : ""}`} confirm={t("photos.finish")} cancel={t("photos.more")} onClose={() => setEnding(false)} onConfirm={() => run(() => captureSessions.setStatus(session.id, "incomplete"), () => { setEnding(false); onDone(); })} />
    <span className="sr">{dish.name}</span>{over && <Check className="sr" aria-hidden />}
  </div>;
}
