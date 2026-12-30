import { Camera, Check, CircleAlert, ImagePlus, Layers, Pause, Play, SwitchCamera, VideoOff, WifiOff, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { CaptureSession, Dish, GuidanceCode } from "../../contracts/types";
import { Button, Checkbox, Confirm, Dialog, IconButton, Notice, Progress, errorText, useAction } from "../../design";
import { t, type TextKey } from "../../i18n";
import { engineOf, engineText, nextInRound } from "../../lib/engines";
import { IMAGE_TYPES, prepareFrame } from "../../lib/image";
import { ServiceError } from "../../contracts/services";
import { useServices } from "../../services";
import { PROBLEM, useCamera } from "./camera";
import { useGuidance } from "./guidance";
import { giveConsent, hasConsent, usePhotos, type Shot } from "./photos";
import { Plan } from "./Plan";

/** Asked once for each capture, before any photo leaves this device. */
export function Consent({ session, children }: { session: CaptureSession; children(ready: boolean, agree: () => void): React.ReactNode }) {
  const [ticked, setTicked] = useState(() => hasConsent(session.id));
  return <><div className="consent"><Checkbox label={t("consent.label")} hint={t("consent.detail")} checked={ticked} onChange={(event) => setTicked(event.target.checked)} /></div>{children(ticked, () => giveConsent(session.id))}</>;
}

/** What a refused photo needs. The server checks brightness, detail and exact repeats, nothing else. */
const REASON: Partial<Record<GuidanceCode, TextKey>> = { improve_light: "refused.light", tracking_lost: "refused.detail", extra_view: "refused.repeat", too_blurry: "guide.too_blurry" };
export const refusedText = (code: GuidanceCode | null) => t((code && REASON[code]) || "refused.other");

/** Real photos: this device's camera or picture files, sent to the server one at a time. Nothing is taken automatically. */
export function PhotoCapture({ session, dish, held, onDone }: { session: CaptureSession; dish: Dish; held: boolean; onDone(): void }) {
  const services = useServices(), { features } = services, { event, connection } = useGuidance(session.id, true), photos = usePhotos(session, event), { busy, run } = useAction();
  const [paused, setPaused] = useState(false), [asleep, setAsleep] = useState(document.hidden), [offline, setOffline] = useState(!navigator.onLine), [ending, setEnding] = useState(false), [queue, setQueue] = useState<{ done: number; of: number } | null>(null), [fileError, setFileError] = useState<string | null>(null);
  const camera = useCamera(!paused && !asleep && !held), files = useRef<HTMLInputElement>(null), alive = useRef(true);
  const engine = engineOf(features, session), taken = Math.max(photos.counts.acceptedCount, event?.viewpoints.filter((point) => point.state === "accepted").length ?? 0), total = session.plannedCount, minimum = engine?.minimum ?? 1, place = nextInRound(engine, taken);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => { // The camera is released while another app is in front, and comes back by itself.
    const seen = () => setAsleep(document.hidden), net = () => setOffline(!navigator.onLine);
    document.addEventListener("visibilitychange", seen); window.addEventListener("online", net); window.addEventListener("offline", net);
    return () => { document.removeEventListener("visibilitychange", seen); window.removeEventListener("online", net); window.removeEventListener("offline", net); };
  }, []);
  const over = photos.counts.status === "incomplete" || event?.action === "stop_incomplete" || event?.action === "stop_complete";
  useEffect(() => { if (!over) return; const timer = setTimeout(onDone, 900); return () => clearTimeout(timer); }, [over, onDone]); // Long enough to see the last answer.
  const last = photos.shots.at(-1), before = photos.shots.findLast((shot) => shot.accepted), [ghost, setGhost] = useState(false), [open, setOpen] = useState<Shot | null>(null);
  useEffect(() => { // A phone on a stand must not go dark between two photos. Not every browser can promise that.
    if (camera.state !== "live") return;
    let lock: WakeLockSentinel | undefined, live = true;
    navigator.wakeLock?.request("screen").then((got) => { if (live) lock = got; else void got.release(); }, () => {});
    return () => { live = false; void lock?.release().catch(() => {}); };
  }, [camera.state]);
  useEffect(() => { if (last) navigator.vibrate?.(last.accepted ? 40 : [60, 60, 60]); }, [last]);

  const shoot = useCallback(async () => { try { await photos.send(await camera.shoot()); } catch (error) { setFileError(errorText(error)); } }, [photos.send, camera.shoot]);
  async function addFiles(list: FileList | null) {
    const chosen = [...(list ?? [])].sort((a, b) => a.name.localeCompare(b.name, "en", { numeric: true }));
    if (files.current) files.current.value = "";
    setFileError(null);
    let left = total - taken;
    for (const [index, file] of chosen.entries()) {
      if (!alive.current || left <= 0) break;
      setQueue({ done: index, of: chosen.length });
      try {
        const answer = await photos.send(await prepareFrame(file));
        if (!answer) break; // The failed photo waits for "Send again".
        left = total - answer.acceptedCount;
      } catch (error) { setFileError(`${file.name}: ${error instanceof ServiceError && error.code === "invalid" ? t("photo.badType") : errorText(error)}`); }
    }
    setQueue(null);
  }
  const problem = PROBLEM[camera.state], blocked = photos.sending || Boolean(photos.failed) || over || offline || Boolean(queue), ready = camera.state === "live" && !blocked;
  const say = photos.failed ? t("photos.notSent") : photos.sending ? t(queue ? "photos.sendingMany" : "photos.sending", { done: (queue?.done ?? 0) + 1, total: queue?.of ?? 1 }) : last ? (last.accepted ? t("capture.accepted") : refusedText(last.code)) : t("photos.first");
  const tone = photos.failed ? "rejected" : photos.sending || !last ? "" : last.accepted ? "accepted" : "rejected";
  return <div className="live photos">
    <p className={`say ${tone}`} role="status" aria-live="polite">{tone === "accepted" ? <Check size={24} aria-hidden /> : tone === "rejected" ? <CircleAlert size={24} aria-hidden /> : null}{say}</p>
    <div className="finder">
      <video ref={camera.video} muted playsInline aria-label={t("capture.camera")} />
      {camera.state === "live" && !camera.front && <i className="frame-guide" aria-hidden />}{ghost && before && camera.state === "live" && <img className="ghost" src={before.url} alt="" />}
      {camera.state === "asking" && <div className="cover"><p>{t("capture.asking")}</p></div>}
      {problem && !paused && <div className="cover" role="alert"><VideoOff size={28} aria-hidden /><strong>{t(problem[0])}</strong><p className="small">{t(camera.state === "none" ? "photos.noCameraDetail" : camera.state === "insecure" ? "photos.insecureDetail" : problem[1])}</p><Button look="lime" onClick={camera.retry}>{t("common.retry")}</Button></div>}
      {offline && <div className="cover" role="alert"><WifiOff size={28} aria-hidden /><strong>{t("capture.lost")}</strong><p className="small">{t("photos.offline")}</p></div>}
      {!offline && paused && <div className="cover"><strong>{t("capture.paused")}</strong><p className="small">{t("photos.pausedDetail")}</p><Button look="lime" onClick={() => setPaused(false)}><Play size={18} aria-hidden />{t("capture.resume")}</Button></div>}
      {photos.failed && <div className="cover" role="alert"><CircleAlert size={28} aria-hidden /><strong>{t("photos.notSent")}</strong><p className="small">{t(photos.failed.code === "too_large" ? "photos.full" : photos.failed.code === "conflict" ? "photos.closed" : photos.failed.code === "invalid" ? "photos.unreadable" : "photos.notSentDetail")}</p>{photos.failed.code === "unavailable" && <Button look="lime" onClick={() => void photos.send(photos.failed!.blob)}>{t("photos.again")}</Button>}<Button look="night" onClick={photos.discard}>{t("photos.discard")}</Button></div>}
    </div>
    <div className="plan-row"><Plan taken={taken} total={total} round={place} />
    <div className="tally wide"><div className="row between"><strong className="num">{t("photos.count", { done: taken, total })}</strong>{photos.counts.rejectedCount > 0 && <span className="small num">{t("photos.refused", { count: photos.counts.rejectedCount })}</span>}</div><Progress value={taken / total} label={t("photos.count", { done: taken, total })} />
      <p className="small">{place ? t(place.round === 1 ? "photos.round1" : "photos.round2", { place: place.place, of: place.of }) : t(taken ? "photos.next" : "photos.walk")} {t("photos.untracked")}</p></div></div>
    {photos.shots.length > 0 && <ul className="shots" aria-label={t("photos.recent")}>{photos.shots.slice(-8).reverse().map((shot) => <li key={shot.key} className={shot.accepted ? "accepted" : "rejected"}><button type="button" onClick={() => setOpen(shot)}><img src={shot.url} alt="" /><span>{shot.accepted ? <Check size={14} aria-hidden /> : <X size={14} aria-hidden />}<span className="sr">{t("photos.open", { result: shot.accepted ? t("capture.accepted") : refusedText(shot.code) })}</span></span></button></li>)}</ul>}
    <div className="shutter-row"><Button look="night" onClick={() => setPaused(!paused)}>{paused ? <Play size={18} aria-hidden /> : <Pause size={18} aria-hidden />}{t(paused ? "capture.resume" : "capture.pause")}</Button>
      <button type="button" className="shutter" aria-label={t("capture.shutter")} disabled={!ready} onClick={shoot}><Camera size={26} aria-hidden /></button>
      <Button look="night" disabled={taken < minimum || blocked} onClick={() => setEnding(true)}>{t("photos.finish")}</Button></div>
    <div className="source">{taken < minimum && <p className="small">{t("photos.minimum", { count: minimum })}</p>}
      <div className="row"><input ref={files} type="file" hidden multiple data-testid="frame-input" accept={IMAGE_TYPES.join(",")} onChange={(event) => void addFiles(event.target.files)} /><Button look="night" disabled={blocked} onClick={() => files.current?.click()}><ImagePlus size={18} aria-hidden />{t("photos.files")}</Button>{before && camera.state === "live" && <Button look="night" aria-pressed={ghost} onClick={() => setGhost(!ghost)}><Layers size={18} aria-hidden />{t(ghost ? "photos.ghostOff" : "photos.ghostOn")}</Button>}{camera.canSwitch && <IconButton look="night" label={t("capture.switch")} icon={SwitchCamera} onClick={camera.next} />}</div>
      {fileError && <Notice tone="bad" role="alert">{fileError}</Notice>}
      {connection === "interrupted" && !offline && <p className="small" role="status">{t("photos.reconnecting")}</p>}
      <p className="small">{t(camera.front && camera.state === "live" ? "capture.front" : "photos.note")}</p></div>
    <Confirm open={ending} danger={false} busy={busy} title={t("photos.finishTitle")} detail={`${t("photos.finishDetail", { done: taken, total })} ${engine ? engineText(engine.id)?.limits ?? "" : ""}`} confirm={t("photos.finish")} cancel={t("photos.more")} onClose={() => setEnding(false)} onConfirm={() => run(() => services.captureSessions.setStatus(session.id, "incomplete"), () => { setEnding(false); onDone(); })} />
    <Dialog open={open !== null} title={open ? (open.accepted ? t("capture.accepted") : refusedText(open.code)) : ""} onClose={() => setOpen(null)}>{open && <img className="shot-full" src={open.url} alt={t("photos.taken")} />}<p className="small muted">{t("photos.lookClosely")}</p></Dialog>
    <span className="sr">{dish.name}</span>
  </div>;
}
