import { Box, Heart, UtensilsCrossed, WifiOff } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { ServiceError } from "../../contracts/services";
import type { DishImage, PublicDish, PublicMenu } from "../../contracts/types";
import { Badge, Button, EmptyState, ErrorState } from "../../design";
import { t } from "../../i18n";
import { useOnline } from "../../lib/device";
import { money } from "../../lib/format";
import { sized } from "../../lib/picture";
import { usePublicMenu } from "../../services/hooks";
import { useFavorites } from "./favorites";
import "./customer.css";

export function Shell({ children }: { children(menu: PublicMenu): React.ReactNode }) {
  const { slug = "" } = useParams(), menu = usePublicMenu(slug), online = useOnline();
  if (menu.error && !menu.data) return <main id="main" className="guest">{menu.error instanceof ServiceError && menu.error.code === "not_found" ? <EmptyState level="h1" title={t("guest.unavailable")} detail={t("guest.unavailableDetail")} /> : <ErrorState error={menu.error} onRetry={() => menu.refetch()} />}</main>;
  if (!menu.data && !online) return <main id="main" className="guest"><EmptyState level="h1" icon={WifiOff} title={t("guest.offline")} detail={t("guest.offlineFirst")} action={<Button onClick={() => menu.refetch()}>{t("common.retry")}</Button>} /></main>;
  if (!menu.data) return <main id="main" className="guest" role="status"><span className="sr">{t("common.loading")}</span><div className="skeleton" style={{ height: 260, borderRadius: 0 }} /><div className="guest-body"><div className="dish-grid" style={{ marginTop: 24 }}>{Array.from({ length: 6 }, (_, i) => <div key={i} className="skeleton" style={{ aspectRatio: ".78" }} />)}</div></div></main>;
  return <div className="guest" data-theme={menu.data.restaurant.branding.theme}>{!online && <p className="guest-offline" role="status"><WifiOff size={16} aria-hidden />{t("guest.offlineDetail")}</p>}{children(menu.data)}<footer className="guest-foot">{t("guest.powered")}</footer></div>;
}
export function FavoriteButton({ dish, slug }: { dish: PublicDish; slug: string }) {
  const { has, toggle } = useFavorites(slug), on = has(dish.id);
  return <button type="button" className={`fav ${on ? "on" : ""}`} aria-pressed={on} aria-label={t(on ? "guest.removeFavorite" : "guest.addFavorite", { name: dish.name })} onClick={() => toggle(dish.id)}><Heart size={20} aria-hidden fill={on ? "currentColor" : "none"} /></button>;
}
/** `sizes` is how wide it is shown. The default is a card of the menu. */
export function DishPhoto({ image, eager = false, sizes = "(max-width: 560px) 46vw, 300px" }: { image: DishImage | undefined; eager?: boolean; sizes?: string }) {
  const [broken, setBroken] = useState<string>();
  return image && broken !== image.url ? <img {...sized(image.url, sizes)} alt={image.alt} loading={eager ? "eager" : "lazy"} fetchPriority={eager ? "high" : undefined} decoding="async" onError={() => setBroken(image.url)} /> : <span className="no-photo"><UtensilsCrossed size={30} aria-hidden /><span>{t("guest.noPhoto")}</span></span>;
}
export function DishCard({ dish, menu, eager = false }: { dish: PublicDish; menu: PublicMenu; eager?: boolean }) {
  const { slug, currency } = menu.restaurant;
  return <li className={`dish ${dish.available ? "" : "out"}`}><Link to={`/m/${slug}/${dish.id}`} state={{ menu: true }}><div className="dish-photo"><DishPhoto image={dish.images[0]} eager={eager} />{dish.model && <span className="tag3d"><Box size={14} aria-hidden />{t("guest.view3d")}</span>}</div><h3>{dish.name}</h3><p className="dish-text">{dish.description}</p><p className="dish-price num">{money(dish.priceMinor, currency)}{!dish.available && <Badge tone="warn">{t("guest.soldOut")}</Badge>}</p></Link><FavoriteButton dish={dish} slug={slug} /></li>;
}
