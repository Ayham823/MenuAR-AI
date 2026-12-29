import { afterEach, describe, expect, it, vi } from "../../../frontend/product/testing/unit";
import { createHttpServices } from "../../../frontend/product/src/services/http";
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
  it("sends pictures as a form", async () => {
    const { services, calls } = api(() => reply(201, {}));
    await services.dishes.addImage("d1", { blob: new Blob(["x"]), alt: "Soup" });
    expect((calls[0]!.body as FormData).get("alt")).toBe("Soup");
  });
  it.each([[404, "not_found"], [409, "conflict"], [401, "unauthorized"], [403, "unauthorized"], [413, "too_large"], [422, "invalid"], [500, "unavailable"]])("turns HTTP %i into %s and keeps the request id", async (status, code) => {
    const { services } = api(() => reply(status, { error: { code: "x", request_id: "r-1" } }));
    await expect(services.dishes.list()).rejects.toMatchObject({ code, requestId: "r-1" });
  });
  it("reports an unreachable server and a page that is not JSON", async () => {
    await expect(api(() => Promise.reject(new TypeError("offline"))).services.dishes.list()).rejects.toMatchObject({ code: "unavailable" });
    await expect(api(() => new Response("<html>", { status: 502 })).services.dishes.list()).rejects.toMatchObject({ code: "unavailable" });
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
  it("drops late events, reconnects after a break and stays closed when closed", () => {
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
    vi.advanceTimersByTime(600);
    expect(FakeSocket.all.length).toBe(2);
    FakeSocket.all[1]!.onopen!();
    push(FakeSocket.all[1]!, 5);
    channel.close();
    vi.advanceTimersByTime(20_000);
    expect(FakeSocket.all.length).toBe(2);
    expect(seen).toEqual([1, 3, 5]);
    expect(links).toEqual(["connecting", "live", "interrupted", "live", "closed"]);
  });
});
