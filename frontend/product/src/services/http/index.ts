/** Adapter for the product API (backend/product_server.py). See src/contracts/README.md for the endpoint table. */
import { ServiceError, type CaptureGuidanceService, type Features, type ServiceErrorCode, type Services } from "../../contracts/services";
import type { CaptureSession, GuidanceEvent } from "../../contracts/types";

const BY_STATUS: Record<number, ServiceErrorCode> = { 400: "invalid", 401: "unauthorized", 403: "unauthorized", 404: "not_found", 409: "conflict", 413: "too_large", 422: "invalid" };

/** backend/product_server.py and backend/product_capture.py, checked on 2026-12-30. The server has no endpoint that says this. */
const FEATURES: Features = {
  engines: [{ id: "outline-hull-v1", photos: 12, minimum: 4 }, { id: "colmap-surface-v2", photos: 12, minimum: 4 }, { id: "plate-orbit-v1", photos: 24, minimum: 24, rounds: [12, 12] }],
  autoCapture: false, detailedProgress: false, restaurantCover: false,
};
/** Sent when the server no longer accepts the sign-in, so the app can ask for it again. */
export const SIGNED_OUT = "menuar:signed-out";

export function createHttpServices(baseUrl: string, fetcher: typeof fetch = fetch.bind(globalThis)): Services {
  const root = baseUrl.replace(/\/$/, "");
  async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
    let response: Response;
    const form = body instanceof FormData;
    try {
      response = await fetcher(`${root}${path}`, {
        method, credentials: "include",
        headers: { Accept: "application/json", ...(body !== undefined && !form ? { "Content-Type": "application/json" } : {}) },
        ...(body === undefined ? {} : { body: form ? body : JSON.stringify(body) }),
      });
    } catch {
      throw new ServiceError("unavailable");
    }
    if (response.status === 204) return undefined as T;
    if (!response.ok) {
      // Same envelope as backend/schemas.py ErrorResponse: { error: { code, request_id } }.
      const detail = (await response.json().catch(() => null)) as { error?: { request_id?: string; field?: string } } | null;
      if (response.status === 401 && !path.startsWith("/account/")) window.dispatchEvent(new Event(SIGNED_OUT));
      throw new ServiceError(BY_STATUS[response.status] ?? "unavailable", detail?.error?.field, detail?.error?.request_id);
    }
    return (await response.json()) as T;
  }
  const get = <T>(path: string) => request<T>("GET", path), post = <T>(path: string, body: unknown = {}) => request<T>("POST", path, body);
  const e = encodeURIComponent;

  const guidance: CaptureGuidanceService = {
    connect(sessionId, listener) {
      const url = new URL(`${root}/capture-sessions/${e(sessionId)}/guidance`, window.location.href);
      url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
      let socket: WebSocket, closed = false, wait = 500, timer: ReturnType<typeof setTimeout>, last = 0;
      const stop = () => { closed = true; clearTimeout(timer); window.removeEventListener("offline", drop); window.removeEventListener("online", again); };
      const lose = () => { clearTimeout(timer); listener.connection("interrupted"); timer = setTimeout(again, wait); wait = Math.min(wait * 2, 8000); };
      // A socket that lost its network can stay "open" for minutes.
      const drop = () => { socket.onclose = null; socket.close(); lose(); };
      /** The browser hides why a socket was refused, so ask before trying again. */
      const again = async () => {
        clearTimeout(timer);
        if (closed || socket.readyState <= 1 && socket.onclose) return;
        try {
          if ((await get<CaptureSession>(`/capture-sessions/${e(sessionId)}`)).status !== "cancelled") { if (!closed) open(); return; }
        } catch (error) {
          if (closed) return;
          if (error instanceof ServiceError && error.code === "unavailable") return lose();
        }
        stop();
        listener.connection("closed");
      };
      const open = () => {
        socket = new WebSocket(url);
        socket.onopen = () => { wait = 500; listener.connection("live"); };
        socket.onmessage = (message) => {
          const event = JSON.parse(String(message.data)) as GuidanceEvent;
          if (event.sessionId !== sessionId || event.sequence <= last) return; // Late or foreign event.
          last = event.sequence;
          listener.event(event);
        };
        socket.onclose = () => {
          socket.onclose = null;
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
    account: { current: () => get("/account"), signIn: (input) => post("/account/sign-in", input), signUp: (input) => post("/account/sign-up", input), signOut: () => post("/account/sign-out") },
    restaurant: { get: () => get("/restaurant"), save: (input) => request("PUT", "/restaurant", input) },
    menu: {
      categories: () => get("/categories"),
      createCategory: (name) => post("/categories", { name }),
      renameCategory: (id, name) => request("PATCH", `/categories/${e(id)}`, { name }),
      removeCategory: (id) => request("DELETE", `/categories/${e(id)}`),
      reorderCategories: (ids) => request("PUT", "/categories/order", { ids }),
    },
    dishes: {
      list: () => get("/dishes"), get: (id) => get(`/dishes/${e(id)}`), create: (input) => post("/dishes", input),
      update: (id, input) => request("PATCH", `/dishes/${e(id)}`, input), remove: (id) => request("DELETE", `/dishes/${e(id)}`),
      addImage: (id, { blob, alt }) => { const form = new FormData(); form.set("image", blob); form.set("alt", alt); return post(`/dishes/${e(id)}/images`, form); },
      removeImage: (id, imageId) => request("DELETE", `/dishes/${e(id)}/images/${e(imageId)}`),
      setCover: (id, imageId) => request("PUT", `/dishes/${e(id)}/cover`, { imageId }),
    },
    captureSessions: { list: () => get("/capture-sessions"), get: (id) => get(`/capture-sessions/${e(id)}`), create: ({ dishId, engine }) => post("/capture-sessions", { dishId, ...(engine ? { engine } : {}) }), addFrame: (id, image) => { const form = new FormData(); form.set("image", image, "photo.jpg"); return post(`/capture-sessions/${e(id)}/frames`, form); }, remove: (id) => request("DELETE", `/capture-sessions/${e(id)}`), setStatus: (id, status) => request("PATCH", `/capture-sessions/${e(id)}`, { status }) },
    guidance,
    reconstruction: { list: () => get("/jobs"), get: (id) => get(`/jobs/${e(id)}`), start: (sessionId) => post("/jobs", { sessionId }), retry: (id) => post(`/jobs/${e(id)}/retry`), cancel: (id) => post(`/jobs/${e(id)}/cancel`) },
    models: { list: (dishId) => get(`/models${dishId ? `?dishId=${e(dishId)}` : ""}`), get: (id) => get(`/models/${e(id)}`), review: (id, decision) => post(`/models/${e(id)}/review`, decision) },
    publishing: { state: () => get("/publication"), setMenuPublished: (published) => request("PUT", "/publication", { published }), setDishPublished: (id, published) => request("PUT", `/dishes/${e(id)}/publication`, { published }), publicMenu: (slug) => get(`/public/menus/${e(slug)}`) },
  };
}
