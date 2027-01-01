import type { TrackingMode } from "../contracts/e06";

/**
 * What this browser offers for finding the phone's place. Only asked, never guessed from its name.
 * `motion` is the phone's turning and shaking without any place: it can't replace the sheet.
 */
export interface Capability {
  secure: boolean; camera: boolean; worker: boolean; videoFrames: boolean;
  /** WebXR with an augmented view. This is the only way a web page gets a place without a printed sheet. */
  webxr: boolean | null;
  motion: "ready" | "needs_permission" | "none";
  wakeLock: boolean;
  modes: TrackingMode[];
}
interface Xr { isSessionSupported(mode: string): Promise<boolean> }
type Asks = { requestPermission?: () => Promise<string> };

export async function findCapability(scope: typeof globalThis = globalThis): Promise<Capability> {
  const nav = scope.navigator as Navigator & { xr?: Xr }, motionEvent = (scope as { DeviceMotionEvent?: Asks }).DeviceMotionEvent;
  const camera = Boolean(nav.mediaDevices?.getUserMedia), worker = typeof scope.Worker === "function";
  const webxr = nav.xr ? await nav.xr.isSessionSupported("immersive-ar").catch(() => null) : false;
  const modes: TrackingMode[] = [...(camera && worker ? ["MARKER_BASED" as const] : []), ...(camera ? ["MANUAL_FALLBACK" as const] : [])];
  return { secure: scope.isSecureContext, camera, worker, videoFrames: "requestVideoFrameCallback" in (scope.HTMLVideoElement?.prototype ?? {}), webxr, motion: !motionEvent ? "none" : motionEvent.requestPermission ? "needs_permission" : "ready", wakeLock: "wakeLock" in nav, modes: modes.length ? modes : ["TRACKING_UNAVAILABLE"] };
}
