import { ImageOff } from "lucide-react";
import type { Dish } from "../../contracts/types";
import { Badge } from "../../design";
import { t, type TextKey } from "../../i18n";

const TONE = { active: "info", paused: "warn", completed: "ok", incomplete: "bad", cancelled: "plain", queued: "info", running: "info", succeeded: "ok", failed: "bad", in_review: "warn", approved: "ok", rejected: "bad" } as const;
export const StatusBadge = ({ status }: { status: keyof typeof TONE }) => <Badge tone={TONE[status]}>{t(`status.${status}` as TextKey)}</Badge>;
export function Thumb({ dish }: { dish: Dish | undefined }) {
  const image = dish?.images[0];
  return image ? <img className="thumb" src={image.url} alt="" loading="lazy" width={64} height={64} /> : <span className="thumb empty"><ImageOff size={20} aria-hidden /></span>;
}
