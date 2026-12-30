import { Box, Clock, Heart, MapPin, Phone, Search, SlidersHorizontal } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { ALLERGENS, DIETS, type PublicDish, type PublicMenu } from "../../contracts/types";
import { Button, ChipToggle, Dialog, EmptyState, NoMatch, Select, Switch, usePageTitle } from "../../design";
import { Monogram } from "../../design/brand";
import { t } from "../../i18n";
import { money } from "../../lib/format";
import { sized } from "../../lib/picture";
import { useFavorites, useRecent } from "./favorites";
import { findDishes, priceRange, readWish, SORTS } from "./search";
import { DishCard, DishPhoto, Shell } from "./shared";

export const GuestMenu = () => <Shell>{(menu) => <MenuView menu={menu} />}</Shell>;

function MenuView({ menu }: { menu: PublicMenu }) {
  const { restaurant, categories, dishes } = menu, { slug, branding, currency } = restaurant, { ids } = useFavorites(slug), seen = useRecent(slug);
  usePageTitle(restaurant.name);
  const [params, setParams] = useSearchParams(), [open, setOpen] = useState(false), [current, setCurrent] = useState(categories[0]?.id), nav = useRef<HTMLElement>(null);
  const wish = useMemo(() => readWish(params, ids), [params, ids]), shown = useMemo(() => findDishes(dishes, wish), [dishes, wish]), range = useMemo(() => priceRange(dishes), [dishes]);
  const edit = (change: (next: URLSearchParams) => void) => setParams((now) => { change(now); return now; }, { replace: true, preventScrollReset: true });
  const flag = (key: string, on: boolean) => edit((next) => (on ? next.set(key, "1") : next.delete(key)));
  const flip = (key: string, value: string, on: boolean) => edit((next) => { const rest = next.getAll(key).filter((item) => item !== value); next.delete(key); [...rest, ...(on ? [value] : [])].forEach((item) => next.append(key, item)); });
  const favorites = wish.favorites !== null, sorted = wish.sort !== "menu", active = wish.avoid.length + wish.diets.length + Number(wish.available) + Number(wish.most !== null) + Number(sorted), browsing = !active && !wish.query && !wish.only3d && !favorites, clear = () => setParams({}, { replace: true, preventScrollReset: true });
  // Sorting is about the whole menu, so the categories step aside.
  const groups = sorted ? [] : categories.map((category) => ({ category, items: shown.filter((dish) => dish.categoryId === category.id) })).filter((group) => group.items.length);
  const turning = dishes.filter((dish) => dish.model && dish.available), recent = seen.map((id) => dishes.find((dish) => dish.id === id)).filter((dish): dish is PublicDish => Boolean(dish));
  const signature = groups.map((group) => group.category.id).join();
  useEffect(() => { // Mark the category being read.
    const watch = new IntersectionObserver((entries) => { for (const entry of entries) if (entry.isIntersecting) setCurrent(entry.target.id.slice(2)); }, { rootMargin: "-140px 0px -65% 0px" });
    document.querySelectorAll(".guest section[id^='c-']").forEach((section) => watch.observe(section));
    return () => watch.disconnect();
  }, [signature]);
  useEffect(() => { const bar = nav.current, link = bar?.querySelector<HTMLElement>("[aria-current]"); if (bar && link) bar.scrollTo({ left: current === categories[0]?.id ? 0 : link.offsetLeft - 20 }); }, [current, categories]);
  return <>
    <header className={`guest-hero on-night ${branding.coverImageUrl ? "" : "plain"}`}>{branding.coverImageUrl && <img {...sized(branding.coverImageUrl, "(max-width: 700px) 160vw, 100vw")} alt="" fetchPriority="high" />}<div className="guest-body"><div className="guest-name"><Monogram text={branding.monogram} size={52} />{restaurant.cuisine && <span>{restaurant.cuisine}</span>}</div><h1 tabIndex={-1}>{restaurant.name}</h1>{branding.tagline && <p className="guest-tag">{branding.tagline}</p>}{restaurant.description && <p>{restaurant.description}</p>}<ul>{restaurant.hours && <li><Clock size={16} aria-hidden />{restaurant.hours}</li>}{restaurant.address && <li><MapPin size={16} aria-hidden />{restaurant.address}</li>}{restaurant.phone && <li><Phone size={16} aria-hidden /><a href={`tel:${restaurant.phone.replace(/[^+\d]/g, "")}`}>{restaurant.phone}</a></li>}</ul></div></header>
    <div className="guest-bar"><div className="guest-body"><div className="row nowrap"><div className="affix grow"><span><Search size={18} aria-hidden /></span><input className="input" type="search" enterKeyHint="search" aria-label={t("guest.search")} placeholder={t("guest.search")} value={wish.query} onChange={(event) => edit((next) => (event.target.value ? next.set("q", event.target.value) : next.delete("q")))} /></div><Button look="secondary" aria-label={`${t("guest.filters")}${active ? `, ${active}` : ""}`} className="filter-btn" onClick={() => setOpen(true)}><SlidersHorizontal size={18} aria-hidden />{active > 0 && <b className="num">{active}</b>}</Button></div>
      <nav ref={nav} className="cats" aria-label={t("guest.categories")}><button type="button" className="chip" aria-pressed={favorites} onClick={() => flag("fav", !favorites)}><Heart size={16} aria-hidden />{t("guest.favorites")}</button><button type="button" className="chip" aria-pressed={wish.only3d} onClick={() => flag("3d", !wish.only3d)}><Box size={16} aria-hidden />{t("guest.only3d")}</button><i />{groups.map(({ category }) => <a key={category.id} href={`#c-${category.id}`} aria-current={current === category.id ? "true" : undefined}>{category.name}</a>)}</nav></div></div>
    <main id="main" className="guest-body"><p className="sr" role="status">{t("menu.dishCount", { count: shown.length })}</p>
      {browsing && turning.length > 1 && <section className="rail-box"><h2>{t("guest.turning")}</h2><p className="muted">{t("guest.turningDetail")}</p><ul className="rail">{turning.slice(0, 6).map((dish) => <li key={dish.id}><Link to={`/m/${slug}/${dish.id}`} state={{ menu: true }}><DishPhoto image={dish.images[0]} sizes="(max-width: 446px) 74vw, 330px" /><span className="rail-text"><strong>{dish.name}</strong><span className="num">{money(dish.priceMinor, currency)}</span></span><span className="tag3d"><Box size={14} aria-hidden />{t("guest.view3d")}</span></Link></li>)}</ul></section>}
      {browsing && recent.length > 0 && <section className="rail-box"><h2>{t("guest.recent")}</h2><ul className="rail small">{recent.map((dish) => <li key={dish.id}><Link to={`/m/${slug}/${dish.id}`} state={{ menu: true }}><DishPhoto image={dish.images[0]} sizes="104px" /><span>{dish.name}</span></Link></li>)}</ul></section>}
      {!shown.length ? favorites && !ids.length ? <EmptyState icon={Heart} title={t("guest.favoritesEmpty")} detail={t("guest.favoritesEmptyDetail")} action={<Button look="secondary" onClick={clear}>{t("guest.back")}</Button>} /> : <NoMatch title={t("guest.empty")} detail={t("guest.emptyDetail")} action={<Button onClick={clear}>{t("guest.clear")}</Button>} />
        : sorted ? <section aria-label={t(`guest.sort.${wish.sort}`)}><h2>{t(`guest.sort.${wish.sort}`)}</h2><ul className="dish-grid">{shown.map((dish) => <DishCard key={dish.id} dish={dish} menu={menu} />)}</ul></section>
        : groups.map(({ category, items }) => <section key={category.id} id={`c-${category.id}`} aria-label={category.name}><h2>{category.name}</h2><ul className="dish-grid">{items.map((dish) => <DishCard key={dish.id} dish={dish} menu={menu} />)}</ul></section>)}</main>
    <Dialog open={open} kind="sheet" title={t("guest.filters")} onClose={() => setOpen(false)}>
      <Select label={t("guest.sort")} value={wish.sort} onChange={(event) => edit((next) => (event.target.value === "menu" ? next.delete("sort") : next.set("sort", event.target.value)))}>{SORTS.map((name) => <option key={name} value={name}>{t(`guest.sort.${name}`)}</option>)}</Select>
      {range && <label className="price-range"><span className="label">{t("guest.price")}<b className="num">{wish.most === null ? t("guest.anyPrice") : t("guest.upTo", { price: money(wish.most, currency) })}</b></span><input type="range" min={range.min} max={range.max} step={range.step} value={wish.most ?? range.max} aria-valuetext={wish.most === null ? t("guest.anyPrice") : t("guest.upTo", { price: money(wish.most, currency) })} onChange={(event) => edit((next) => (Number(event.target.value) >= range.max ? next.delete("max") : next.set("max", event.target.value)))} /></label>}
      <Switch label={t("guest.only3d")} checked={wish.only3d} onChange={(on) => flag("3d", on)} />{dishes.some((dish) => !dish.available) && <Switch label={t("guest.availableNow")} checked={wish.available} onChange={(on) => flag("now", on)} />}
      <fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("guest.diet")}</legend><div className="chips">{DIETS.filter((diet) => dishes.some((dish) => dish.diets.includes(diet))).map((diet) => <ChipToggle key={diet} label={t(`diet.${diet}`)} checked={wish.diets.includes(diet)} onChange={(event) => flip("diet", diet, event.target.checked)} />)}</div></fieldset><fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("guest.avoid")}</legend><div className="chips">{ALLERGENS.filter((item) => dishes.some((dish) => dish.allergens.includes(item))).map((item) => <ChipToggle key={item} label={t(`allergen.${item}`)} checked={wish.avoid.includes(item)} onChange={(event) => flip("avoid", item, event.target.checked)} />)}</div><p className="small muted" style={{ marginTop: 10 }}>{t("guest.avoidNote")}</p></fieldset><div className="modal-foot"><Button look="secondary" onClick={clear}>{t("guest.clear")}</Button><Button onClick={() => setOpen(false)}>{t("guest.showResults", { count: shown.length })}</Button></div></Dialog>
  </>;
}
