import { afterEach, describe, expect, it, vi } from "../../../frontend/product/testing/unit";
import { createHttpServices, SIGNED_OUT } from "../../../frontend/product/src/services/http";
import type { GuidanceEvent } from "../../../frontend/product/src/contracts/types";

const reply = (status: number, body?: unknown) => new Response(body === undefined ? null : JSON.stringify(body), { status });
function api(response: () => Response | Promise<Response>) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  const services = createHttpServices("https://api.example/product/", (async (url: string, init: RequestInit) => { calls.push({ url, method: init.method!, body: init.body }); return response(); }) as typeof fetch);
  return { services, calls };
}

describe("requests", () => {
  it("uses the configured base address and JSON bodies", async () => {
    const { services, calls } = api(() => reply(200, {}));
    await services.dishes.update("a/b", { available: false });
    await services.models.list("d1");
    await services.publishing.publicMenu("copper-fig");
    expect(calls).toEqual([
      { url: "https://api.example/product/dishes/a%2Fb", method: "PATCH", body: '{"available":false}' },
      { url: "https://api.example/product/models?dishId=d1", method: "GET", body: undefined },
      { url: "https://api.example/product/public/menus/copper-fig", method: "GET", body: undefined },
    ]);
  });
  it("reads the engines from the server, its default first, with a walk only where one is set", async () => {
    const engine = { minimumPhotos: 4, recommendedPhotos: 12, rounds: null, walk: null, availability: { available: true, reasons: [] }, default: false }, walk = { secondsBetweenPhotos: 0.5, longestSide: 1280 };
    const { services } = api(() => reply(200, [{ ...engine, id: "a" }, { ...engine, id: "b", default: true, minimumPhotos: 60, recommendedPhotos: 90, walk, availability: { available: false, reasons: ["x"] } }]));
    expect(await services.reconstruction.engines!()).toEqual([{ id: "b", photos: 90, minimum: 60, walk, available: false }, { id: "a", photos: 12, minimum: 4, available: true }]);
  });
  it("sends pictures as a form", async () => {
    const { services, calls } = api(() => reply(201, {}));
    await services.dishes.addImage("d1", { blob: new Blob(["x"]), alt: "Soup" });
    expect((calls[0]!.body as FormData).get("alt")).toBe("Soup");
  });
  it("starts a capture with an engine and sends each photo as `image`", async () => {
    const { services, calls } = api(() => reply(200, {}));
    await services.captureSessions.create({ dishId: "d1", engine: "plate-orbit-v1", scenario: "smooth" });
    await services.captureSessions.addFrame!("s1", new Blob(["x"], { type: "image/jpeg" }));
    expect(calls[0]!.body).toBe('{"dishId":"d1","engine":"plate-orbit-v1"}');
    expect(calls[1]!.url).toBe("https://api.example/product/capture-sessions/s1/frames");
    expect((calls[1]!.body as FormData).get("image")).toBeInstanceOf(Blob);
  });
  it("announces an ended sign-in, but not a wrong password", async () => {
    const heard = vi.fn(), { services } = api(() => reply(401));
    window.addEventListener(SIGNED_OUT, heard);
    await services.account.signIn({ email: "a", password: "b" }).catch(() => {});
    expect(heard).not.toHaveBeenCalled();
    await services.dishes.list().catch(() => {});
    expect(heard).toHaveBeenCalledOnce();
    window.removeEventListener(SIGNED_OUT, heard);
  });
  it.each([[404, "not_found"], [409, "conflict"], [401, "unauthorized"], [403, "unauthorized"], [413, "too_large"], [422, "invalid"], [429, "busy"], [500, "unavailable"]])("turns HTTP %i into %s and keeps the request id", async (status, code) => {
    const { services } = api(() => reply(status, { error: { code: "x", request_id: "r-1" } }));
    await expect(services.dishes.list()).rejects.toMatchObject({ code, requestId: "r-1" });
  });
  it("reports an unreachable server and a page that is not JSON", async () => {
    await expect(api(() => Promise.reject(new TypeError("offline"))).services.dishes.list()).rejects.toMatchObject({ code: "unavailable" });
    await expect(api(() => new Response("<html>", { status: 502 })).services.dishes.list()).rejects.toMatchObject({ code: "unavailable" });
  });
  it.each([[500, 404, true], [500, 200, false], [404, 404, true], [409, 200, false]])("a delete that ends in %i while the record answers %i", async (first, then, gone) => {
    let asked = 0;
    const { services, calls } = api(() => reply(asked++ ? then : first, {})), work = services.captureSessions.remove("s1");
    await (gone ? expect(work).resolves.toBeUndefined() : expect(work).rejects.toMatchObject({ name: "ServiceError" }));
    expect(calls.filter((call) => call.method === "DELETE")).toHaveLength(1); // It asks, and never deletes twice.
  });
  it("changes several dishes, and saves a model's picture, in one request each", async () => {
    const { services, calls } = api(() => reply(200, []));
    await services.dishes.updateMany(["a", "b"], { available: false });
    await services.models.addPoster!("m1", new Blob(["x"], { type: "image/jpeg" }));
    expect(calls.map(({ method, url }) => `${method} ${url}`)).toEqual(["PATCH https://api.example/product/dishes", "POST https://api.example/product/models/m1/poster"]);
    expect(JSON.parse(calls[0]!.body as string)).toEqual({ ids: ["a", "b"], available: false });
    expect((calls[1]!.body as FormData).get("image")).toBeInstanceOf(Blob);
  });
  it("sends the same photo again with the same key", async () => {
    const keys: string[] = [], services = createHttpServices("/x", (async (_: string, init: RequestInit) => { keys.push((init.headers as Record<string, string>)["Idempotency-Key"]!); return reply(200, {}); }) as typeof fetch), photo = new Blob(["a"]);
    for (const blob of [photo, photo, new Blob(["a"])]) await services.captureSessions.addFrame!("s1", blob);
    expect(keys[0]).toMatch(/^[0-9a-f]{32}$/);
    expect([keys[1] === keys[0], keys[2] === keys[0]]).toEqual([true, false]);
  });
  it("accepts an empty answer", async () => { await expect(api(() => reply(204)).services.dishes.remove("d1")).resolves.toBeUndefined(); });
});

describe("guidance socket", () => {
  class FakeSocket {
    static OPEN = 1;
    static all: FakeSocket[] = [];
    readyState = 1;
    sent: string[] = [];
    onopen?: () => void; onmessage?: (message: { data: string }) => void; onclose?: () => void;
    constructor(readonly url: URL) { FakeSocket.all.push(this); }
    send(text: string) { this.sent.push(text); }
    close() { this.onclose?.(); }
  }
  afterEach(() => { vi.useRealTimers(); FakeSocket.all = []; });
  it("drops late events, reconnects after a break and stays closed when closed", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeSocket);
    const seen: number[] = [], links: string[] = [];
    const channel = api(() => reply(200, {})).services.guidance.connect("s1", { event: (event) => seen.push(event.sequence), connection: (state) => links.push(state) });
    const [first] = FakeSocket.all, push = (socket: FakeSocket, sequence: number, sessionId = "s1") => socket.onmessage!({ data: JSON.stringify({ sessionId, sequence } as GuidanceEvent) });
    expect(String(first!.url)).toBe("wss://api.example/product/capture-sessions/s1/guidance");
    first!.onopen!();
    push(first!, 1); push(first!, 3); push(first!, 2); push(first!, 4, "other");
    channel.send({ type: "shutter" });
    expect(first!.sent).toEqual(['{"type":"shutter"}']);
    first!.onclose!();
    await vi.advanceTimersByTimeAsync(600);
    expect(FakeSocket.all.length).toBe(2);
    FakeSocket.all[1]!.onopen!();
    push(FakeSocket.all[1]!, 5);
    channel.close();
    vi.advanceTimersByTime(20_000);
    expect(FakeSocket.all.length).toBe(2);
    expect(seen).toEqual([1, 3, 5]);
    expect(links).toEqual(["connecting", "live", "interrupted", "live", "closed"]);
  });
  it("asks over plain requests when the server answers but its socket never opens, as Safari on an iPhone may do", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeSocket);
    const asked: string[] = [], seen: number[] = [], links: string[] = [], waiting: ((response: Response) => void)[] = [];
    const channel = createHttpServices("https://api.example/product/", (async (url: string) => {
      const path = url.split("/capture-sessions/")[1]!;
      if (!path.includes("guidance")) return reply(200, { status: "active" });
      asked.push(path);
      return new Promise<Response>((done) => waiting.push(done));
    }) as typeof fetch).guidance.connect("s1", { event: (event) => seen.push(event.sequence), connection: (state) => links.push(state) });
    FakeSocket.all[0]!.onclose!();
    await vi.advanceTimersByTimeAsync(600);
    expect(FakeSocket.all.length).toBe(1);
    expect(asked).toEqual(["s1/guidance"]);
    waiting[0]!(await reply(200, { mark: "a b", event: { sessionId: "s1", sequence: 4 } }));
    await vi.advanceTimersByTimeAsync(0);
    expect(asked[1]).toBe("s1/guidance?after=a%20b");
    waiting[1]!(new Response(null, { status: 204 })); // At once, so the next question waits a little.
    await vi.advanceTimersByTimeAsync(900);
    expect(asked.length).toBe(2);
    await vi.advanceTimersByTimeAsync(200);
    waiting[2]!(await reply(200, { mark: "c", event: { sessionId: "s1", sequence: 3 } })); // Late.
    await vi.advanceTimersByTimeAsync(0);
    waiting[3]!(await reply(503));
    await vi.advanceTimersByTimeAsync(600);
    waiting[4]!(await reply(200, { mark: "d", event: { sessionId: "s1", sequence: 5 } }));
    await vi.advanceTimersByTimeAsync(0);
    channel.close();
    waiting[5]!(await reply(200, { mark: "e", event: { sessionId: "s1", sequence: 6 } }));
    await vi.advanceTimersByTimeAsync(20_000);
    expect(seen).toEqual([4, 5]);
    expect(asked.length).toBe(6);
    expect(links).toEqual(["connecting", "interrupted", "live", "interrupted", "live", "closed"]);
  });
  it.each([[() => reply(404), "gone"], [() => reply(200, { status: "cancelled" }), "cancelled"]])("stops asking when the capture is %s", async (response) => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeSocket);
    const links: string[] = [];
    api(response).services.guidance.connect("s1", { event: () => {}, connection: (state) => links.push(state) });
    FakeSocket.all[0]!.onclose!();
    await vi.advanceTimersByTimeAsync(30_000);
    expect(FakeSocket.all.length).toBe(1);
    expect(links).toEqual(["connecting", "interrupted", "closed"]);
  });
  it("goes on trying while the server is unreachable, and at once when the network returns", async () => {
    vi.useFakeTimers();
    vi.stubGlobal("WebSocket", FakeSocket);
    let up = false;
    const channel = api(() => (up ? reply(200, { status: "active" }) : Promise.reject(new TypeError("offline")))).services.guidance.connect("s1", { event: () => {}, connection: () => {} });
    window.dispatchEvent(new Event("offline"));
    await vi.advanceTimersByTimeAsync(3_000);
    expect(FakeSocket.all.length).toBe(1);
    up = true;
    window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(FakeSocket.all.length).toBe(2);
    channel.close();
  });
});
