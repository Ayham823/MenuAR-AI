import { createContext, use, useCallback, type ReactNode } from "react";
import { QueryClient, useQueryClient } from "@tanstack/react-query";
import type { Services } from "../contracts/services";
import type { Id } from "../contracts/types";
import { createHttpServices } from "./http";
import { createMockServices } from "./mock";

/** The only place that picks an adapter: demo data by default, or a real server with VITE_SERVICES=http and VITE_API_BASE_URL. */
export function createServices(): Services {
  if (import.meta.env.VITE_SERVICES !== "http") return createMockServices();
  const base = import.meta.env.VITE_API_BASE_URL as string | undefined;
  if (!base) throw new Error("VITE_API_BASE_URL is required when VITE_SERVICES=http");
  return createHttpServices(base);
}

const Context = createContext<Services | null>(null);
export const ServicesProvider = ({ services, children }: { services: Services; children: ReactNode }) => <Context value={services}>{children}</Context>;
export function useServices(): Services {
  const services = use(Context);
  if (!services) throw new Error("ServicesProvider is missing");
  return services;
}
export const createQueryClient = () => new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 5_000, refetchOnWindowFocus: false } } });

export const keys = {
  account: ["account"], restaurant: ["restaurant"], categories: ["categories"], dishes: ["dishes"], dish: (id: Id) => ["dishes", id],
  sessions: ["sessions"], session: (id: Id) => ["sessions", id], jobs: ["jobs"], job: (id: Id) => ["jobs", id],
  models: ["models"], model: (id: Id) => ["models", id], publication: ["publication"], publicMenu: (slug: string) => ["public", slug],
} as const;
/** After signing in or out. Nothing read for the previous account may be shown to the next one. */
export function useAccountChange() {
  const client = useQueryClient();
  return useCallback(() => { client.removeQueries({ type: "inactive" }); return client.invalidateQueries(); }, [client]);
}
export function useRefresh() {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries(), [client]);
}
