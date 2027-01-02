import { useEffect, useEffectEvent, useRef, useState, type RefObject } from "react";
import type { Calibration } from "../../contracts/e06";
import type { Tracked } from "../../lib/sheet/tracker";
import type { FromTracker, ToTracker } from "../../lib/sheet/worker";

/** Long side of the pictures that are searched for the sheet. On the photos of 30 December 720 pixels were as exact as 1280. */
export const TRACK_SIDE = 720;

/**
 * Sends small grey-ready pictures of the live camera to the tracker, one at a time: while one is being read, new ones are skipped.
 * They never leave this device and are not kept. `onResult` gets each answer with its age in milliseconds.
 */
export function useTracking(video: RefObject<HTMLVideoElement | null>, on: boolean, calibration: Calibration | null, clock: () => number, onResult: (result: Tracked, age: number) => void, onShown: (total: number) => void) {
  const [broken, setBroken] = useState(false), worker = useRef<Worker | null>(null), told = useEffectEvent(onResult), count = useEffectEvent(onShown), serverTime = useEffectEvent(clock), name = calibration?.calibrationId, given = useRef(calibration);
  given.current = calibration;
  useEffect(() => {
    if (!on) return;
    const canvas = document.createElement("canvas"), pen = canvas.getContext("2d", { willReadFrequently: true });
    let live = true, busy = false, next = 0, seen = -1, own: Worker;
    try { own = new Worker(new URL("../../lib/sheet/worker.ts", import.meta.url), { type: "module" }); } catch { setBroken(true); return; }
    worker.current = own;
    own.postMessage({ calibration: given.current } satisfies ToTracker);
    own.onerror = () => { if (live) setBroken(true); };
    own.onmessage = ({ data }: MessageEvent<FromTracker>) => { busy = false; if (live) told(data.result, performance.now() - data.time); };
    const look = () => {
      const element = video.current;
      if (element && !busy && element.readyState >= 2 && element.videoWidth && element.currentTime !== seen && pen) {
        seen = element.currentTime;
        const scale = Math.min(1, TRACK_SIDE / Math.max(element.videoWidth, element.videoHeight)), width = Math.round(element.videoWidth * scale), height = Math.round(element.videoHeight * scale);
        if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
        const time = performance.now(), at = serverTime();
        pen.drawImage(element, 0, 0, width, height);
        const image = pen.getImageData(0, 0, width, height);
        busy = true;
        own.postMessage({ image, time, clock: at } satisfies ToTracker, [image.data.buffer]);
      }
      if (live) next = requestAnimationFrame(look);
    };
    const counted = video.current, shown = (_: number, { presentedFrames }: { presentedFrames: number }) => { if (!live) return; count(presentedFrames); counted!.requestVideoFrameCallback(shown); };
    if (counted && "requestVideoFrameCallback" in counted) counted.requestVideoFrameCallback(shown);
    next = requestAnimationFrame(look);
    return () => { live = false; cancelAnimationFrame(next); own.terminate(); worker.current = null; canvas.width = canvas.height = 0; };
  }, [on, video]);
  useEffect(() => { worker.current?.postMessage({ calibration: given.current } satisfies ToTracker); }, [name]);
  return broken;
}
