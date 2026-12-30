import displayFont from "@fontsource-variable/bricolage-grotesque/files/bricolage-grotesque-latin-wght-normal.woff2?url";
import bodyFont from "@fontsource-variable/figtree/files/figtree-latin-wght-normal.woff2?url";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ChevronLeft, ChevronRight, CircleAlert, Download, FileDown, LoaderCircle } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import type { Dish, PublicationState, Restaurant } from "../../contracts/types";
import { Button, Card, Checkbox, IconButton, Loaded, Notice, PageHead, Segmented, Select, Switch, TextField, useAction } from "../../design";
import { t } from "../../i18n";
import { saveFile } from "../../lib/file";
import { BORDERS, drawPages, isSheet, perPage, rasterize, readBack, TEMPLATES, toPdf, toPng, type Page, type PrintCode, type PrintLook, type Template } from "../../lib/print";
import { MIN_CONTRAST, qrContrast } from "../../lib/qr";
import { canDraw, sizeCards } from "../../lib/sizeCard";
import { useDishes, useEngines, usePublication, useRestaurant } from "../../services/hooks";
import { publicMenuUrl } from "./publish";

async function embed(family: string, address: string) {
  const bytes = new Uint8Array(await (await fetch(address)).arrayBuffer());
  let text = "";
  for (let at = 0; at < bytes.length; at += 0x8000) text += String.fromCharCode(...bytes.subarray(at, at + 0x8000));
  return `@font-face{font-family:"${family}";font-weight:200 900;src:url(data:font/woff2;base64,${btoa(text)}) format("woff2")}`;
}
/** Pictures and saved files can't use the page's fonts, so they carry their own. A preview must not: the page has them, and its policy refuses embedded ones. */
const loadFonts = async () => (await Promise.all([embed("Bricolage Grotesque Variable", displayFont), embed("Figtree Variable", bodyFont)])).join("");
/** The restaurant's own colour comes from its theme, so it is written down once. */
function themeColour(theme: string) {
  const probe = document.createElement("i");
  probe.dataset.theme = theme;
  document.body.append(probe);
  const colour = getComputedStyle(probe).getPropertyValue("--brand-strong").trim();
  probe.remove();
  return /^#[0-9a-f]{6}$/i.test(colour) ? colour : "#23101f";
}

export function PrintPage() {
  const publication = usePublication(), restaurant = useRestaurant(), dishes = useDishes();
  return <><PageHead title={t("print.title")} detail={t("print.lead")} /><Loaded of={[publication, restaurant, dishes]}>{(state, place, all) => <PrintStudio state={state} place={place} dishes={all.filter((dish) => dish.published)} />}</Loaded></>;
}
/** A page to print, for engines that can read a size from the photos. */
export function SizeCardPage() {
  const [params] = useSearchParams(), engines = useEngines(), { busy, run } = useAction();
  return <><PageHead title={t("card.title")} detail={t("card.lead")} /><Loaded of={[engines]}>{(all) => {
    const card = (all.find((item) => item.id === params.get("engine")) ?? all.find((item) => item.sizeCard))?.sizeCard;
    if (!card || !canDraw(card.markerId)) return <Notice>{t("card.none")}</Notice>;
    const draw = (styles?: string) => sizeCards(card.markerId, card.sideMm, { title: t("card.name"), measured: t("card.measured"), steps: [t("card.note1"), t("card.note2"), t("card.note3")] }, styles);
    return <div className="print"><div className="stack"><Card className="stack"><h2>{t("card.how")}</h2><ol className="advice">{(["card.step1", "card.step2", "card.step3", "card.step4"] as const).map((key) => <li key={key}>{t(key)}</li>)}</ol></Card><Notice>{t("card.meaning")}</Notice><div><Button busy={busy} onClick={() => run(async () => { const sheet = draw(await loadFonts()); saveFile(await toPdf([{ page: sheet, canvas: () => rasterize(sheet) }]), "size-card.pdf"); })}><FileDown size={18} aria-hidden />{t("print.pdf")}</Button></div></div>
      <div className="stack print-side"><div className="sheet" role="img" aria-label={t("card.preview")} dangerouslySetInnerHTML={{ __html: draw().svg }} /></div></div>;
  }}</Loaded></>;
}
type Check = "reading" | "ok" | "bad";
function PrintStudio({ state, place, dishes }: { state: PublicationState; place: Restaurant; dishes: Dish[] }) {
  const [params] = useSearchParams(), wanted = params.get("dish"), { local } = publicMenuUrl(state.path);
  const [menu, setMenu] = useState(!wanted), [picked, setPicked] = useState<string[]>(wanted ? [wanted] : []), [template, setTemplate] = useState<Template>("tent"), [copies, setCopies] = useState(1), [at, setAt] = useState(0), { busy, run } = useAction();
  const [look, setLook] = useState<PrintLook>(() => ({ dark: themeColour(place.branding.theme), light: "#ffffff", border: "line", heading: place.name, hint: t("print.hintText"), monogram: place.branding.monogram, address: false }));
  const edit = (change: Partial<PrintLook>) => setLook({ ...look, ...change }), fonts = useQuery({ queryKey: ["print-fonts"], queryFn: loadFonts, staleTime: Infinity }).data ?? "";
  const codes = useMemo(() => [...(menu ? [{ url: publicMenuUrl(state.path).url, title: t("print.menuName") }] : []), ...dishes.filter((dish) => picked.includes(dish.id)).map((dish): PrintCode => ({ url: publicMenuUrl(`${state.path}/${dish.id}`).url, title: dish.name }))].flatMap((code) => Array.from({ length: copies }, () => code)), [menu, picked, dishes, state.path, copies]);
  const pages = useMemo(() => drawPages(template, codes, look, fonts), [template, codes, look, fonts]), index = Math.min(at, Math.max(0, pages.length - 1)), page = pages[index], contrast = qrContrast(look.dark, look.light), clear = contrast >= MIN_CONTRAST;
  const [checked, setChecked] = useState<{ page: Page; result: Check } | null>(null), result: Check = checked && checked.page === page ? checked.result : "reading";
  useEffect(() => {
    if (!page) return;
    let live = true;
    const timer = setTimeout(() => { void rasterize(page).then((canvas) => readBack(page, canvas)).catch(() => false).then((ok) => { if (live) setChecked({ page, result: ok ? "ok" : "bad" }); }); }, 250);
    return () => { live = false; clearTimeout(timer); };
  }, [page]);
  const name = `${place.slug}-${template}`, numbered = pages.length > 1 ? `-${index + 1}` : "";
  /** Nothing unreadable leaves this page: each sheet is read back before it is written. */
  const sheet = async (item: Page) => { const canvas = await rasterize(item); if (!(await readBack(item, canvas))) { setChecked({ page: item, result: "bad" }); setAt(pages.indexOf(item)); throw new Error("unreadable"); } return canvas; };
  const blocked = !page || !clear || result === "bad";
  return <div className="print"><div className="stack">
    <Card className="stack"><h2>{t("print.what")}</h2><Checkbox label={t("print.menuCode")} checked={menu} onChange={(event) => setMenu(event.target.checked)} />{dishes.length > 0 ? <fieldset><legend className="row between" style={{ width: "100%" }}><span className="label">{t("print.dishes")}</span></legend><div className="pick-dishes">{dishes.map((dish) => <Checkbox key={dish.id} label={dish.name} checked={picked.includes(dish.id)} onChange={(event) => setPicked(event.target.checked ? [...picked, dish.id] : picked.filter((id) => id !== dish.id))} />)}</div><Button look="quiet" onClick={() => setPicked(picked.length === dishes.length ? [] : dishes.map((dish) => dish.id))}>{t(picked.length === dishes.length ? "print.noDishes" : "print.allDishes")}</Button></fieldset> : <p className="small muted">{t("publish.none")}</p>}</Card>
    <Card className="stack"><h2>{t("print.design")}</h2><Select label={t("print.template")} hint={t(`print.template.${template}Detail`)} value={template} onChange={(event) => { setTemplate(event.target.value as Template); setAt(0); }}>{TEMPLATES.map((item) => <option key={item} value={item}>{t(`print.template.${item}`)}</option>)}</Select>
      {perPage(template) > 1 && <div className="row between"><TextField label={t("print.copies")} type="number" min={1} max={perPage(template)} value={copies} onChange={(event) => setCopies(Math.min(perPage(template), Math.max(1, Math.round(Number(event.target.value)) || 1)))} /><Button look="quiet" onClick={() => setCopies(perPage(template))}>{t("print.fill")}</Button></div>}
      <div className="colours"><label><span className="label">{t("print.dark")}</span><input type="color" value={look.dark} onChange={(event) => edit({ dark: event.target.value })} /></label><label><span className="label">{t("print.light")}</span><input type="color" value={look.light} onChange={(event) => edit({ light: event.target.value })} /></label><p className={`small ${clear ? "muted" : "unclear"}`} role="status">{contrast < 0 ? t("print.inverted") : t(clear ? "print.contrast" : "print.lowContrast", { ratio: contrast.toFixed(1), limit: MIN_CONTRAST })}</p></div>
      <div className="stack" style={{ "--gap": "6px" } as React.CSSProperties}><span className="label" aria-hidden>{t("print.border")}</span><div><Segmented label={t("print.border")} value={look.border} onChange={(border) => edit({ border })} options={BORDERS.map((value) => ({ value, label: t(`print.border.${value}`) }))} /></div></div>
      <TextField label={t("print.heading")} optional maxLength={60} value={look.heading} onChange={(event) => edit({ heading: event.target.value })} /><TextField label={t("print.hint")} optional maxLength={90} value={look.hint} onChange={(event) => edit({ hint: event.target.value })} />{place.branding.monogram && <Switch label={t("print.monogram")} checked={Boolean(look.monogram)} onChange={(on) => edit({ monogram: on ? place.branding.monogram : "" })} />}<Switch label={t("print.address")} checked={look.address} onChange={(address) => edit({ address })} /></Card>
  </div><div className="stack print-side">
    {local && <Notice tone="warn">{t("publish.localWarning")}</Notice>}{!state.published && <Notice tone="warn">{t("print.offline")}</Notice>}
    {page ? <><div className={`sheet ${isSheet(template) ? "" : "single"}`} role="img" aria-label={t("print.preview", { number: index + 1, total: pages.length })} dangerouslySetInnerHTML={{ __html: page.svg.replace(fonts, "") }} />
      <div className="row between"><p className={`readback ${result}`} role="status">{result === "ok" ? <CheckCircle2 size={18} aria-hidden /> : result === "bad" ? <CircleAlert size={18} aria-hidden /> : <LoaderCircle size={18} className="spin" aria-hidden />}{t(`print.${result}`)}</p>{pages.length > 1 && <div className="row nowrap"><IconButton label={t("print.previous")} icon={ChevronLeft} disabled={index === 0} onClick={() => setAt(index - 1)} /><span className="num small">{t("print.page", { number: index + 1, total: pages.length })}</span><IconButton label={t("print.next")} icon={ChevronRight} disabled={index === pages.length - 1} onClick={() => setAt(index + 1)} /></div>}</div>
      <div className="row"><Button busy={busy} disabled={blocked} onClick={() => run(async () => saveFile(await toPdf(pages.map((item) => ({ page: item, canvas: () => sheet(item) }))), `${name}.pdf`), undefined, { unknown: "print.bad" })}><FileDown size={18} aria-hidden />{t("print.pdf")}</Button><Button look="secondary" disabled={blocked || busy} onClick={() => saveFile(new Blob([page.svg], { type: "image/svg+xml" }), `${name}${numbered}.svg`)}><Download size={18} aria-hidden />SVG</Button><Button look="secondary" disabled={blocked || busy} onClick={() => run(async () => saveFile(await toPng(await sheet(page)), `${name}${numbered}.png`), undefined, { unknown: "print.bad" })}><Download size={18} aria-hidden />PNG</Button></div>
      <p className="small muted">{t("print.readNote")}</p></> : <Notice>{t("print.nothing")}</Notice>}
  </div></div>;
}
