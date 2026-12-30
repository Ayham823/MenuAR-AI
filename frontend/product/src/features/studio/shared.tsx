import { ImageOff } from "lucide-react";
import { useEffect, useState } from "react";
import type { Dish, Id, ReconstructionJob } from "../../contracts/types";
import { Badge, Progress } from "../../design";
import { t, type TextKey } from "../../i18n";
import { engineText } from "../../lib/engines";
import { duration } from "../../lib/format";
import { small } from "../../lib/picture";
import { useServices } from "../../services";

const TONE = { active: "info", paused: "warn", completed: "ok", incomplete: "bad", ready: "ok", cancelled: "plain", queued: "info", running: "info", succeeded: "ok", failed: "bad", in_review: "warn", approved: "ok", rejected: "bad" } as const;
export const StatusBadge = ({ status }: { status: keyof typeof TONE }) => <Badge tone={TONE[status]}>{t(`status.${status}` as TextKey)}</Badge>;
export function Thumb({ dish }: { dish: Dish | undefined }) {
  const image = dish?.images[0];
  return image ? <img className="thumb" src={small(image.url)} alt="" loading="lazy" width={64} height={64} /> : <span className="thumb empty"><ImageOff size={20} aria-hidden /></span>;
}

/** Why the server's check could not decide, and what it asks a reviewer to look at. From evaluation/product/GEOMETRY-CHECK.md. */
export const UNSURE = ["food_masks_unavailable", "cameras_weakly_linked", "cameras_unavailable", "check_error"] as const;
export const LOOK_AT = ["one_side_barely_photographed", "loose_silhouettes", "floating_fragments", "texture_differs_from_photos", "invented_side_walls", "hollows_filled", "top_shape_estimated", "cameras_assumed", "silhouettes_not_independent"] as const;

/** Saves the picture of a model where the server can keep one. Nothing depends on it, so a failure needs no message. */
export function useSavePoster() {
  const { models } = useServices();
  return (id: Id) => (picture: Blob) => void models.addPoster?.(id, picture).catch(() => undefined);
}

/** Reasons the server's engines give that need other words than their error code. */
const KNOWN = ["no_food_points", "server_restarted", "timeout", "no_food_geometry", "background_only", "excessive_background", "insufficient_food_coverage", "inconsistent_silhouettes", "invalid_mesh", "insufficient_camera_registration", "insufficient_view_coverage"] as const;
export const REASONS = Object.fromEntries(KNOWN.map((name) => [name, name])) as { [K in (typeof KNOWN)[number]]: K };
export function jobProblem({ code, reason }: NonNullable<ReconstructionJob["error"]>) {
  const known = KNOWN.find((name) => name === reason) ?? code;
  return { what: t(`jobError.${known}`), fix: t(`jobFix.${known}`) };
}

/** Time since the job was requested, for as long as it is shown. */
function useElapsed(since: string) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const timer = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(timer); }, []);
  return duration(Math.max(0, now - Date.parse(since)));
}
/** Real stages where the server reports them. Otherwise only that it is working and for how long. */
export function JobProgress({ job, engine }: { job: ReconstructionJob; engine: string | undefined }) {
  const { features } = useServices(), elapsed = useElapsed(job.createdAt), minutes = engine && engineText(engine)?.minutes, label = features.detailedProgress ? t(`stage.${job.stage}`) : t(job.status === "queued" ? "jobs.waiting" : "jobs.working");
  return <div className="stack job-progress" style={{ "--gap": "6px" } as React.CSSProperties}><Progress value={features.detailedProgress ? job.progress : null} label={label} /><p className="small"><span>{label}</span> · <span className="num">{t("jobs.elapsed", { time: elapsed })}</span></p>{!features.detailedProgress && minutes && <p className="small">{t("jobs.noStages", { minutes })}</p>}</div>;
}
