import { CheckCircle2, Circle, CircleAlert, Copy, Download, ExternalLink, Printer } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { Badge, Button, Card, Confirm, LinkButton, Loaded, Notice, PageHead, Segmented, Switch, useAction, useToast } from "../../design";
import { t } from "../../i18n";
import { saveFile } from "../../lib/file";
import { qrPng, qrSvg } from "../../lib/qr";
import { publishIssues } from "../../lib/rules";
import { useRefresh, useServices } from "../../services";
import { useDishes, usePublication, useRestaurant } from "../../services/hooks";
import type { Dish, PublicationState, Restaurant } from "../../contracts/types";
import { Thumb } from "./shared";

/** The address printed in the QR code. Its host comes from configuration, never from code. */
export function publicMenuUrl(path: string): { url: string; local: boolean } {
  const url = new URL(`${import.meta.env.BASE_URL}${path}`, import.meta.env.VITE_PUBLIC_MENU_ORIGIN || window.location.origin);
  return { url: url.href, local: /^(localhost|127\.|\[::1\])/.test(url.host) };
}

export function PublishPage() {
  const publication = usePublication(), restaurant = useRestaurant(), dishes = useDishes(), services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [stopping, setStopping] = useState(false);
  const toggle = (published: boolean) => run(() => services.publishing.setMenuPublished(published), async () => { setStopping(false); await refresh(); toast(t(published ? "publish.done" : "publish.stopped")); });
  return <Loaded of={[publication, restaurant, dishes]}>{(state, place, all) => <>
    <PageHead title={t("publish.title")} detail={<Badge tone={state.published ? "ok" : "bad"}>{t(state.published ? "publish.live" : "publish.off")}</Badge>} actions={state.published ? <Button look="secondary" onClick={() => setStopping(true)}>{t("publish.stop")}</Button> : <Button busy={busy} disabled={!state.liveDishCount} onClick={() => toggle(true)}>{t("publish.now")}</Button>} />
    {!state.liveDishCount && <div style={{ marginBottom: 16 }}><Notice tone="warn">{t("publish.none")}</Notice></div>}
    <div className="publish"><div className="stack"><Readiness state={state} place={place} dishes={all} /><QrCard path={state.path} slug={place.slug} /></div><Card className="no-pad"><div className="cat-title" style={{ display: "block" }}><h2>{t("publish.dishes")}</h2><p className="muted small">{t("publish.dishesDetail")}</p></div>{all.map((dish) => { const blocked = !dish.published && publishIssues(dish).find((issue) => issue.blocking); return <div key={dish.id} className="toggle-row"><Thumb dish={dish} /><div className="grow"><Link to={`/studio/dishes/${dish.id}`} style={{ color: "inherit", fontWeight: 650 }}>{dish.name}</Link>{blocked && <div className="small" style={{ color: "var(--bad)" }}>{t(`issue.${blocked.issue}`)}</div>}</div><Switch showLabel={false} label={`${t("dish.publish")}: ${dish.name}`} checked={dish.published} disabled={busy || Boolean(blocked)} onChange={(next) => run(() => services.publishing.setDishPublished(dish.id, next), async () => { await refresh(); toast(t(next ? "dish.published" : "dish.unpublished", { name: dish.name })); })} /></div>; })}</Card></div>
    <Confirm open={stopping} busy={busy} title={t("publish.stopTitle")} detail={t("publish.stopDetail")} confirm={t("publish.stop")} onClose={() => setStopping(false)} onConfirm={() => toggle(false)} /></>}</Loaded>;
}
/** Facts only. "need" stops guests from seeing or finding the menu, "better" is advice. */
function Readiness({ state, place, dishes }: { state: PublicationState; place: Restaurant; dishes: Dish[] }) {
  const live = dishes.filter((dish) => dish.published), without = (missing: (dish: Dish) => boolean) => live.filter(missing).length, share = (missing: number) => (missing ? t("ready.missing", { count: missing }) : undefined);
  const contact = Boolean(place.address.trim() && place.hours.trim()), photos = without((dish) => !dish.images.length), models = without((dish) => !dish.approvedModelId), words = without((dish) => !dish.description.trim() || !dish.ingredients.length);
  const rows: { name: "dishes" | "address" | "published" | "contact" | "photos" | "words" | "models"; ok: boolean; need?: boolean; more?: string; to?: string }[] = [
    { name: "dishes", ok: live.length > 0, need: true, more: t("overview.coverageDetail", { done: live.length, total: dishes.length }) }, { name: "published", ok: state.published, need: true }, { name: "address", ok: !publicMenuUrl(state.path).local, need: true },
    { name: "contact", ok: contact, to: "/studio/restaurant" }, { name: "photos", ok: live.length > 0 && !photos, more: share(photos), to: "/studio/menu?status=gaps" }, { name: "words", ok: live.length > 0 && !words, more: share(words), to: "/studio/menu?status=gaps" }, { name: "models", ok: live.length > 0 && !models, more: share(models), to: "/studio/menu?status=no3d" }];
  return <Card className="stack"><h2>{t("ready.title")}</h2><ul className="ready">{rows.map(({ name, ok, need, more, to }) => <li key={name} className={ok ? "ok" : need ? "need" : ""}>{ok ? <CheckCircle2 size={20} aria-hidden /> : need ? <CircleAlert size={20} aria-hidden /> : <Circle size={20} aria-hidden />}<span><strong>{t(`ready.${name}`)}</strong><span className="sr"> {ok ? t("ready.done") : !need && t("ready.better")}</span>{(more || (!ok && need)) && <span className="small muted"> · {more ?? t("ready.need")}</span>}</span>{!ok && to && <Link className="small" to={to} aria-label={`${t("ready.fix")}: ${t(`ready.${name}`)}`}>{t("ready.fix")}</Link>}</li>)}</ul></Card>;
}
function QrCard({ path, slug }: { path: string; slug: string }) {
  const { url, local } = publicMenuUrl(path), svg = useMemo(() => qrSvg(url), [url]), toast = useToast();
  const copy = async () => { try { await navigator.clipboard.writeText(url); toast(t("publish.copied")); } catch { toast(t("publish.copyFailed"), "bad"); } };
  return <Card className="stack"><h2>{t("publish.qr")}</h2><div className="qr" role="img" aria-label={t("publish.qrAlt", { url })} dangerouslySetInnerHTML={{ __html: svg }} /><p className="muted small">{t("publish.qrDetail")}</p><div className="link-box" aria-label={t("publish.link")}>{url}</div>{local && <Notice tone="warn">{t("publish.localWarning")}</Notice>}
    <LinkButton to="/studio/print"><Printer size={18} aria-hidden />{t("print.open")}</LinkButton><div className="row"><Button look="secondary" onClick={() => saveFile(new Blob([svg], { type: "image/svg+xml" }), `${slug}-menu-qr.svg`)}><Download size={18} aria-hidden />{t("publish.svg")}</Button><Button look="secondary" onClick={async () => saveFile(await qrPng(url), `${slug}-menu-qr.png`)}>{t("publish.png")}</Button><Button look="quiet" onClick={copy}><Copy size={18} aria-hidden />{t("publish.copy")}</Button><LinkButton look="quiet" to={`/${path}`} target="_blank"><ExternalLink size={18} aria-hidden />{t("publish.openMenu")}</LinkButton></div></Card>;
}

const WIDTHS = { phone: 410, tablet: 788, desktop: 1300 };
export function PreviewPage() {
  const publication = usePublication(), [device, setDevice] = useState<keyof typeof WIDTHS>("phone");
  return <><PageHead title={t("preview.title")} detail={t("preview.detail")} actions={<Segmented label={t("preview.title")} value={device} onChange={setDevice} options={[{ value: "phone", label: t("preview.phone") }, { value: "tablet", label: t("preview.tablet") }, { value: "desktop", label: t("preview.desktop") }]} />} /><Loaded of={[publication]}>{(state) => <div className="device" style={{ width: WIDTHS[device] }}><iframe title={t("preview.frame")} src={publicPath(state.path)} allow="fullscreen; xr-spatial-tracking" /></div>}</Loaded></>;
}
const publicPath = (path: string) => `${import.meta.env.BASE_URL}${path}`;
