/** The service worker with fake caches, and when the page may offer and apply an update. */
import source from "../../public-browser/sw.js?raw";
import { pendingUpdate, setPendingUpdate } from "../lib/update";
import { installOffline, reloadNewest } from "./offline";
import { readyToReload } from "./google";

vi.mock("./google", () => ({ readyToReload: vi.fn() }));

const ORIGIN = "https://example.test/chordc/";

function serviceWorker() {
  const handlers: Record<string, (event: never) => void> = {};
  const stores = new Map<string, Map<string, string>>([
    ["chordc-site-old", new Map()],
    ["chordc-beta-old", new Map()],
    ["another-app", new Map()],
  ]);
  const caches = {
    keys: async () => [...stores.keys()],
    delete: async (name: string) => stores.delete(name),
    open: async (name: string) => {
      const store = stores.get(name) ?? stores.set(name, new Map()).get(name)!;
      return {
        addAll: async (requests: { url: string }[]) =>
          requests.forEach(({ url }) => store.set(url, `copy of ${url}`)),
        match: async (url: string) => store.get(url),
      };
    },
  };
  const self = {
    location: { href: `${ORIGIN}sw.js` },
    addEventListener: (type: string, handler: never) => (handlers[type] = handler),
    skipWaiting: vi.fn(),
    clients: { claim: async () => undefined },
  };
  const Request = class {
    constructor(public url: string) {}
  };
  new Function("self", "caches", "Request", "PREFIX", "VERSION", "FILES", source)(
    self, caches, Request, "chordc-site-", "new", ["./", "assets/app-1.js"],
  );
  const run = async (type: string) => {
    let work: Promise<unknown> = Promise.resolve();
    handlers[type]({ waitUntil: (promise: Promise<unknown>) => (work = promise) } as never);
    await work;
  };
  const get = (url: string, method = "GET") => {
    let answer: Promise<unknown> | undefined;
    handlers.fetch({
      request: { url, method },
      respondWith: (promise: Promise<unknown>) => (answer = promise),
    } as never);
    return answer;
  };
  return { self, stores, run, get, message: (data: string) => handlers.message({ data } as never) };
}

describe("the service worker", () => {
  it("serves the site's own files from its copy and nothing else", async () => {
    const worker = serviceWorker();
    await worker.run("install");
    expect(await worker.get(ORIGIN)).toBe(`copy of ${ORIGIN}`);
    expect(await worker.get(`${ORIGIN}?from=home#/editor`)).toBe(`copy of ${ORIGIN}`);
    expect(await worker.get(`${ORIGIN}assets/app-1.js`)).toBe(`copy of ${ORIGIN}assets/app-1.js`);
    expect(worker.get("https://www.googleapis.com/drive/v3/files")).toBeUndefined();
    expect(worker.get("https://example.test/other/")).toBeUndefined();
    expect(worker.get(ORIGIN, "POST")).toBeUndefined();
  });

  it("drops only its own older copies, and takes over only when told", async () => {
    const worker = serviceWorker();
    await worker.run("install");
    await worker.run("activate");
    expect([...worker.stores.keys()]).toEqual(["chordc-beta-old", "another-app", "chordc-site-new"]);
    expect(worker.self.skipWaiting).not.toHaveBeenCalled();
    worker.message("skipWaiting");
    expect(worker.self.skipWaiting).toHaveBeenCalled();
  });
});

describe("the update prompt", () => {
  const waiting = { postMessage: vi.fn() };
  const install = async (controller: object | null) => {
    const registration = { waiting, installing: null, addEventListener: () => undefined };
    vi.stubGlobal("navigator", {
      serviceWorker: {
        controller,
        register: async () => registration,
        getRegistration: async () => registration,
        addEventListener: () => undefined,
      },
    });
    await installOffline();
  };
  afterEach(() => {
    vi.unstubAllGlobals();
    setPendingUpdate(null);
    waiting.postMessage.mockClear();
  });

  it("is not shown on the first install", async () => {
    await install(null);
    expect(pendingUpdate()).toBeNull();
  });

  it("switches versions only once unsaved work is safe or given up", async () => {
    await install({});
    vi.mocked(readyToReload).mockResolvedValueOnce(false);
    await expect(pendingUpdate()!()).resolves.toBe(false); // the spinner stops
    expect(document.body.inert).toBe(false);
    expect(waiting.postMessage).not.toHaveBeenCalled();
    expect(pendingUpdate()).not.toBeNull(); // still offered

    vi.mocked(readyToReload).mockResolvedValueOnce(true);
    pendingUpdate()!();
    await vi.waitFor(() => expect(waiting.postMessage).toHaveBeenCalledWith("skipWaiting"));
    document.body.inert = false;
  });

  it("starts a waiting version from the error screen too", async () => {
    await install({});
    await reloadNewest();
    expect(waiting.postMessage).toHaveBeenCalledWith("skipWaiting");
  });
});
