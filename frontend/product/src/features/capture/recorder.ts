import { useCallback, useEffect, useRef, useState } from "react";
import type { ExperimentMode, ExperimentRecord, SheetPose, TrackingMode } from "../../contracts/e06";
import { ServiceError } from "../../contracts/services";
import { findCapability } from "../../lib/capability";
import { useServices } from "../../services";

const KEY = "menuar.record.", MOST = 200;
export const wantsRecord = (id: string) => { try { return sessionStorage.getItem(KEY + id) !== null; } catch { return false; } };
export const keepRecord = (id: string, on: boolean) => { try { if (on) sessionStorage.setItem(KEY + id, "1"); else sessionStorage.removeItem(KEY + id); } catch { /* Asked again next time. */ } };

/**
 * The record of an experiment: where the phone was and what the page said, sent every five seconds. Only after the person agreed to it,
 * which is a question of its own beside saving photos. A lost part is counted in the phone report and never disturbs the capture.
 */
export function useRecorder(id: string, mode: ExperimentMode, live: boolean, camera: () => { picture: { width: number; height: number }; settings: Record<string, unknown> } | null, clock: () => number, lost: (event: string) => void) {
  const { captureSessions } = useServices(), can = Boolean(captureSessions.experiment && captureSessions.records), [on, setOn] = useState(() => can && wantsRecord(id)), waiting = useRef<ExperimentRecord[]>([]), lastPose = useRef(-Infinity), running = useRef(false), look = useRef(camera), gone = useRef(lost);
  look.current = camera;
  gone.current = lost;
  const add = useCallback((record: ExperimentRecord) => { if (running.current && waiting.current.length < MOST) waiting.current.push(record); }, []);
  // The server refuses a whole part when one record in it is not valid, so the two cases are counted apart.
  const missed = useCallback((what: string) => (error: unknown) => gone.current(`${what}_${error instanceof ServiceError && error.code !== "unavailable" ? "refused" : "not_sent"}`), []);
  useEffect(() => {
    if (!on || !live) return;
    let open = true;
    void (async () => {
      const able = await findCapability(), now = look.current(), { frameRate, zoom } = now?.settings ?? {};
      const device = { browser: navigator.userAgent.slice(0, 200), screenWidth: screen.width, screenHeight: screen.height, pixelRatio: devicePixelRatio, landscape: matchMedia("(orientation: landscape)").matches, webxr: able.webxr ?? false, motionSensors: able.motion, ...(now ? { videoWidth: now.picture.width, videoHeight: now.picture.height } : {}), ...(typeof frameRate === "number" ? { frameRate } : {}), ...(typeof zoom === "number" ? { zoom } : {}) };
      const tracking: TrackingMode = able.modes[0] ?? "TRACKING_UNAVAILABLE";
      await captureSessions.experiment!(id, { consent: true, mode, tracking, device });
      if (open) running.current = true;
    })().catch(missed("record_start"));
    const flush = () => { const records = waiting.current.splice(0); if (records.length) void captureSessions.records!(id, records).catch(missed("record_part")); };
    const timer = setInterval(flush, 5000);
    return () => { open = false; clearInterval(timer); flush(); running.current = false; };
  }, [on, live, mode, id, captureSessions, missed]);
  const choose = useCallback((next: boolean) => {
    keepRecord(id, next);
    setOn(next);
    if (!next) { waiting.current = []; void captureSessions.experiment!(id, { consent: false }).catch(() => {}); }
  }, [id, captureSessions]);
  const pose = useCallback((found: SheetPose, time = performance.now()) => {
    if (time - lastPose.current < 500) return;
    lastPose.current = time;
    const { knowledge, coordinateFrame, azimuth, elevation, distance, trackingConfidence, markers, reprojectionError, calibrationId, reason, timestamp } = found;
    add({ kind: "pose", at: timestamp, knowledge, coordinateFrame, azimuth, elevation, distance, trackingConfidence, markers, reprojectionError, calibrationId, reason });
  }, [add]);
  const note = useCallback((kind: "instruction" | "camera", code: string) => add({ kind, at: Math.round(clock()), code }), [add, clock]);
  return { can, on, choose, pose, note };
}
