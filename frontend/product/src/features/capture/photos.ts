import { useCallback, useEffect, useRef, useState } from "react";
import { ServiceError, type FrameAnswer, type ServiceErrorCode } from "../../contracts/services";
import type { CaptureSession, GuidanceCode, GuidanceEvent } from "../../contracts/types";
import { useServices } from "../../services";

export interface Shot { key: number; url: string; accepted: boolean; code: GuidanceCode | null }
type Counts = Pick<CaptureSession, "acceptedCount" | "rejectedCount" | "status" | "stateRevision">;
const total = (counts: Counts) => counts.acceptedCount + counts.rejectedCount;

/**
 * Sends photos one at a time and keeps the server's answer for each. The counts come from the upload,
 * the reason for a refused photo from the guidance socket.
 */
export function usePhotos(session: CaptureSession, event: GuidanceEvent | null) {
  const { captureSessions } = useServices(), [counts, setCounts] = useState<Counts>(session), [shots, setShots] = useState<Shot[]>([]), [sending, setSending] = useState(false), [failed, setFailed] = useState<{ blob: Blob; code: ServiceErrorCode; answers?: FrameAnswer } | null>(null);
  const latest = useRef<Counts>(session), photo = useRef(event?.photo ?? null), busy = useRef(false), urls = useRef<string[]>([]), next = useRef(1);
  useEffect(() => { if (event?.photo) photo.current = event.photo; }, [event]);
  useEffect(() => () => { for (const url of urls.current) URL.revokeObjectURL(url); urls.current = []; }, []);
  const take = useCallback((now: Counts) => { latest.current = now; setCounts(now); }, []);
  // Another tab may add photos or take them back. The server's number tells which count is newer.
  useEffect(() => { if (event?.stateRevision !== undefined && event.stateRevision > (latest.current.stateRevision ?? -1)) take({ ...latest.current, stateRevision: event.stateRevision, acceptedCount: event.viewpoints.filter((point) => point.state === "accepted").length }); }, [event, take]);

  /** Resolves to the new counts, or null when the photo did not arrive. A photo for a decision that is over by now is dropped without a question: the next decision asks again. */
  const send = useCallback(async (blob: Blob, answers?: FrameAnswer): Promise<(Counts & { accepted: boolean }) | null> => {
    if (busy.current) return null;
    busy.current = true;
    setSending(true);
    setFailed(null);
    const heard = photo.current?.id, ask = () => captureSessions.get(session.id).catch(() => null);
    try {
      const before = await ask() ?? latest.current; // Another tab may have added photos.
      let after: Counts;
      try {
        after = await captureSessions.addFrame!(session.id, blob, answers);
      } catch (error) {
        const code = error instanceof ServiceError ? error.code : "unavailable", now = await ask();
        if (now) take(now);
        // The answer can get lost after the photo was saved. The counts tell.
        if (code !== "unavailable" || !now || total(now) <= total(before)) { if (!(answers?.decisionId && code === "conflict" && now?.status === "active")) setFailed({ blob, code, ...(answers ? { answers } : {}) }); return null; }
        after = now;
      }
      // Another tab may take a photo back meanwhile, so a smaller count alone does not mean a refusal.
      const accepted = after.rejectedCount === before.rejectedCount && (after.status === "active" || after.acceptedCount > before.acceptedCount);
      // The socket may still be delivering the photo before this one, so the answer must also agree.
      const answer = () => (photo.current && photo.current.id !== heard && (photo.current.disposition === "accepted") === accepted ? photo.current : null);
      for (let waited = 0; !accepted && waited < 900 && !answer(); waited += 50) await new Promise((done) => setTimeout(done, 50));
      if (!accepted && after.status !== "active") { take(after); return { ...after, accepted }; } // No room was left: the capture ended and this photo was not saved.
      const url = URL.createObjectURL(blob), told = answer();
      urls.current.push(url);
      setShots((all) => [...all, { key: next.current++, url, accepted, code: accepted ? null : (told?.code ?? null) }]);
      take(after);
      return { ...after, accepted };
    } finally {
      busy.current = false;
      setSending(false);
    }
  }, [captureSessions, session.id, take]);

  /** Takes the newest accepted photo back, so that it can be taken again. */
  const undo = useCallback(async () => {
    if (busy.current) return;
    busy.current = true;
    setSending(true);
    try {
      const last = (await captureSessions.photos!(session.id)).at(-1);
      if (!last) return;
      take(await captureSessions.withdraw!(session.id, last.position));
      setShots((all) => { const at = all.findLastIndex((shot) => shot.accepted); return all.filter((_, i) => i !== at); });
    } finally {
      busy.current = false;
      setSending(false);
    }
  }, [captureSessions, session.id, take]);

  return { counts, shots, sending, failed, send, undo: captureSessions.withdraw && captureSessions.photos ? undo : null, discard: useCallback(() => setFailed(null), []) };
}

export type Photos = ReturnType<typeof usePhotos>;

/** Where the accepted photos of this visit were taken, so that the map survives a refresh. Two angles each, in this browser tab only. */
const PLACES = "menuar.capture.places.";
export interface Taken { azimuth: number; elevation: number; /** How many photos were accepted with this one. */ count?: number }
export function placesOf(id: string): Taken[] {
  try {
    const kept = JSON.parse(sessionStorage.getItem(PLACES + id) ?? "[]") as unknown;
    return Array.isArray(kept) ? kept.filter((at): at is Taken => Number.isFinite((at as Taken | null)?.azimuth) && Number.isFinite((at as Taken).elevation)) : [];
  } catch { return []; }
}
export const keepPlaces = (id: string, places: readonly Taken[]) => { try { sessionStorage.setItem(PLACES + id, JSON.stringify(places)); } catch { /* Only the map forgets them. */ } };

const CONSENT = "menuar.capture.consent.";
export const hasConsent = (id: string) => { try { return sessionStorage.getItem(CONSENT + id) !== null; } catch { return false; } };
export const giveConsent = (id: string) => { try { sessionStorage.setItem(CONSENT + id, new Date().toISOString()); } catch { /* Asked again next time. */ } };
