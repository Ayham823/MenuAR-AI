/** Adapter for the product API (backend/product_server.py). See src/contracts/README.md for the endpoint table. */
import { ServiceError, type CaptureGuidanceService, type EngineOption, type Features, type SizeCard, type WalkPlan, type ServiceErrorCode, type Services } from "../../contracts/services";
import type { CaptureSession, GuidanceEvent } from "../../contracts/types";

const BY_STATUS: Record<number, ServiceErrorCode> = { 400: "invalid", 401: "unauthorized", 403: "unauthorized", 429: "busy", 404: "not_found", 409: "conflict", 413: "too_large", 422: "invalid" };

/** configs/product-engines.json, read on 2026-12-30. Used until `GET /engines` has answered. */
const FEATURES: Features = {
  engines: [{ id: "outline-hull-v1", photos: 12, minimum: 4 }, { id: "colmap-surface-v2", photos: 12, minimum: 4 }, { id: "plate-orbit-v1", photos: 24, minimum: 24, rounds: [12, 12] }, { id: "outline-hull-v2", photos: 90, minimum: 90, walk: { secondsBetweenPhotos: 0.5, longestSide: 1280 }, sizeCard: { markerId: 0, sideMm: 50 } }],
  autoCapture: false, restaurantCover: true,
};
interface ServerEngine { id: string; default: boolean; minimumPhotos: number; recommendedPhotos: number; rounds: number[] | null; walk?: WalkPlan | null; sizeCard?: SizeCard | null; availability: { available: boolean } }
const engine = ({ id, minimumPhotos, recommendedPhotos, rounds, walk, sizeCard, availability }: ServerEngine): EngineOption & { available: boolean } => ({ id, photos: recommendedPhotos, minimum: minimumPhotos, ...(rounds ? { rounds } : {}), ...(walk ? { walk } : {}), ...(sizeCard ? { sizeCard } : {}), available: availability.available });
/** Sent when the server no longer accepts the sign-in, so the app can ask for it again. */
export const SIGNED_OUT = "menuar:signed-out";

export function createHttpServices(baseUrl: string, fetcher: typeof fetch = fetch.bind(globalThis)): Services {
  const root = baseUrl.replace(/\/$/, "");
  async function request<T>(method: string, path: string, body?: unknown, key?: string): Promise<T> {
    let response: Response;
    const form = body instanceof FormData;
    try {
      response = await fetcher(`${root}${path}`, {
        method, credentials: "include",
        headers: { Accept: "application/json", ...(body !== undefined && !form ? { "Content-Type": "application/json" } : {}), ...(key ? { "Idempotency-Key": key } : {}) },
        ...(body === undefined ? {} : { body: form ? body : JSON.stringify(body) }),
      });
    } catch {
      throw new ServiceError("unavailable");
    }
    if (response.status === 204) return undefined as T;
    if (!response.ok) {
      // Same envelope as backend/schemas.py ErrorResponse: { error: { code, request_id } }.
      const detail = (await response.json().catch(() => null)) as { error?: { request_id?: string; field?: string; reason?: string } } | null;
      if (response.status === 401 && !path.startsWith("/account/")) window.dispatchEvent(new Event(SIGNED_OUT));
      throw new ServiceError(BY_STATUS[response.status] ?? "unavailable", detail?.error?.field, detail?.error?.request_id, detail?.error?.reason);
    }
    return (await response.json()) as T;
  }
  const get = <T>(path: string) => request<T>("GET", path), post = <T>(path: string, body: unknown = {}) => request<T>("POST", path, body);
  const e = encodeURIComponent, sent = new WeakMap<Blob, string>();
  /** The same photo keeps its key, so sending it again after a lost answer never stores it twice. */
  const keyOf = (blob: Blob) => { const key = sent.get(blob) ?? Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join(""); sent.set(blob, key); return key; };
  const picture = (blob: Blob, name: string) => { const form = new FormData(); form.set("image", blob, name); return form; };
  /**
   * A delete can end in an error although it happened, for example while the server still sends a deleted model.
   * So after a failure the record itself is asked for: when it is gone, the delete worked.
   */
  async function drop(path: string): Promise<void> {
    try {
      await request("DELETE", path);
    } catch (error) {
      if (!(error instanceof ServiceError) || !["not_found", "unavailable"].includes(error.code)) throw error;
      const gone = error.code === "not_found" || await get(path).then(() => false, (now: unknown) => now instanceof ServiceError && now.code === "not_found");
      if (!gone) throw error;
    }
  }

  const guidance: CaptureGuidanceService = {
    connect(sessionId, listener) {
      const url = new URL(`${root}/capture-sessions/${e(sessionId)}/guidance`, window.location.href);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      let socket: WebSocket, closed = false, wait = 500, timer: ReturnType<typeof setTimeout>, last = 0, opened = false, refused = false, asking = false;
      const stop = () => { closed = true; clearTimeout(timer); window.removeEventListener("offline", drop); window.removeEventListener("online", again); };
      const lose = () => { clearTimeout(timer); listener.connection("interrupted"); timer = setTimeout(again, wait); wait = Math.min(wait * 2, 8000); };
      // A socket that lost its network can stay "open" for minutes.
      const drop = () => { if (asking) return; socket.onclose = null; socket.close(); lose(); };
      /** The browser hides why a socket was refused, so ask before trying again. */
      const again = async () => {
        clearTimeout(timer);
        if (closed || asking || socket.readyState <= 1 && socket.onclose) return;
        try {
          if ((await get<CaptureSession>(`/capture-sessions/${e(sessionId)}`)).status !== "cancelled") { if (!closed) { if (refused) void ask(); else open(); } return; }
        } catch (error) {
          if (closed) return;
          if (error instanceof ServiceError && error.code === "unavailable") return lose();
        }
        stop();
        listener.connection("closed");
      };
      const hear = (event: GuidanceEvent) => {
        if (event.sessionId !== sessionId || event.sequence <= last) return; // Late or foreign event.
        last = event.sequence;
        listener.event(event);
      };
      /**
       * Safari on an iPhone refuses a socket to a server with a self-signed certificate, although the person accepted the page.
       * When the server answers but its socket never opened, the same events come over plain requests: each waits until something is new.
       */
      const ask = async () => {
        if (asking || closed) return;
        asking = true;
        let mark = "", live = false;
        while (!closed) {
          const begun = performance.now();
          try {
            const answer = await get<{ mark: string; event: GuidanceEvent } | undefined>(`/capture-sessions/${e(sessionId)}/guidance${mark ? `?after=${e(mark)}` : ""}`);
            if (closed) return;
            if (!live) { live = true; wait = 500; listener.connection("live"); }
            if (answer) { mark = answer.mark; hear(answer.event); } else if (performance.now() - begun < 1000) await new Promise((done) => setTimeout(done, 1000)); // A server that does not wait is not asked without end.
          } catch (error) {
            if (closed) return;
            if (!(error instanceof ServiceError) || !["unavailable", "busy"].includes(error.code)) { stop(); listener.connection("closed"); return; }
            live = false;
            listener.connection("interrupted");
            await new Promise((done) => setTimeout(done, wait));
            wait = Math.min(wait * 2, 8000);
          }
        }
      };
      const open = () => {
        socket = new WebSocket(url);
        const own = socket, late = setTimeout(() => { if (own.readyState === 0 && own.onclose) { refused = !opened; own.onclose = null; own.close(); if (!closed) lose(); } }, 4000);
        socket.onopen = () => { clearTimeout(late); opened = true; wait = 500; listener.connection("live"); };
        socket.onmessage = (message) => {
          hear(JSON.parse(String(message.data)) as GuidanceEvent);
        };
        socket.onclose = () => {
          clearTimeout(late);
          own.onclose = null;
          refused = !opened;
          if (!closed) lose();
        };
      };
      window.addEventListener("offline", drop);
      window.addEventListener("online", again);
      listener.connection("connecting");
      open();
      return {
        send: (command) => { if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(command)); },
        close: () => { stop(); socket.close(); listener.connection("closed"); },
      };
    },
  };

  return {
    kind: "http",
    features: FEATURES,
    account: { current: () => get("/account"), signIn: (input) => post("/account/sign-in", input), signUp: (input) => post("/account/sign-up", input), signOut: () => post("/account/sign-out"), changePassword: (input) => post("/account/password", input), signOutEverywhere: () => post("/account/sign-out-everywhere") },
    restaurant: { get: () => get("/restaurant"), save: (input) => request("PUT", "/restaurant", input), addCover: (image) => { const form = picture(image, "cover.jpg"); form.set("alt", ""); return post("/restaurant/cover", form); }, storage: () => get("/storage") },
    menu: {
      categories: () => get("/categories"),
      createCategory: (name) => post("/categories", { name }),
      renameCategory: (id, name) => request("PATCH", `/categories/${e(id)}`, { name }),
      removeCategory: (id) => request("DELETE", `/categories/${e(id)}`),
      reorderCategories: (ids) => request("PUT", "/categories/order", { ids }),
    },
    dishes: {
      list: () => get("/dishes"), get: (id) => get(`/dishes/${e(id)}`), create: (input) => post("/dishes", input),
      update: (id, input) => request("PATCH", `/dishes/${e(id)}`, input), updateMany: (ids, change) => request("PATCH", "/dishes", { ids, ...change }), remove: (id) => drop(`/dishes/${e(id)}`),
      addImage: (id, { blob, alt }) => { const form = new FormData(); form.set("image", blob); form.set("alt", alt); return post(`/dishes/${e(id)}/images`, form); },
      removeImage: (id, imageId) => request("DELETE", `/dishes/${e(id)}/images/${e(imageId)}`),
      setCover: (id, imageId) => request("PUT", `/dishes/${e(id)}/cover`, { imageId }),
    },
    captureSessions: { list: () => get("/capture-sessions"), get: (id) => get(`/capture-sessions/${e(id)}`), create: ({ dishId, engine, sizeCardMm }) => post("/capture-sessions", { dishId, ...(engine ? { engine } : {}), ...(sizeCardMm ? { sizeCardMm } : {}) }), addFrame: (id, image, answers) => { const form = picture(image, "photo.jpg"); if (answers) { if (answers.decisionId) form.set("decisionId", answers.decisionId); form.set("pose", JSON.stringify(answers.pose)); } return request("POST", `/capture-sessions/${e(id)}/frames`, form, keyOf(image)); }, withdraw: (id, position) => post(`/capture-sessions/${e(id)}/frames/${position}/withdraw`), resume: (id) => post(`/capture-sessions/${e(id)}/continue`), experiment: (id, setup) => post(`/capture-sessions/${e(id)}/experiment`, setup), records: (id, records) => post(`/capture-sessions/${e(id)}/records`, { records }), report: (id, event) => post(`/capture-sessions/${e(id)}/decision-events`, event), remove: (id) => drop(`/capture-sessions/${e(id)}`), photos: (id) => get(`/capture-sessions/${e(id)}/frames`), setStatus: (id, status) => request("PATCH", `/capture-sessions/${e(id)}`, { status }) },
    guidance,
    research: { e06: () => get("/research/e06") },
    reconstruction: { list: () => get("/jobs"), get: (id) => get(`/jobs/${e(id)}`), start: (sessionId) => post("/jobs", { sessionId }), retry: (id) => post(`/jobs/${e(id)}/retry`), cancel: (id) => post(`/jobs/${e(id)}/cancel`), engines: async () => (await get<ServerEngine[]>("/engines")).toSorted((a, b) => Number(b.default) - Number(a.default)).map(engine) },
    models: { list: (dishId) => get(`/models${dishId ? `?dishId=${e(dishId)}` : ""}`), get: (id) => get(`/models/${e(id)}`), review: (id, decision) => post(`/models/${e(id)}/review`, decision), addPoster: (id, image) => post(`/models/${e(id)}/poster`, picture(image, "poster.jpg")), measure: (id, lengthM) => request("PUT", `/models/${e(id)}/measurement`, { lengthM }) },
    publishing: { state: () => get("/publication"), setMenuPublished: (published) => request("PUT", "/publication", { published }), setDishPublished: (id, published) => request("PUT", `/dishes/${e(id)}/publication`, { published }), publicMenu: (slug) => get(`/public/menus/${e(slug)}`) },
  };
}
