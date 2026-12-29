import { useSyncExternalStore } from "react";
import type { Id } from "../../contracts/types";

const listeners = new Set<() => void>(), cache = new Map<string, readonly Id[]>(), NONE: readonly Id[] = [];
const key = (slug: string) => `menuar.favorites.${slug}`;
function read(slug: string): readonly Id[] {
  if (!cache.has(slug)) {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(key(slug)) ?? "[]");
      cache.set(slug, Array.isArray(saved) ? saved.filter((id): id is Id => typeof id === "string") : NONE);
    } catch { cache.set(slug, NONE); }
  }
  return cache.get(slug)!;
}
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };

/** Favorites stay on this device, per restaurant. */
export function useFavorites(slug: string) {
  const ids = useSyncExternalStore(subscribe, () => read(slug));
  return {
    ids, has: (id: Id) => ids.includes(id),
    toggle(id: Id) {
      const next = ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id];
      cache.set(slug, next);
      try { localStorage.setItem(key(slug), JSON.stringify(next)); } catch { /* Kept for this visit only. */ }
      listeners.forEach((listener) => listener());
    },
  };
}
