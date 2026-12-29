import { Aperture, Box, Eye, House, LogOut, Menu as MenuIcon, QrCode, Settings, Store, UtensilsCrossed, Workflow, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Navigate, NavLink, Outlet, useLocation } from "react-router";
import { Badge, Button, Dialog, Loaded, Skeletons, useAction } from "../../design";
import { Monogram } from "../../design/brand";
import { t, type TextKey } from "../../i18n";
import { useServices } from "../../services";
import { useAccount, useJobs, useModels, useRestaurant } from "../../services/hooks";

interface Item { to: string; label: TextKey; icon: LucideIcon; end?: boolean; mark?: number }
const link = ({ to, label, icon: Icon, end = false, mark = 0 }: Item) => <NavLink key={to} to={to} end={end}><Icon size={20} aria-hidden /><span>{t(label)}</span>{mark > 0 && <b className="num">{mark}</b>}</NavLink>;

export function StudioLayout() {
  const account = useAccount(), restaurant = useRestaurant(), jobs = useJobs(), models = useModels(), location = useLocation();
  const services = useServices(), { run } = useAction(), [more, setMore] = useState(false);
  if (account.data === null) return <Navigate to={`/sign-in?next=${encodeURIComponent(location.pathname)}`} replace />;
  if (restaurant.data && account.data && !restaurant.data.onboarded) return <Navigate to="/onboarding" replace />;
  const running = jobs.data?.filter((job) => job.status === "running" || job.status === "queued").length ?? 0, review = models.data?.filter((model) => model.review === "in_review").length ?? 0;
  const items: Item[] = [
    { to: "/studio", label: "nav.overview", icon: House, end: true }, { to: "/studio/menu", label: "nav.menu", icon: UtensilsCrossed },
    { to: "/studio/capture", label: "nav.capture", icon: Aperture }, { to: "/studio/jobs", label: "nav.jobs", icon: Workflow, mark: running }, { to: "/studio/models", label: "nav.models", icon: Box, mark: review },
    { to: "/studio/publish", label: "nav.publish", icon: QrCode }, { to: "/studio/preview", label: "nav.preview", icon: Eye }, { to: "/studio/restaurant", label: "nav.brand", icon: Store }, { to: "/studio/settings", label: "nav.settings", icon: Settings },
  ];
  const pick = (...labels: TextKey[]) => items.filter((item) => labels.includes(item.label));
  // A fresh page drops everything read for this account.
  const signOut = () => run(() => services.account.signOut(), () => window.location.assign(import.meta.env.BASE_URL));
  const identity = <div className="studio-id"><Monogram text={restaurant.data?.branding.monogram ?? ""} /><strong className="truncate">{restaurant.data?.name}</strong></div>;
  const demo = services.kind === "mock" && <span title={t("app.demoDetail")}><Badge tone="warn">{t("app.demo")}</Badge></span>;
  return <div className="studio">
    <aside className="studio-side on-night">{identity}<nav aria-label={t("nav.main")}>{pick("nav.overview", "nav.menu").map(link)}<hr />{pick("nav.capture", "nav.jobs", "nav.models").map(link)}<hr />{pick("nav.publish", "nav.preview").map(link)}<hr />{pick("nav.brand", "nav.settings").map(link)}</nav><div className="studio-foot">{demo}<Button look="night" onClick={signOut}><LogOut size={18} aria-hidden />{t("auth.signOut")}</Button></div></aside>
    <header className="studio-top on-night">{identity}{demo}</header>
    <main id="main" className="studio-main"><Loaded of={[account, restaurant]} skeleton={<Skeletons />}>{() => <Outlet />}</Loaded></main>
    <nav className="studio-bottom on-night" aria-label={t("nav.main")}>{pick("nav.overview", "nav.menu", "nav.capture", "nav.models").map(link)}<button type="button" onClick={() => setMore(true)}><MenuIcon size={20} aria-hidden /><span>{t("common.more")}</span></button></nav>
    <Dialog open={more} kind="sheet" title={t("nav.more")} onClose={() => setMore(false)}><nav className="studio-more" aria-label={t("nav.more")} onClick={(event) => { if ((event.target as HTMLElement).closest("a")) setMore(false); }}>{pick("nav.jobs", "nav.publish", "nav.preview", "nav.brand", "nav.settings").map(link)}<button type="button" onClick={signOut}><LogOut size={20} aria-hidden /><span>{t("auth.signOut")}</span></button></nav></Dialog>
  </div>;
}
