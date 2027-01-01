import type { Calibration } from "../../contracts/e06";
import { grayOf } from "./detect";
import { Tracker, type Tracked } from "./tracker";

export type ToTracker = { calibration: Calibration | null } | { image: ImageData; time: number; clock: number };
export type FromTracker = { time: number; result: Tracked };

const tracker = new Tracker();
self.onmessage = ({ data }: MessageEvent<ToTracker>) => {
  if ("calibration" in data) { tracker.calibration = data.calibration; return; }
  self.postMessage({ time: data.time, result: tracker.next(grayOf(data.image), data.time, data.clock) } satisfies FromTracker);
};
