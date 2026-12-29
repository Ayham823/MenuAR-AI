import { useCallback, useEffect, useRef, useState } from "react";

export type CameraState = "off" | "asking" | "live" | "denied" | "none" | "busy" | "insecure";

export function cameraFailure(error: unknown): CameraState {
  const name = error instanceof DOMException || error instanceof Error ? error.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "denied";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "none";
  return "busy";
}

/**
 * A local preview of this device's camera. The stream goes to one <video> element and nowhere else:
 * no frame is read, stored or sent. Real capture belongs to the camera and quality engines.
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
      setFront(track?.getSettings().facingMode === "user");
      if (video.current) { video.current.srcObject = media; await video.current.play().catch(() => {}); }
      setState("live");
      const all = await navigator.mediaDevices.enumerateDevices();
      if (live) setDevices(all.filter((item) => item.kind === "videoinput").map((item) => item.deviceId));
    }).catch((error: unknown) => { if (live) setState(cameraFailure(error)); });
    return () => { live = false; stream?.getTracks().forEach((track) => track.stop()); if (video.current) video.current.srcObject = null; };
  }, [enabled, device, attempt]);
  const next = useCallback(() => setDevice((now) => { const track = (video.current?.srcObject as MediaStream | null)?.getVideoTracks()[0], index = devices.indexOf(now ?? track?.getSettings().deviceId ?? ""); return devices[(index + 1) % devices.length]; }), [devices]);
  return { video, state, front, canSwitch: devices.length > 1, next, retry: () => setAttempt((n) => n + 1) };
}
