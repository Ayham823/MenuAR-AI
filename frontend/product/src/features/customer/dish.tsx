import { ArrowLeft, Box, Share2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import type { Nutrition, PublicDish, PublicMenu } from "../../contracts/types";
import { Badge, Button, EmptyState, LinkButton, usePageTitle, useToast } from "../../design";
import { t } from "../../i18n";
import { heavyIsCostly } from "../../lib/device";
import { megabytes, money } from "../../lib/format";
import { small } from "../../lib/picture";
import { ArLauncher, SizeStatement, useArCapability } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { markSeen } from "./favorites";
import { DishCard, DishPhoto, FavoriteButton, Shell } from "./shared";

export function GuestDish() {
  const { dishId } = useParams();
  return <Shell>{(menu) => { const dish = menu.dishes.find((item) => item.id === dishId); return dish ? <DishView key={dish.id} dish={dish} menu={menu} /> : <main id="main"><EmptyState level="h1" title={t("guest.gone")} detail={t("guest.goneDetail")} action={<LinkButton to={`/m/${menu.restaurant.slug}`}>{t("guest.back")}</LinkButton>} /></main>; }}</Shell>;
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
/** Only the values the restaurant gave. A missing one is left out, never guessed. */
function NutritionFacts({ facts }: { facts: Nutrition }) {
  const rows = ([["energyKcal", "kcal"], ["proteinG", "g"], ["carbohydrateG", "g"], ["fatG", "g"]] as const).filter(([key]) => facts[key] !== null && facts[key] !== undefined);
  return rows.length ? <section><h2>{t("guest.nutrition")}</h2><dl className="nutrition">{rows.map(([key, unit]) => <div key={key}><dt>{t(`nutrition.${key}`)}</dt><dd className="num">{facts[key]} {unit}</dd></div>)}</dl><p className="small muted">{t("guest.nutritionNote")}</p></section> : null;
}
function DishView({ dish, menu }: { dish: PublicDish; menu: PublicMenu }) {
  const { restaurant, categories, dishes } = menu, { slug } = restaurant, [costly] = useState(() => heavyIsCostly());
  /** The 3D model, or the place of a photo. */
  const [view, setView] = useState<"model" | number>(dish.model && !costly ? "model" : 0), [status, setStatus] = useState<string | null>(null), viewer = useRef<ViewerHandle>(null), capability = useArCapability(dish.model), clear = useCallback(() => setStatus(null), []);
  const go = useNavigate(), fromMenu = (useLocation().state as { menu?: boolean } | null)?.menu === true; // Back keeps the place and the filters.
  usePageTitle(dish.name);
  useEffect(() => markSeen(slug, dish.id), [slug, dish.id]);
  const more = dishes.filter((item) => item.categoryId === dish.categoryId && item.id !== dish.id).slice(0, 4), category = categories.find((item) => item.id === dish.categoryId), tiles = (dish.model ? 1 : 0) + dish.images.length;
  return <main id="main" className="guest-body dish-page"><div className="dish-nav"><Link className="btn quiet" to={`/m/${slug}`} onClick={(event) => { if (fromMenu && !event.metaKey && !event.ctrlKey) { event.preventDefault(); go(-1); } }}><ArrowLeft size={20} aria-hidden />{t("guest.back")}</Link><span className="grow" /><ShareButton dish={dish} place={restaurant.name} /><FavoriteButton dish={dish} slug={slug} /></div>
    <div className="dish-layout"><div className="dish-stage">
      {dish.model && view === "model" ? <ModelViewer ref={viewer} model={dish.model} name={dish.name} backdrop="brand" spin arPath={capability?.path ?? null} onArStatus={setStatus} /> : <div className="dish-hero"><DishPhoto image={dish.images[view === "model" ? 0 : view]} eager sizes="(max-width: 800px) 94vw, 56vw" />{dish.model && <Button className="open3d" look="lime" onClick={() => setView("model")}><Box size={18} aria-hidden />{t("guest.open3d")}{dish.model.assets.glbBytes > 0 && <span className="num"> · {megabytes(dish.model.assets.glbBytes)}</span>}</Button>}</div>}
      {tiles > 1 ? <ul className="tiles3d" aria-label={t("guest.gallery")}>{dish.model && <li><button type="button" aria-label={t("guest.model")} aria-pressed={view === "model"} onClick={() => setView("model")}><Box size={22} aria-hidden /><span>{t("guest.model")}</span></button></li>}{dish.images.map((image, index) => <li key={image.id}><button type="button" aria-label={dish.images.length > 1 ? t("reference.photo", { number: index + 1 }) : t("guest.photo")} aria-pressed={view === index} onClick={() => setView(index)}><img src={small(image.url)} alt="" loading="lazy" /></button></li>)}</ul> : !dish.model && <p className="small muted">{t("guest.noModel")}</p>}
      {tiles > 1 && !dish.model && <p className="small muted">{t("guest.noModel")}</p>}</div>
      <div className="dish-info stack"><div><h1 tabIndex={-1}>{dish.name}</h1><p className="price num">{money(dish.priceMinor, restaurant.currency)}</p></div>{(!dish.available || dish.diets.length > 0) && <div className="row">{!dish.available && <Badge tone="warn">{t("guest.soldOut")}</Badge>}{dish.diets.map((diet) => <Badge key={diet} tone="ok">{t(`diet.${diet}`)}</Badge>)}</div>}{dish.description && <p className="lead">{dish.description}</p>}
        {dish.model && view === "model" && <><ArLauncher model={dish.model} viewer={viewer} capability={capability} status={status} onReset={clear} /><SizeStatement model={dish.model} /></>}
        {dish.ingredients.length > 0 && <section><h2>{t("guest.ingredients")}</h2><p>{dish.ingredients.join(", ")}</p></section>}<section><h2>{t("guest.allergens")}</h2>{dish.allergens.length ? <ul className="chips">{dish.allergens.map((item) => <li key={item}><Badge>{t(`allergen.${item}`)}</Badge></li>)}</ul> : <p>{t("guest.noAllergens")}</p>}<p className="small muted" style={{ marginTop: 8 }}>{t("guest.allergenNote")}</p></section>{dish.nutrition && <NutritionFacts facts={dish.nutrition} />}
        {(dish.model?.provenance === "synthetic_demo" || dish.images[0]?.source === "synthetic_demo") && <p className="small muted">{t("guest.sample")}</p>}</div></div>
    {more.length > 0 && category && <section className="more"><h2>{t("guest.more", { category: category.name })}</h2><ul className="dish-grid">{more.map((item) => <DishCard key={item.id} dish={item} menu={menu} />)}</ul></section>}</main>;
}
