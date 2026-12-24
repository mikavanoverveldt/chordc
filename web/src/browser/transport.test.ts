import { describe, expect, it, vi } from "vitest";
import { createTransport, type FromWorker, type ToWorker, type WorkerLike } from "./transport";

class FakeWorker implements WorkerLike {
  sent: ToWorker[] = [];
  terminated = false;
  onmessage: WorkerLike["onmessage"] = null;
  onerror: WorkerLike["onerror"] = null;
  onmessageerror: WorkerLike["onmessageerror"] = null;
  postMessage(message: ToWorker) {
    this.sent.push(message);
  }
  terminate() {
    this.terminated = true;
  }
  say(data: FromWorker) {
    this.onmessage?.({ data });
  }
  requests() {
    return this.sent.filter((m) => m.type === "request");
  }
  /** Answer the latest request. */
  reply(body: unknown = {}, status = 200) {
    this.say({
      type: "response",
      id: this.requests().at(-1)!.id,
      status,
      headers: { "Content-Type": "application/json" },
      bytes: new TextEncoder().encode(JSON.stringify(body)),
    });
  }
}

function setup(ready = true) {
  const compute = new FakeWorker();
  const library = new FakeWorker();
  const transport = createTransport({
    workers: { compute, library },
    base: "http://host/py/",
    configs: { compute: "c", library: "l" },
  });
  if (ready) {
    compute.say({ type: "ready" });
    library.say({ type: "ready" });
  }
  return { compute, library, transport };
}

const urls = (worker: FakeWorker) => worker.requests().map((m) => m.url);

describe("createTransport", () => {
  it("starts both workers and routes each call to one", async () => {
    const { compute, library, transport } = setup();
    await transport.ready;
    expect(compute.sent[0]).toEqual({ type: "start", base: "http://host/py/", config: "c" });
    expect(library.sent[0]).toEqual({ type: "start", base: "http://host/py/", config: "l" });
    void transport.send("/api/compile", { method: "POST", body: "{}" });
    void transport.send("/api/file?path=a.txt", { method: "GET" });
    expect(urls(compute)).toEqual(["/api/compile"]);
    expect(urls(library)).toEqual(["/api/file?path=a.txt"]);
  });

  it("holds requests until ready and sends one at a time, in order", async () => {
    const { library, transport } = setup(false);
    const first = transport.send("/api/tree", {});
    const second = transport.send("/api/library", {});
    expect(urls(library)).toEqual([]);
    library.say({ type: "ready" });
    expect(urls(library)).toEqual(["/api/tree"]);
    library.reply({ n: 1 });
    expect(urls(library)).toEqual(["/api/tree", "/api/library"]);
    library.reply({ error: "no" }, 404);
    expect(await (await first).json()).toEqual({ n: 1 });
    expect((await second).status).toBe(404);
  });

  it("never sends a request aborted while queued", async () => {
    const { library, transport } = setup();
    void transport.send("/api/tree", {});
    const controller = new AbortController();
    const queued = transport.send("/api/library", { signal: controller.signal });
    controller.abort();
    await expect(queued).rejects.toMatchObject({ name: "AbortError" });
    library.reply();
    expect(urls(library)).toEqual(["/api/tree"]);
  });

  it("rejects an in-flight abort at once and ignores the late reply", async () => {
    const { compute, transport } = setup();
    const controller = new AbortController();
    const running = transport.send("/api/tokens", { method: "POST", signal: controller.signal });
    const next = transport.send("/api/compile", { method: "POST" });
    controller.abort();
    await expect(running).rejects.toMatchObject({ name: "AbortError" });
    expect(urls(compute)).toEqual(["/api/tokens"]);
    compute.reply({ stale: true });
    compute.reply({ fresh: true });
    expect(await (await next).json()).toEqual({ fresh: true });
  });

  it("reports unsaved writes until the library says it is idle", async () => {
    const { library, transport } = setup();
    void transport.send("/api/compile", { method: "POST" });
    void transport.send("/api/tree", {});
    expect(transport.unsaved()).toBe(false);
    library.reply();
    const controller = new AbortController();
    const write = transport.send("/api/file", { method: "POST", signal: controller.signal });
    controller.abort();
    await expect(write).rejects.toMatchObject({ name: "AbortError" });
    expect(transport.unsaved()).toBe(true);
    library.reply();
    expect(transport.unsaved()).toBe(true);
    library.say({ type: "idle" });
    expect(transport.unsaved()).toBe(false);
  });

  it("rejects pending and later requests when a worker dies, sparing the other", async () => {
    const { compute, library, transport } = setup();
    const running = transport.send("/api/compile", { method: "POST" });
    const queued = transport.send("/api/tokens", { method: "POST" });
    const results = Promise.allSettled([running, queued]);
    compute.onerror?.({ message: "out of memory" });
    for (const result of await results) {
      expect(result).toMatchObject({ status: "rejected" });
      expect(String((result as PromiseRejectedResult).reason)).toContain("out of memory");
    }
    expect(compute.terminated).toBe(true);
    await expect(transport.send("/api/export", {})).rejects.toThrow("Reload the page");
    void transport.send("/api/tree", {});
    expect(urls(library)).toEqual(["/api/tree"]);
  });

  it("fails ready and waiting requests when a worker cannot start", async () => {
    const { library, transport } = setup(false);
    const request = transport.send("/api/tree", {});
    library.say({ type: "error", message: "no storage" });
    await expect(transport.ready).rejects.toThrow("could not start: no storage");
    await expect(request).rejects.toThrow("no storage");
  });

  it("gives up on a worker that stays silent while starting", async () => {
    vi.useFakeTimers();
    try {
      const { transport } = setup(false);
      const failed = expect(transport.ready).rejects.toThrow("did not respond");
      await vi.advanceTimersByTimeAsync(5 * 60_000);
      await failed;
    } finally {
      vi.useRealTimers();
    }
  });
});
