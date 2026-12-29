import { ServiceError } from "../../contracts/services";
import type { Id } from "../../contracts/types";
import { seed, type DemoState } from "./seed";

const KEY = "menuar.product.demo.v1";
const OPTIONS = "menuar.product.demo.options";

export interface DemoOptions {
  /** 1 is a natural pace. Higher values shorten captures and processing. */
  speed: number;
  latencyMs: number;
  /** Operations that fail once, for example "dishes.list". */
  failNext: string[];
}

function read<T>(key: string): T | null {
  try {
    const text = localStorage.getItem(key);
    return text ? (JSON.parse(text) as T) : null;
  } catch {
    return null;
  }
}

/** Demo data kept in this browser only. It is not a database and protects nothing. */
export class MockStore {
  private state: DemoState;
  private listeners = new Set<() => void>();
  /** False when the browser refused to store the data (private mode or full storage). */
  persisted = true;

  constructor() {
    this.state = read<DemoState>(KEY) ?? seed();
    if (typeof window !== "undefined") {
      window.addEventListener("storage", (event) => {
        if (event.key !== KEY) return;
        this.state = read<DemoState>(KEY) ?? seed();
        this.emit();
      });
    }
  }

  get options(): DemoOptions {
    return { speed: 1, latencyMs: 180, failNext: [], ...read<Partial<DemoOptions>>(OPTIONS) };
  }
  setOptions(next: Partial<DemoOptions>) {
    try {
      localStorage.setItem(OPTIONS, JSON.stringify({ ...this.options, ...next }));
    } catch { /* The demo keeps its defaults. */ }
  }

  get data(): Readonly<DemoState> {
    return this.state;
  }
  change<T>(edit: (draft: DemoState) => T): T {
    const draft = structuredClone(this.state), result = edit(draft);
    try {
      localStorage.setItem(KEY, JSON.stringify(draft));
      this.persisted = true;
    } catch {
      this.persisted = false;
    }
    this.state = draft;
    return structuredClone(result);
  }
  replace(next: DemoState) {
    this.change((draft) => { Object.assign(draft, next); });
  }
  reset() {
    this.replace(seed());
  }
  /** Tells the listener when another tab changed the demo data. */
  subscribe(listener: () => void) {
    this.listeners.add(listener);
    return () => { this.listeners.delete(listener); };
  }
  private emit() {
    this.listeners.forEach((listener) => listener());
  }

  /** Wrap an operation with the delay and faults a network would have. */
  async call<T>(name: string, run: () => T): Promise<T> {
    const { latencyMs, failNext } = this.options;
    if (latencyMs) await new Promise((done) => setTimeout(done, latencyMs));
    if (failNext.includes(name)) {
      this.setOptions({ failNext: failNext.filter((item) => item !== name) });
      throw new ServiceError("unavailable");
    }
    return structuredClone(run());
  }
}

export function newId(): Id {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
}

export function find<T extends { id: Id }>(items: readonly T[], id: Id): T {
  const item = items.find((entry) => entry.id === id);
  if (!item) throw new ServiceError("not_found");
  return item;
}
