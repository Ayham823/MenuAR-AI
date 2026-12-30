import type { GuidanceEvent, Viewpoint } from "../../contracts/types";
import { t } from "../../i18n";

const C = 200;
/** Seen from above: the front of the dish is at the bottom and the camera moves right as azimuth grows. */
const at = (azimuth: number, r: number): [number, number] => { const a = (azimuth * Math.PI) / 180; return [C + Math.sin(a) * r, C + Math.cos(a) * r]; };
function arc(centre: number, half: number, r: number) {
  const [x0, y0] = at(centre - half, r), [x1, y1] = at(centre + half, r);
  return `M${x0} ${y0}A${r} ${r} 0 0 0 ${x1} ${y1}`;
}

type Placed = Viewpoint & { azimuthDeg: number; elevationDeg: number };
/** Progress ring: one segment for each viewpoint the guidance engine asked for. */
export function Ring({ event }: { event: GuidanceEvent }) {
  const { pose, target } = event, viewpoints = event.viewpoints.filter((point): point is Placed => point.azimuthDeg !== null && point.elevationDeg !== null), count = (state: Viewpoint["state"]) => viewpoints.filter((point) => point.state === state).length;
  const tier = (point: Placed) => (point.elevationDeg >= 50 ? 2 : point.elevationDeg < 25 ? 0 : 1), radii = [191, 176, 159], span = (point: Placed) => { const same = viewpoints.filter((other) => tier(other) === tier(point)).length; return tier(point) === 0 ? 11 : Math.min(42, 180 / Math.max(same, 1) - 2.2); };
  const here = pose.value && at(pose.value.azimuthDeg, 176);
  return <svg className="ring" viewBox="0 0 400 400" role="img" aria-label={t("capture.map", { done: count("accepted"), missing: count("missing") + count("target") + count("extra"), rejected: count("rejected") })}>
    {viewpoints.map((point) => <path key={point.id} d={arc(point.azimuthDeg, span(point), radii[tier(point)]!)} className={`seg ${point.state}`} data-view={point.id} data-state={point.state} />)}
    {target && (() => { const [x, y] = at(target.azimuthDeg, 176); return <circle className="aim" cx={x} cy={y} r="15" />; })()}
    {here && <circle className="here" cx={here[0]} cy={here[1]} r="8.5" />}
  </svg>;
}
