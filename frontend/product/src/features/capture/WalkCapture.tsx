import { Camera, CircleAlert, Pause, Play, SwitchCamera } from "lucide-react";
import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import type { WalkPlan } from "../../contracts/services";
import { ServiceError, type ServiceErrorCode } from "../../contracts/services";
import type { CaptureSession, Dish, GuidanceCode, GuidanceEvent } from "../../contracts/types";
import { Button, Confirm, IconButton, useAction } from "../../design";
import { t, type TextKey } from "../../i18n";
import { engineOf, walkSeconds } from "../../lib/engines";
import { useServices } from "../../services";
import { useFeatures } from "../../services/hooks";
import { usePresence, useCamera, useWakeLock } from "./camera";
import { useGuidance } from "./guidance";
import { CameraCover, NotSent } from "./PhotoCapture";

type Counts = Pick<CaptureSession, "acceptedCount" | "rejectedCount" | "status">;
/** What a refused photo means on a walk. A repeat is no fault: the person stood still for a moment. */
const HINT: Partial<Record<GuidanceCode, TextKey>> = { extra_view: "walk.standing", too_blurry: "walk.slower", improve_light: "walk.light", tracking_lost: "walk.lost" };
const HINT_MS = 1800;

/**
 * Takes a photo on a timer and sends them one at a time, in order, because the engine reads them as one series.
 * While a photo is on its way the timer skips its turn, so a slow connection means fewer photos and never a queue.
 */
function useWalk(session: CaptureSession, plan: WalkPlan, shoot: (side: number) => Promise<Blob>, event: GuidanceEvent | null) {
  const { captureSessions } = useServices(), [counts, setCounts] = useState<Counts>(session), [going, setGoing] = useState(false), [sending, setSending] = useState(false), [failed, setFailed] = useState<{ blob: Blob; code: ServiceErrorCode } | null>(null), [slow, setSlow] = useState(false), [hint, setHint] = useState<GuidanceCode | null>(null), [before, setBefore] = useState<string | null>(null);
  const busy = useRef(false), skipped = useRef(0), known = useRef<Counts>(session), heard = useRef<string | null>(null);
  useEffect(() => () => { if (before) URL.revokeObjectURL(before); }, [before]);

  /** The same photo can be sent twice: the adapter gives it one key, and the server keeps it once. */
  const deliver = useCallback(async (blob: Blob) => {
    busy.current = true;
    setSending(true);
    setFailed(null);
    try {
      const now = await captureSessions.addFrame!(session.id, blob);
      if (now.acceptedCount > known.current.acceptedCount) setBefore(URL.createObjectURL(blob));
      known.current = now;
      setCounts(now);
      return true;
    } catch (error) {
      setGoing(false);
      const now = await captureSessions.get(session.id).catch(() => null);
      if (now) setCounts(now);
      setFailed({ blob, code: error instanceof ServiceError ? error.code : "unavailable" });
      return false;
    } finally {
      busy.current = false;
      setSending(false);
    }
  }, [captureSessions, session.id]);

  const tick = useEffectEvent(async () => {
    if (busy.current) { skipped.current += 1; if (skipped.current > 1) setSlow(true); return; }
    if (skipped.current < 2) setSlow(false);
    skipped.current = 0;
    busy.current = true;
    let blob: Blob;
    try { blob = await shoot(plan.longestSide); } catch { busy.current = false; setGoing(false); return; } // The camera went away. Its own notice says why.
    await deliver(blob);
  });
  useEffect(() => {
    if (!going) return;
    void tick();
    const timer = setInterval(() => void tick(), plan.secondsBetweenPhotos * 1000);
    return () => { clearInterval(timer); skipped.current = 0; setSlow(false); };
  }, [going, plan.secondsBetweenPhotos]);

  const photo = event?.photo;
  useEffect(() => {
    if (!photo || photo.id === heard.current) return;
    heard.current = photo.id;
    if (photo.disposition === "rejected" && photo.code) setHint(photo.code);
  }, [photo]);
  useEffect(() => { if (!hint) return; const timer = setTimeout(() => setHint(null), HINT_MS); return () => clearTimeout(timer); }, [hint, photo]);

  return { counts, going, sending, failed, slow, hint, before, start: () => setGoing(true), stop: useCallback(() => setGoing(false), []), discard: () => setFailed(null), again: async () => { if (failed && !busy.current) await deliver(failed.blob); } };
}

/** One slow walk around the dish. Photos start with a press, never by themselves, and stop whenever the person might not be walking. */
export function WalkCapture({ session, dish, plan, held, onDone }: { session: CaptureSession; dish: Dish; plan: WalkPlan; held: boolean; onDone(): void }) {
  const services = useServices(), engine = engineOf(useFeatures(), session), { event, connection } = useGuidance(session.id, true), { asleep, offline } = usePresence(), { busy, run } = useAction(), [ending, setEnding] = useState(false);
  const camera = useCamera(!asleep && !held), walk = useWalk(session, plan, camera.shoot, event), { counts, going, failed, stop } = walk;
  const done = counts.acceptedCount, total = session.plannedCount, minimum = engine?.minimum ?? 1, over = counts.status !== "active" && counts.status !== "paused", can = camera.state === "live" && !offline && !failed && !over;
  useWakeLock(camera.state === "live");
  useEffect(() => { if (!can) stop(); }, [can, stop]);
  useEffect(() => { if (failed && !over) navigator.vibrate?.([60, 60, 60]); }, [failed, over]); // They may be looking at the dish.
  useEffect(() => { if (!over) return; navigator.vibrate?.(200); const timer = setTimeout(onDone, 900); return () => clearTimeout(timer); }, [over, onDone]);

  const say = over ? "walk.closed" : failed ? "photos.notSent" : !going ? (done ? "walk.paused" : "walk.ready") : walk.slow ? "walk.slow" : (walk.hint && HINT[walk.hint]) || "walk.going";
  return <div className="live photos walk">
    <p className={`say ${failed && !over ? "rejected" : ""}`} role="status" aria-live="polite">{failed && !over && <CircleAlert size={24} aria-hidden />}{t(say)}</p>
    <div className="finder">
      <video ref={camera.video} muted playsInline aria-label={t("capture.camera")} />
      {camera.state === "live" && !camera.front && <i className="frame-guide" aria-hidden />}
      {!going && walk.before && camera.state === "live" && <img className="ghost" src={walk.before} alt="" />}
      <CameraCover camera={camera} offline={offline} files={false} />
      {failed && !over && <NotSent code={failed.code} onAgain={() => void walk.again()} onDiscard={walk.discard} />}
    </div>
    <div className="walk-count"><strong className="num" data-testid="walk-count">{done === 1 ? t("walk.countOne") : t("walk.count", { count: done })}</strong><span className="small">{t(done >= minimum ? "walk.enough" : minimum >= total ? "walk.all" : "walk.range", { minimum, total })}{counts.rejectedCount > 0 && ` ${t("photos.refused", { count: counts.rejectedCount })}.`}</span></div>
    <div className="shutter-row"><span>{camera.canSwitch && !going && <IconButton look="night" label={t("capture.switch")} icon={SwitchCamera} onClick={camera.next} />}</span>
      <button type="button" className="shutter" aria-label={t(going ? "capture.pause" : done ? "walk.goOn" : "walk.start")} disabled={!going && !can} onClick={going ? stop : walk.start}>{going ? <Pause size={28} aria-hidden /> : done ? <Play size={28} aria-hidden /> : <Camera size={26} aria-hidden />}</button>
      <Button look="night" disabled={done < minimum || over || Boolean(failed)} onClick={() => { stop(); setEnding(true); }}>{t("photos.finish")}</Button></div>
    <div className="source"><ul className="walk-tips small"><li>{t("walk.pace", { seconds: walkSeconds(plan, total), half: Math.round(total / 2) })}</li><li>{t("walk.low")}</li><li>{t("walk.gap")}</li>{!going && done > 0 && <li>{t(walk.before ? "walk.ghost" : "walk.place")}</li>}</ul>
      {connection === "interrupted" && !offline && <p className="small" role="status">{t("photos.reconnecting")}</p>}
      <p className="small">{t(camera.front && camera.state === "live" ? "capture.front" : "walk.note")}</p></div>
    <Confirm open={ending} danger={false} busy={busy || walk.sending} title={t("photos.finishTitle")} detail={t("walk.finishDetail", { done })} confirm={t("photos.finish")} cancel={t("photos.more")} onClose={() => setEnding(false)} onConfirm={() => run(() => services.captureSessions.setStatus(session.id, "incomplete"), () => { setEnding(false); onDone(); })} />
    <span className="sr">{dish.name}</span>
  </div>;
}
