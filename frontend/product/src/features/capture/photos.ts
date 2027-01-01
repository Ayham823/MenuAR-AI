import { useCallback, useEffect, useRef, useState } from "react";
import { ServiceError, type FrameAnswer, type ServiceErrorCode } from "../../contracts/services";
import type { CaptureSession, GuidanceCode, GuidanceEvent } from "../../contracts/types";
import { useServices } from "../../services";

export interface Shot { key: number; url: string; accepted: boolean; code: GuidanceCode | null }
type Counts = Pick<CaptureSession, "acceptedCount" | "rejectedCount" | "status">;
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

  /** Resolves to the new counts, or null when the photo did not arrive. A photo for a decision that is over by now is dropped without a question: the next decision asks again. */
  const send = useCallback(async (blob: Blob, answers?: FrameAnswer): Promise<Counts | null> => {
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
        if (code !== "unavailable" || !now || total(now) <= total(before)) { if (!(answers && code === "conflict" && now?.status === "active")) setFailed({ blob, code, ...(answers ? { answers } : {}) }); return null; }
        after = now;
      }
      const accepted = after.acceptedCount > before.acceptedCount;
      // The socket may still be delivering the photo before this one, so the answer must also agree.
      const answer = () => (photo.current && photo.current.id !== heard && (photo.current.disposition === "accepted") === accepted ? photo.current : null);
      for (let waited = 0; !accepted && waited < 900 && !answer(); waited += 50) await new Promise((done) => setTimeout(done, 50));
      const url = URL.createObjectURL(blob), told = answer();
      urls.current.push(url);
      setShots((all) => [...all, { key: next.current++, url, accepted, code: accepted ? null : (told?.code ?? null) }]);
      take(after);
      return after;
    } finally {
      busy.current = false;
      setSending(false);
    }
  }, [captureSessions, session.id, take]);

  return { counts, shots, sending, failed, send, discard: useCallback(() => setFailed(null), []) };
}

export type Photos = ReturnType<typeof usePhotos>;

const CONSENT = "menuar.capture.consent.";
export const hasConsent = (id: string) => { try { return sessionStorage.getItem(CONSENT + id) !== null; } catch { return false; } };
export const giveConsent = (id: string) => { try { sessionStorage.setItem(CONSENT + id, new Date().toISOString()); } catch { /* Asked again next time. */ } };
