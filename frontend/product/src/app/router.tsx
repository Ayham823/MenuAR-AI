import { Compass } from "lucide-react";
import { useEffect } from "react";
import { createBrowserRouter, Navigate, Outlet, ScrollRestoration, useLocation, useRouteError, type RouteObject } from "react-router";
import { EmptyState, ErrorState, LinkButton, Skeletons, usePageTitle } from "../design";
import { t } from "../i18n";
const DIRECT = import.meta.env.VITE_DIRECT_CAPTURE === "1"; // Written here and not imported: only then does the build leave the page away.

function Root() {
  const { pathname } = useLocation();
  useEffect(() => {
    // Tell screen readers and keyboards that the page changed.
    const frame = requestAnimationFrame(() => { if (document.activeElement === document.body) document.querySelector<HTMLElement>("h1[tabindex]")?.focus({ preventScroll: true }); });
    return () => cancelAnimationFrame(frame);
  }, [pathname]);
  return <><a className="skip" href="#main">{t("app.skip")}</a><Outlet /><ScrollRestoration /></>;
}
function NotFound() {
  usePageTitle(t("app.notFound"));
  return <main id="main"><EmptyState level="h1" icon={Compass} title={t("app.notFound")} detail={t("app.notFoundDetail")} action={<LinkButton to="/">{t("app.goHome")}</LinkButton>} /></main>;
}
function Crash() {
  return <main id="main"><ErrorState error={useRouteError()} onRetry={() => window.location.reload()} /></main>;
}
const page = <K extends string>(load: () => Promise<Record<K, React.ComponentType>>, name: K): Pick<RouteObject, "lazy"> => ({ lazy: async () => ({ Component: (await load())[name] }) });
const account = () => import("../features/account/pages"), studio = () => import("../features/studio"), guest = () => import("../features/customer"), capture = () => import("../features/capture/CapturePage"), direct = () => import("../features/capture/direct");

/** Reads a public menu while its page is still loading, so that a guest waits for one of them and not for both in turn. Only on arrival: a changed filter needs no new menu. */
export type EarlyMenu = (slug: string) => void;
const routes = (early: EarlyMenu): RouteObject[] => { const loader: RouteObject["loader"] = ({ params }) => { early(params.slug!); return null; }, shouldRevalidate = () => false; return [{
  Component: Root, ErrorBoundary: Crash, HydrateFallback: () => <div style={{ padding: 24 }}><Skeletons /></div>,
  children: [
    DIRECT ? { index: true, Component: () => <Navigate to="/start" replace /> } : { index: true, ...page(account, "Landing") },
    { path: "sign-in", ...page(account, "SignIn") },
    { path: "sign-up", ...page(account, "SignUp") },
    { path: "onboarding", ...page(account, "Onboarding") },
    { path: "studio", ...page(studio, "StudioLayout"), children: [
      { index: true, ...page(studio, "Overview") },
      { path: "menu", ...page(studio, "MenuPage") },
      { path: "dishes/new", ...page(studio, "NewDish") },
      { path: "dishes/:dishId", ...page(studio, "DishPage") },
      { path: "capture", ...page(studio, "SessionsPage") },
      { path: "jobs", ...page(studio, "JobsPage") },
      { path: "jobs/diagnostics", ...page(studio, "DiagnosticsPage") },
      { path: "jobs/:jobId", ...page(studio, "BuildPage") },
      { path: "models", ...page(studio, "ModelsPage") },
      { path: "models/compare/:dishId", ...page(studio, "ComparePage") },
      { path: "models/:modelId", ...page(studio, "ReviewPage") },
      { path: "publish", ...page(studio, "PublishPage") },
      { path: "print", ...page(() => import("../features/studio/print"), "PrintPage") },
      { path: "size-card", ...page(() => import("../features/studio/print"), "SizeCardPage") },
      { path: "research", ...page(() => import("../features/studio/research"), "ResearchPage") },
      { path: "preview", ...page(studio, "PreviewPage") },
      { path: "restaurant", ...page(studio, "RestaurantPage") },
      { path: "settings", ...page(studio, "SettingsPage") },
    ] },
    ...(DIRECT ? [{ path: "start", ...page(direct, "StartPage") }, { path: "start/:sessionId", ...page(capture, "DirectCapturePage") }] : []),
    { path: "capture/:sessionId", ...page(capture, "CapturePage") },
    { path: "device-check/:slug?", ...page(() => import("../features/device"), "DeviceCheck") },
    { path: "m/:slug", loader, shouldRevalidate, ...page(guest, "GuestMenu") },
    { path: "m/:slug/:dishId", loader, shouldRevalidate, ...page(() => import("../features/customer/dish"), "GuestDish") },
    { path: "*", Component: NotFound },
  ],
}]; };
export const createAppRouter = (early: EarlyMenu) => createBrowserRouter(routes(early), { basename: import.meta.env.BASE_URL });
