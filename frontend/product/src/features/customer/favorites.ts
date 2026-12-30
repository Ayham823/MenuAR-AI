import { useSyncExternalStore } from "react";
import type { Id } from "../../contracts/types";

/** Lists of dishes that stay on this device, per restaurant. Nothing is sent anywhere. */
const listeners = new Set<() => void>(), cache = new Map<string, readonly Id[]>(), NONE: readonly Id[] = [];
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
function read(key: string): readonly Id[] {
  if (!cache.has(key)) {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(key) ?? "[]");
      cache.set(key, Array.isArray(saved) ? saved.filter((id): id is Id => typeof id === "string") : NONE);
    } catch { cache.set(key, NONE); }
  }
  return cache.get(key)!;
}
function write(key: string, next: readonly Id[]) {
  cache.set(key, next);
  try { localStorage.setItem(key, JSON.stringify(next)); } catch { /* Kept for this visit only. */ }
  listeners.forEach((listener) => listener());
}

export function useFavorites(slug: string) {
  const key = `menuar.favorites.${slug}`, ids = useSyncExternalStore(subscribe, () => read(key));
  return { ids, has: (id: Id) => ids.includes(id), toggle: (id: Id) => write(key, ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]) };
}
const recent = (slug: string) => `menuar.recent.${slug}`, KEEP = 8;
/** Newest first. */
export const useRecent = (slug: string) => useSyncExternalStore(subscribe, () => read(recent(slug)));
export const markSeen = (slug: string, id: Id) => write(recent(slug), [id, ...read(recent(slug)).filter((item) => item !== id)].slice(0, KEEP));
