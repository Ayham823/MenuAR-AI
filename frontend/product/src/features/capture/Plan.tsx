import { t } from "../../i18n";

const C = 60, R = 44;
/** From above, the first photo at the bottom, each next one a step to the right. */
const at = (step: number, of: number): [number, number] => { const a = (step * 2 * Math.PI) / of; return [C + Math.sin(a) * R, C + Math.cos(a) * R]; };

/**
 * The walk around the plate in even steps. It is a drawing of the plan, not of where the camera is:
 * nothing measures that. It never judges coverage.
 */
export function Plan({ taken, total, round }: { taken: number; total: number; round: { round: number; place: number; of: number } | null }) {
  const of = round?.of ?? total, done = round ? round.place - 1 : Math.min(taken, of), hour = ((6 - Math.round((done * 12) / of)) % 12 + 12) % 12 || 12, more = done < of;
  return <figure className="plan"><svg viewBox="0 0 120 120" aria-hidden>
    <circle cx={C} cy={C} r={R} className="path" /><circle cx={C} cy={C} r="21" className="plate" /><circle cx={C} cy={C} r="13" className="food" />
    {Array.from({ length: of }, (_, step) => { const [x, y] = at(step, of); return <circle key={step} cx={x} cy={y} r={step === done ? 8 : 5} className={step < done ? "done" : step === done ? "next" : "open"} />; })}
  </svg><figcaption className="small">{more ? t(done ? "plan.next" : "plan.first", { hour }) : t("plan.full")}</figcaption></figure>;
}
