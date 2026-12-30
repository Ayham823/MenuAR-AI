import { useQuery } from "@tanstack/react-query";
import type { Features } from "../contracts/services";
import type { Id, ReconstructionJob } from "../contracts/types";
import { keys, useServices } from ".";

const moving = (job?: ReconstructionJob) => job?.status === "queued" || job?.status === "running";

/** The server's engines, so a new one appears without a change here. The simulator has none to ask for. `fresh` asks again even when the list was just read. */
export const useEngines = (fresh = false) => { const s = useServices(); return useQuery({ queryKey: ["engines"], refetchOnMount: fresh ? "always" : true, queryFn: async () => (await s.reconstruction.engines?.()) ?? [] }); };
export const useFeatures = (): Features => { const { features } = useServices(), { data } = useEngines(); return data?.length ? { ...features, engines: data } : features; };
export const useAccount = () => { const s = useServices(); return useQuery({ queryKey: keys.account, queryFn: () => s.account.current() }); };
export const useRestaurant = () => { const s = useServices(); return useQuery({ queryKey: keys.restaurant, queryFn: () => s.restaurant.get() }); };
export const useCategories = () => { const s = useServices(); return useQuery({ queryKey: keys.categories, queryFn: () => s.menu.categories() }); };
export const useDishes = () => { const s = useServices(); return useQuery({ queryKey: keys.dishes, queryFn: () => s.dishes.list() }); };
export const useDish = (id: Id) => { const s = useServices(); return useQuery({ queryKey: keys.dish(id), queryFn: () => s.dishes.get(id) }); };
export const useSessions = () => { const s = useServices(); return useQuery({ queryKey: keys.sessions, queryFn: () => s.captureSessions.list() }); };
export const useSession = (id: Id) => { const s = useServices(); return useQuery({ queryKey: keys.session(id), queryFn: () => s.captureSessions.get(id) }); };
export const useJobs = () => { const s = useServices(); return useQuery({ queryKey: keys.jobs, queryFn: () => s.reconstruction.list(), refetchInterval: (q) => (q.state.data?.some(moving) ? 1000 : false) }); };
export const useJob = (id: Id | null) => { const s = useServices(); return useQuery({ queryKey: keys.job(id ?? "none"), enabled: Boolean(id), queryFn: () => s.reconstruction.get(id!), refetchInterval: (q) => (moving(q.state.data) ? 700 : false) }); };
export const useModels = () => { const s = useServices(); return useQuery({ queryKey: keys.models, queryFn: () => s.models.list() }); };
export const useModel = (id: Id) => { const s = useServices(); return useQuery({ queryKey: keys.model(id), queryFn: () => s.models.get(id) }); };
export const usePublication = () => { const s = useServices(); return useQuery({ queryKey: keys.publication, queryFn: () => s.publishing.state() }); };
export const usePublicMenu = (slug: string) => { const s = useServices(); return useQuery({ queryKey: keys.publicMenu(slug), queryFn: () => s.publishing.publicMenu(slug) }); };
