import { useState } from "react";
import type { ModelVersion } from "../../contracts/types";
import { Button, Card, Notice, TextField, useAction, useToast } from "../../design";
import { t } from "../../i18n";
import { centimetres, parseAmount } from "../../lib/format";
import { trustedSize } from "../../lib/rules";
import { useRefresh, useServices } from "../../services";

const REASONS = ["no_size_card", "size_card_not_seen", "size_card_unclear"] as const;
const cm = (metres: number) => (metres * 100).toFixed(1);

/** What the server knows about the size, for the restaurant. A ruler can confirm an estimate, and only the server decides whether it does. */
export function SizePanel({ model }: { model: ModelVersion }) {
  const { status, dimensionsM: { value, reason }, reference, ruler } = model.measurement, known = REASONS.find((name) => name === reason);
  if (trustedSize(model)) return <Notice tone="ok"><strong>{t("size.verified")}.</strong> {t("size.verifiedDetail", { size: centimetres(value!), reference: reference! })}</Notice>;
  if (status === "verified") return <Notice tone="warn"><strong>{t("size.preview")}.</strong> {t("size.notApplied")}</Notice>;
  if (status !== "estimated" || !value) return <Notice tone="warn"><strong>{t("size.preview")}.</strong> {t(known ? `size.${known}` : "size.previewDetail")}</Notice>;
  return <Card className="stack"><div><h2>{t("size.estimated")}</h2><p>{t("size.estimatedDetail", { size: centimetres(value) })}</p></div>
    {reason === "size_card_disagrees" && ruler && <Notice tone="bad" role="alert">{t("size.disagrees", { ruler: cm(ruler.lengthM), card: cm(value[0]) })}</Notice>}
    <Ruler key={ruler?.lengthM} model={model} /></Card>;
}
function Ruler({ model }: { model: ModelVersion }) {
  const { models } = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [text, setText] = useState(""), [tried, setTried] = useState(false), length = parseAmount(text), valid = typeof length === "number" && length >= 1 && length <= 100;
  if (!models.measure) return null;
  return <form className="stack" noValidate onSubmit={(event) => { event.preventDefault(); setTried(true); if (valid) void run(() => models.measure!(model.id, length / 100), async (next) => { await refresh(); if (next.measurement.status === "verified") toast(t("size.confirmed")); }, { invalid: "size.rulerBad" }); }}>
    <TextField label={t("size.ruler")} hint={t("size.rulerHint")} error={tried && !valid ? t("size.rulerBad") : undefined} inputMode="decimal" autoComplete="off" value={text} onChange={(event) => setText(event.target.value)} /><div><Button type="submit" look="secondary" busy={busy}>{t("size.check")}</Button></div></form>;
}
