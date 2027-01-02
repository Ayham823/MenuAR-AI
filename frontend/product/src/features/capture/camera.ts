import { ServiceError } from "../../contracts/services";
import type { TextKey } from "../../i18n";
import { encode, FRAME } from "../../lib/image";
import { useCallback, useEffect, useRef, useState } from "react";

export type CameraState = "off" | "asking" | "live" | "denied" | "none" | "busy" | "insecure";

export const PROBLEM: Partial<Record<CameraState, [TextKey, TextKey]>> = { denied: ["capture.denied", "capture.deniedDetail"], none: ["capture.noCamera", "capture.noCameraDetail"], busy: ["capture.busy", "capture.busyDetail"], insecure: ["capture.insecure", "capture.insecureDetail"] };

export function cameraFailure(error: unknown): CameraState {
  const name = error instanceof DOMException || error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "none";
  return "busy";
}

/**
 * This device's camera in one <video> element. A frame is read only when `shoot` is called, which the
 * photo screens do after the person agreed and pressed the shutter or started a walk. The simulator never calls it.
 */
export function useCamera(enabled: boolean) {
  const video = useRef<HTMLVideoElement>(null), [state, setState] = useState<CameraState>("off"), [devices, setDevices] = useState<string[]>([]), [device, setDevice] = useState<string>(), [front, setFront] = useState(false), [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!enabled) { setState("off"); return; }
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) { setState("insecure"); return; }
    let stream: MediaStream | undefined, live = true;
    setState("asking");
    navigator.mediaDevices.getUserMedia({ audio: false, video: { width: { ideal: 1920 }, ...(device ? { deviceId: { exact: device } } : { facingMode: { ideal: "environment" } }) } }).then(async (media) => {
      if (!live) return media.getTracks().forEach((track) => track.stop());
      stream = media;
      const track = media.getVideoTracks()[0];
      track?.addEventListener("ended", () => live && setState("busy"));
      // A phone call mutes the picture for a while. The browser gives it back by itself.
      track?.addEventListener("mute", () => live && setState("busy"));
      track?.addEventListener("unmute", () => live && setState("live"));
      setFront(track?.getSettings().facingMode === "user");
      if (video.current) { video.current.srcObject = media; await video.current.play().catch(() => {}); }
      if (!live) return;
      setState(track && (track.readyState === "ended" || track.muted) ? "busy" : "live"); // It may have been taken away while the picture started.
      const all = await navigator.mediaDevices.enumerateDevices();
      if (live) setDevices(all.filter((item) => item.kind === "videoinput").map((item) => item.deviceId));
    }).catch((error: unknown) => { if (live) setState(cameraFailure(error)); });
    return () => { live = false; stream?.getTracks().forEach((track) => track.stop()); if (video.current) video.current.srcObject = null; };
  }, [enabled, device, attempt]);
  const next = useCallback(() => setDevice((now) => { const track = (video.current?.srcObject as MediaStream | null)?.getVideoTracks()[0], index = devices.indexOf(now ?? track?.getSettings().deviceId ?? ""); return devices[(index + 1) % devices.length]; }), [devices]);
  const shoot = useCallback(async (side: number = FRAME.side) => {
    const element = video.current;
    if (!element?.videoWidth || !element.srcObject) throw new ServiceError("invalid", "camera");
    return encode(element, element.videoWidth, element.videoHeight, side, FRAME.type, FRAME.quality);
  }, []);
  /** What the browser tells about the running camera, for the report. Device and group numbers are left out. */
  const details = useCallback(() => {
    const track = (video.current?.srcObject as MediaStream | null)?.getVideoTracks()[0];
    if (!track) return null;
    const plain = (all: object) => Object.fromEntries(Object.entries(all).filter(([name]) => name !== "deviceId" && name !== "groupId"));
    const shown = video.current!.getVideoPlaybackQuality?.();
    return { browserDropped: shown ? { pictures: shown.totalVideoFrames, dropped: shown.droppedVideoFrames } : null, picture: { width: video.current!.videoWidth, height: video.current!.videoHeight }, settings: plain(track.getSettings()) as Record<string, unknown>, capabilities: track.getCapabilities ? plain(track.getCapabilities()) : null };
  }, []);
  return { video, state, front, shoot, details, canSwitch: devices.length > 1, next, retry: () => setAttempt((n) => n + 1) };
}

/** Another app is in front, or the connection is gone. */
export function usePresence() {
  const [asleep, setAsleep] = useState(document.hidden), [offline, setOffline] = useState(!navigator.onLine);
  useEffect(() => {
    const seen = () => setAsleep(document.hidden), net = () => setOffline(!navigator.onLine);
    document.addEventListener("visibilitychange", seen); window.addEventListener("online", net); window.addEventListener("offline", net);
    return () => { document.removeEventListener("visibilitychange", seen); window.removeEventListener("online", net); window.removeEventListener("offline", net); };
  }, []);
  return { asleep, offline };
}
/** The screen must not go dark between two photos. Not every browser can promise that. */
export function useWakeLock(on: boolean) {
  useEffect(() => {
    if (!on) return;
    let lock: WakeLockSentinel | undefined, live = true;
    navigator.wakeLock?.request("screen").then((got) => { if (live) lock = got; else void got.release(); }, () => {});
    return () => { live = false; void lock?.release().catch(() => {}); };
  }, [on]);
}
