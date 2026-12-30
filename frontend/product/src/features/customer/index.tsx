import { ArrowLeft, Box, Clock, Heart, MapPin, Phone, Search, Share2, SlidersHorizontal, UtensilsCrossed } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router";
import { ServiceError } from "../../contracts/services";
import { ALLERGENS, DIETS, type Allergen, type PublicDish, type PublicMenu } from "../../contracts/types";
import { Badge, Button, ChipToggle, Dialog, EmptyState, ErrorState, LinkButton, NoMatch, Segmented, Switch, usePageTitle, useToast } from "../../design";
import { Monogram } from "../../design/brand";
import { t } from "../../i18n";
import { money } from "../../lib/format";
import { usePublicMenu } from "../../services/hooks";
import { ArLauncher, SizeStatement, useArCapability } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { useFavorites } from "./favorites";
import "./customer.css";

function Shell({ children }: { children(menu: PublicMenu): React.ReactNode }) {
  const { slug = "" } = useParams(), menu = usePublicMenu(slug);
  if (menu.error && !menu.data) return <main id="main" className="guest">{menu.error instanceof ServiceError && menu.error.code === "not_found" ? <EmptyState level="h1" title={t("guest.unavailable")} detail={t("guest.unavailableDetail")} /> : <ErrorState error={menu.error} onRetry={() => menu.refetch()} />}</main>;
  if (!menu.data) return <main id="main" className="guest" role="status"><span className="sr">{t("common.loading")}</span><div className="skeleton" style={{ height: 260, borderRadius: 0 }} /><div className="guest-body"><div className="dish-grid" style={{ marginTop: 24 }}>{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton" style={{ aspectRatio: ".78" }} />)}</div></div></main>;
  return <div className="guest" data-theme={menu.data.restaurant.branding.theme}>{children(menu.data)}<footer className="guest-foot">{t("guest.powered")}</footer></div>;
}
function FavoriteButton({ dish, slug }: { dish: PublicDish; slug: string }) {
  const { has, toggle } = useFavorites(slug), on = has(dish.id);
  return <button type="button" className={`fav ${on ? "on" : ""}`} aria-pressed={on} aria-label={t(on ? "guest.removeFavorite" : "guest.addFavorite", { name: dish.name })} onClick={() => toggle(dish.id)}><Heart size={20} aria-hidden fill={on ? "currentColor" : "none"} /></button>;
}
function ShareButton({ dish, place }: { dish: PublicDish; place: string }) {
  const toast = useToast();
  const share = async () => {
    const url = window.location.href;
    try { if (navigator.share) await navigator.share({ title: `${dish.name}, ${place}`, url }); else { await navigator.clipboard.writeText(url); toast(t("guest.linkCopied")); } }
    catch (error) { if (!(error instanceof DOMException && error.name === "AbortError")) toast(t("guest.shareFailed"), "bad"); }
  };
  return <button type="button" className="fav" aria-label={t("guest.share", { name: dish.name })} onClick={share}><Share2 size={20} aria-hidden /></button>;
}
function DishPhoto({ dish, eager = false }: { dish: PublicDish; eager?: boolean }) {
  const [broken, setBroken] = useState(false), image = dish.images[0];
  return image && !broken ? <img src={image.url} alt={image.alt} loading={eager ? "eager" : "lazy"} decoding="async" onError={() => setBroken(true)} /> : <span className="no-photo"><UtensilsCrossed size={30} aria-hidden /><span>{t("guest.noPhoto")}</span></span>;
}
function DishCard({ dish, menu }: { dish: PublicDish; menu: PublicMenu }) {
  const { slug, currency } = menu.restaurant;
  return <li className={`dish ${dish.available ? "" : "out"}`}><Link to={`/m/${slug}/${dish.id}`} state={{ menu: true }}><div className="dish-photo"><DishPhoto dish={dish} />{dish.model && <span className="tag3d"><Box size={14} aria-hidden />{t("guest.view3d")}</span>}</div><h3>{dish.name}</h3><p className="dish-text">{dish.description}</p><p className="dish-price num">{money(dish.priceMinor, currency)}{!dish.available && <Badge tone="warn">{t("guest.soldOut")}</Badge>}</p></Link><FavoriteButton dish={dish} slug={slug} /></li>;
}

export const GuestMenu = () => <Shell>{(menu) => <MenuView menu={menu} />}</Shell>;

function MenuView({ menu }: { menu: PublicMenu }) {
  const { restaurant, categories, dishes } = menu, { slug, branding } = restaurant, { ids } = useFavorites(slug);
  usePageTitle(restaurant.name);
  const [params, setParams] = useSearchParams(), [open, setOpen] = useState(false), [current, setCurrent] = useState(categories[0]?.id), nav = useRef<HTMLElement>(null);
  const query = params.get("q") ?? "", only3d = params.has("3d"), favorites = params.has("fav"), avoid = params.getAll("avoid") as Allergen[], diets = params.getAll("diet");
  const edit = (change: (next: URLSearchParams) => void) => setParams((now) => { change(now); return now; }, { replace: true, preventScrollReset: true });
  const flag = (key: string, on: boolean) => edit((next) => (on ? next.set(key, "1") : next.delete(key)));
  const flip = (key: string, value: string, on: boolean) => edit((next) => { const rest = next.getAll(key).filter((item) => item !== value); next.delete(key); [...rest, ...(on ? [value] : [])].forEach((item) => next.append(key, item)); });
  const shown = useMemo(() => { const word = query.trim().toLowerCase(); return dishes.filter((dish) => (!word || `${dish.name} ${dish.description} ${dish.ingredients.join(" ")}`.toLowerCase().includes(word)) && (!only3d || dish.model) && (!favorites || ids.includes(dish.id)) && !avoid.some((item) => dish.allergens.includes(item)) && diets.every((item) => (dish.diets as string[]).includes(item) || (item === "vegetarian" && dish.diets.includes("vegan")))); }, [dishes, query, only3d, favorites, ids, avoid, diets]);
  const groups = categories.map((category) => ({ category, items: shown.filter((dish) => dish.categoryId === category.id) })).filter((group) => group.items.length), active = avoid.length + diets.length, clear = () => setParams({}, { replace: true, preventScrollReset: true });
  const signature = groups.map((group) => group.category.id).join();
  useEffect(() => { // Mark the category being read.
    const watch = new IntersectionObserver((entries) => { for (const entry of entries) if (entry.isIntersecting) setCurrent(entry.target.id.slice(2)); }, { rootMargin: "-140px 0px -65% 0px" });
    document.querySelectorAll(".guest section[id^='c-']").forEach((section) => watch.observe(section));
    return () => watch.disconnect();
  }, [signature]);
  useEffect(() => { const bar = nav.current, link = bar?.querySelector<HTMLElement>("[aria-current]"); if (bar && link) bar.scrollTo({ left: current === categories[0]?.id ? 0 : link.offsetLeft - 20 }); }, [current, categories]);
  return <>
    <header className={`guest-hero on-night ${branding.coverImageUrl ? "" : "plain"}`}>{branding.coverImageUrl && <img src={branding.coverImageUrl} alt="" fetchPriority="high" />}<div className="guest-body"><Monogram text={branding.monogram} size={52} /><h1 tabIndex={-1}>{restaurant.name}</h1>{branding.tagline && <p className="guest-tag">{branding.tagline}</p>}{restaurant.description && <p>{restaurant.description}</p>}<ul>{restaurant.hours && <li><Clock size={16} aria-hidden />{restaurant.hours}</li>}{restaurant.address && <li><MapPin size={16} aria-hidden />{restaurant.address}</li>}{restaurant.phone && <li><Phone size={16} aria-hidden /><a href={`tel:${restaurant.phone.replace(/[^+\d]/g, "")}`}>{restaurant.phone}</a></li>}</ul></div></header>
    <div className="guest-bar"><div className="guest-body"><div className="row nowrap"><div className="affix grow"><span><Search size={18} aria-hidden /></span><input className="input" type="search" enterKeyHint="search" aria-label={t("guest.search")} placeholder={t("guest.search")} value={query} onChange={(event) => edit((next) => (event.target.value ? next.set("q", event.target.value) : next.delete("q")))} /></div><Button look="secondary" aria-label={`${t("guest.filters")}${active ? `, ${active}` : ""}`} className="filter-btn" onClick={() => setOpen(true)}><SlidersHorizontal size={18} aria-hidden />{active > 0 && <b className="num">{active}</b>}</Button></div>
      <nav ref={nav} className="cats" aria-label={t("guest.categories")}><button type="button" className="chip" aria-pressed={favorites} onClick={() => flag("fav", !favorites)}><Heart size={16} aria-hidden />{t("guest.favorites")}</button><button type="button" className="chip" aria-pressed={only3d} onClick={() => flag("3d", !only3d)}><Box size={16} aria-hidden />{t("guest.only3d")}</button><i />{groups.map(({ category }) => <a key={category.id} href={`#c-${category.id}`} aria-current={current === category.id ? "true" : undefined}>{category.name}</a>)}</nav></div></div>
    <main id="main" className="guest-body"><p className="sr" role="status">{t("menu.dishCount", { count: shown.length })}</p>
      {!shown.length ? favorites && !ids.length ? <EmptyState icon={Heart} title={t("guest.favoritesEmpty")} detail={t("guest.favoritesEmptyDetail")} action={<Button look="secondary" onClick={clear}>{t("guest.back")}</Button>} /> : <NoMatch title={t("guest.empty")} detail={t("guest.emptyDetail")} action={<Button onClick={clear}>{t("guest.clear")}</Button>} /> : groups.map(({ category, items }) => <section key={category.id} id={`c-${category.id}`} aria-label={category.name}><h2>{category.name}</h2><ul className="dish-grid">{items.map((dish) => <DishCard key={dish.id} dish={dish} menu={menu} />)}</ul></section>)}</main>
    <Dialog open={open} kind="sheet" title={t("guest.filters")} onClose={() => setOpen(false)}><Switch label={t("guest.only3d")} checked={only3d} onChange={(on) => flag("3d", on)} /><fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("guest.diet")}</legend><div className="chips">{DIETS.filter((diet) => dishes.some((dish) => dish.diets.includes(diet))).map((diet) => <ChipToggle key={diet} label={t(`diet.${diet}`)} checked={diets.includes(diet)} onChange={(event) => flip("diet", diet, event.target.checked)} />)}</div></fieldset><fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("guest.avoid")}</legend><div className="chips">{ALLERGENS.filter((item) => dishes.some((dish) => dish.allergens.includes(item))).map((item) => <ChipToggle key={item} label={t(`allergen.${item}`)} checked={avoid.includes(item)} onChange={(event) => flip("avoid", item, event.target.checked)} />)}</div><p className="small muted" style={{ marginTop: 10 }}>{t("guest.avoidNote")}</p></fieldset><div className="modal-foot"><Button look="secondary" onClick={clear}>{t("guest.clear")}</Button><Button onClick={() => setOpen(false)}>{t("guest.showResults", { count: shown.length })}</Button></div></Dialog>
  </>;
}

export function GuestDish() {
  const { dishId } = useParams();
  return <Shell>{(menu) => { const dish = menu.dishes.find((item) => item.id === dishId); return dish ? <DishView key={dish.id} dish={dish} menu={menu} /> : <main id="main"><EmptyState level="h1" title={t("guest.gone")} detail={t("guest.goneDetail")} action={<LinkButton to={`/m/${menu.restaurant.slug}`}>{t("guest.back")}</LinkButton>} /></main>; }}</Shell>;
}
function DishView({ dish, menu }: { dish: PublicDish; menu: PublicMenu }) {
  const { restaurant, categories, dishes } = menu, saver = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
  const [view, setView] = useState<"model" | "photo">(dish.model && !saver ? "model" : "photo"), [status, setStatus] = useState<string | null>(null), viewer = useRef<ViewerHandle>(null), capability = useArCapability(dish.model), clear = useCallback(() => setStatus(null), []);
  const go = useNavigate(), fromMenu = (useLocation().state as { menu?: boolean } | null)?.menu === true; // Back keeps the place and the filters.
  usePageTitle(dish.name);
  const more = dishes.filter((item) => item.categoryId === dish.categoryId && item.id !== dish.id).slice(0, 4), category = categories.find((item) => item.id === dish.categoryId);
  return <main id="main" className="guest-body dish-page"><div className="dish-nav"><Link className="btn quiet" to={`/m/${restaurant.slug}`} onClick={(event) => { if (fromMenu && !event.metaKey && !event.ctrlKey) { event.preventDefault(); go(-1); } }}><ArrowLeft size={20} aria-hidden />{t("guest.back")}</Link><span className="grow" /><ShareButton dish={dish} place={restaurant.name} /><FavoriteButton dish={dish} slug={restaurant.slug} /></div>
    <div className="dish-layout"><div className="dish-stage">{dish.model && view === "model" ? <ModelViewer ref={viewer} model={dish.model} name={dish.name} spin arPath={capability?.path ?? null} onArStatus={setStatus} /> : <div className="dish-hero"><DishPhoto dish={dish} eager /></div>}{dish.model ? <Segmented label={t("viewer.controls")} value={view} onChange={setView} options={[{ value: "model", label: t("guest.model") }, { value: "photo", label: t("guest.photo") }]} /> : <p className="small muted">{t("guest.noModel")}</p>}</div>
      <div className="dish-info stack"><div><h1 tabIndex={-1}>{dish.name}</h1><p className="price num">{money(dish.priceMinor, restaurant.currency)}</p></div>{(!dish.available || dish.diets.length > 0) && <div className="row">{!dish.available && <Badge tone="warn">{t("guest.soldOut")}</Badge>}{dish.diets.map((diet) => <Badge key={diet} tone="ok">{t(`diet.${diet}`)}</Badge>)}</div>}<p className="lead">{dish.description}</p>
        {dish.model && view === "model" && <><ArLauncher model={dish.model} viewer={viewer} capability={capability} status={status} onReset={clear} /><SizeStatement model={dish.model} /></>}
        {dish.ingredients.length > 0 && <section><h2>{t("guest.ingredients")}</h2><p>{dish.ingredients.join(", ")}</p></section>}<section><h2>{t("guest.allergens")}</h2>{dish.allergens.length ? <ul className="chips">{dish.allergens.map((item) => <li key={item}><Badge>{t(`allergen.${item}`)}</Badge></li>)}</ul> : <p>{t("guest.noAllergens")}</p>}<p className="small muted" style={{ marginTop: 8 }}>{t("guest.allergenNote")}</p></section>
        {(dish.model?.provenance === "synthetic_demo" || dish.images[0]?.source === "synthetic_demo") && <p className="small muted">{t("guest.sample")}</p>}</div></div>
    {more.length > 0 && category && <section className="more"><h2>{t("guest.more", { category: category.name })}</h2><ul className="dish-grid">{more.map((item) => <DishCard key={item.id} dish={item} menu={menu} />)}</ul></section>}</main>;
}
