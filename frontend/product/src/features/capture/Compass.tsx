import type { Decision, SheetPose } from "../../contracts/e06";
import { t } from "../../i18n";

export interface Taken { azimuth: number; elevation: number }
const C = 60, R = 50;
/** Seen from above, with the person at the bottom. Nearer to the middle means higher up. */
function place(at: Taken, facing: number): [number, number] {
  const turn = ((at.azimuth - facing) * Math.PI) / 180, r = R * Math.max(0.12, Math.cos((at.elevation * Math.PI) / 180));
  return [C + Math.sin(turn) * r, C + Math.cos(turn) * r];
}
/** Where the phone is, where the accepted photos were taken and where research asks to go. Only measured places and a received target are drawn. */
export function Compass({ pose, target, taken }: { pose: SheetPose | null; target: Decision["targetPose"]; taken: readonly Taken[] }) {
  const known = pose?.azimuth !== null && pose?.elevation !== null && pose ? { azimuth: pose.azimuth, elevation: pose.elevation } : null, facing = known?.azimuth ?? taken.at(-1)?.azimuth ?? 0, goal = target?.coordinateFrame === "sheet_z_up_mm" ? place(target, facing) : null, here = known && place(known, facing);
  return <svg className="compass" viewBox="0 0 120 120" role="img" aria-label={`${t("guided.map", { count: taken.length })} ${t(known ? "guided.mapHere" : "guided.mapUnknown")}${goal ? ` ${t("guided.mapTarget")}` : ""}`}>
    <circle className="floor" cx={C} cy={C} r={R} /><circle className="food" cx={C} cy={C} r="9" />
    {taken.map((at, i) => { const [x, y] = place(at, facing); return <circle key={i} className="taken" cx={x} cy={y} r="3.4" />; })}
    {goal && <g className="goal"><circle cx={goal[0]} cy={goal[1]} r="8" /><path d={`M${goal[0] - 4} ${goal[1]}h8M${goal[0]} ${goal[1] - 4}v8`} /></g>}
    {here && <path className="here" d={`M${here[0]} ${here[1] - 7}l6 12h-12z`} />}
  </svg>;
}
