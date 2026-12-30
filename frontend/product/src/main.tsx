import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/figtree";
import "./design/tokens.css";
import "./design/base.css";
import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router/dom";
import { createAppRouter } from "./app/router";
import { ToastProvider } from "./design";
import { createQueryClient, createServices, keys, ServicesProvider } from "./services";
import { SIGNED_OUT } from "./services/http";
import type { MockStore } from "./services/mock/store";

const services = createServices(), client = createQueryClient();
const router = createAppRouter((slug) => void client.prefetchQuery({ queryKey: keys.publicMenu(slug), queryFn: () => services.publishing.publicMenu(slug) }));
// Another tab changed the demo data: show it here too, for example in an open guest menu.
if ("store" in services) (services.store as MockStore).subscribe(() => void client.invalidateQueries());
window.addEventListener(SIGNED_OUT, () => client.setQueryData(keys.account, null)); // The pages then ask for sign-in and come back.

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={client}><ServicesProvider services={services}><ToastProvider><RouterProvider router={router} /></ToastProvider></ServicesProvider></QueryClientProvider>
  </StrictMode>,
);
