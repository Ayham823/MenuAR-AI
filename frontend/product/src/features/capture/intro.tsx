import { Footprints, Grid2x2, Lightbulb, QrCode, Ruler, ScanLine } from "lucide-react";
import type { WalkPlan } from "../../contracts/services";
import { Button } from "../../design";
import { t } from "../../i18n";
import { walkSeconds } from "../../lib/engines";
import { count } from "../../lib/format";

/** What to prepare before the first photo. */
export const Intro = ({ walk, photos, card = false, real, guided = false }: { walk?: WalkPlan; photos: number; card?: boolean; real: boolean; guided?: boolean }) => <ol className="intro"><li><ScanLine size={24} aria-hidden />{t("capture.intro1")}</li><li><Lightbulb size={24} aria-hidden />{t("capture.intro2")}</li>{walk && <li><Footprints size={24} aria-hidden />{t("walk.intro", { seconds: walkSeconds(walk, photos) })}</li>}{walk && <li><Grid2x2 size={24} aria-hidden />{t("walk.mat")}</li>}{card && <li><Ruler size={24} aria-hidden />{t("card.intro")}</li>}{guided && <li><QrCode size={24} aria-hidden />{t("guided.sheet")}</li>}{guided && <li><Footprints size={24} aria-hidden />{t("guided.walk")}</li>}{!real && <li><QrCode size={24} aria-hidden />{t("capture.intro3")}</li>}</ol>;
export const consentText = (walk?: WalkPlan) => (walk ? t("walk.consent", { rate: count(Math.round(1 / walk.secondsBetweenPhotos)) }) : t("consent.detail"));
/** Agreeing and starting in one tap. What the person agrees to stands right above the button. */
export const AgreeStart = ({ walk, busy, onStart }: { walk?: WalkPlan; busy: boolean; onStart(): void }) => <><div className="consent stack" style={{ "--gap": "4px" } as React.CSSProperties}><strong>{t("direct.saved")}</strong><p className="small muted">{consentText(walk)}</p></div><Button look="lime" busy={busy} onClick={onStart}>{t("direct.agree")}</Button></>;
