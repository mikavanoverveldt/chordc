/**
 * One Python interpreter in a Web Worker. The "library" role also owns the
 * charts: they live in memory and are copied to IndexedDB after every write.
 */
import type { PyodideInterface } from "pyodide";
import { download } from "./download";
import { DATA, type FromWorker, type Role, type ToWorker } from "./transport";

type Browser = {
  start(config: string): void;
  handle(method: string, url: string, body: string): PyResult;
  downloads(): string;
  keep(bytes: Uint8Array): void;
  idle(): boolean;
};
type PyResult = {
  toJs(options: object): [number, Record<string, string>, Uint8Array];
  destroy(): void;
};

const scope = self as unknown as {
  onmessage: (event: MessageEvent<ToWorker>) => void;
  postMessage(message: FromWorker, transfer?: Transferable[]): void;
};

const NOT_STORED =
  "Your change could not be saved in this browser. Its storage may be full, or blocked " +
  "(private windows often block it). Copy your work somewhere safe before closing this page.";

let py: PyodideInterface;
let browser: Browser;
let role: Role;
let waiting = 0;
let idleTimer: ReturnType<typeof setTimeout> | undefined;
/** Everything that touches Python or storage runs one after another on this. */
let tail: Promise<void> = Promise.resolve();

const describe = (error: unknown) => (error instanceof Error ? error.message : String(error));
const fatal = (error: unknown) => {
  console.error(error);
  scope.postMessage({ type: "error", message: describe(error).trim().split("\n").pop()! });
};
const progress = (text: string) => scope.postMessage({ type: "progress", text });

function enqueue(task: () => Promise<void>) {
  tail = tail.then(task).catch(fatal);
}

/** The timeout is for an aborted IndexedDB transaction that reports no error. */
const syncfs = (populate: boolean) =>
  new Promise<void>((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("storage did not respond")), 60_000);
    py.FS.syncfs(populate, (error: unknown) => {
      clearTimeout(timer);
      if (error) reject(error);
      else resolve();
    });
  });

async function fetchOk(url: URL): Promise<Response> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`could not download ${url.pathname} (${response.status})`);
  return response;
}

async function start(base: string, config: string) {
  const settings = JSON.parse(config) as { role: Role };
  role = settings.role;

  progress("Downloading Python…");
  const manifest = (await (await fetchOk(new URL("manifest.json", base))).json()) as {
    pyodide: string;
    packages: string[];
    chordc: string;
  };
  const indexURL = new URL(manifest.pyodide, base).href;
  const { loadPyodide } = (await import(
    /* @vite-ignore */ indexURL + "pyodide.mjs"
  )) as typeof import("pyodide");
  py = await loadPyodide({ indexURL });

  progress("Installing packages…");
  const failures: string[] = [];
  await py.loadPackage(
    manifest.packages.map((name) => new URL(name, base).href),
    { messageCallback: () => undefined, errorCallback: (text) => failures.push(text) },
  );
  if (failures.length) throw new Error(failures.join(" "));

  progress("Unpacking chordc…");
  const archive = await (await fetchOk(new URL(manifest.chordc, base))).arrayBuffer();
  const site = py.runPython("import site; site.getsitepackages()[0]") as string;
  py.unpackArchive(archive, "zip", { extractDir: site });

  if (role === "library") {
    progress("Opening your charts…");
    py.FS.mkdirTree(DATA);
    py.FS.mount(py.FS.filesystems.IDBFS, {}, DATA);
    // Python must not see the folder before the stored charts are in it.
    await syncfs(true).catch((error) => {
      throw new Error(
        `this browser's storage cannot be opened (private windows often block it): ${describe(error)}`,
      );
    });
  }

  progress("Starting the editor…");
  py.runPython("import importlib; importlib.invalidate_caches()");
  browser = py.pyimport("chordc.web.browser") as unknown as Browser;
  browser.start(config);
  scope.postMessage({ type: "ready" });
  scheduleIdle();
}

async function answer({ id, method, url, body }: Extract<ToWorker, { type: "request" }>) {
  // Python here fetches one file at a time, so the missing charts come in first.
  // What fails here is left for it, with its own errors and back-off.
  if (role === "library" && url === "/api/library") {
    const wanted = browser.downloads();
    if (wanted) {
      const { token, urls } = JSON.parse(wanted) as { token: string; urls: string[] };
      await download(urls, token, browser.keep, (done, total) =>
        scope.postMessage({ type: "loading", done, total }),
      );
    }
  }

  const result = browser.handle(method, url, body);
  let [status, headers, bytes] = result.toJs({
    create_pyproxies: false,
    dict_converter: Object.fromEntries,
  });
  result.destroy();

  // "Saved" must mean stored. GETs only touch cached files; those can wait.
  if (role === "library" && method !== "GET") {
    try {
      await syncfs(false);
    } catch (error) {
      console.error(error);
      if (status < 400) {
        status = 507;
        headers = { "Content-Type": "application/json" };
        bytes = new TextEncoder().encode(JSON.stringify({ ok: false, error: NOT_STORED }));
      }
    }
  }

  const copy = new Uint8Array(bytes); // its own buffer, safe to hand over
  scope.postMessage({ type: "response", id, status, headers, bytes: copy }, [copy.buffer]);
}

/** Background jobs, one at a time, only while no request is waiting. */
function scheduleIdle(delay = 50) {
  if (role !== "library") return;
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => {
    enqueue(async () => {
      if (waiting) return; // the request schedules this again
      let more = false;
      try {
        more = browser.idle();
        await syncfs(false);
      } catch (error) {
        console.error(error);
      }
      if (waiting) return;
      if (more) scheduleIdle(0);
      else scope.postMessage({ type: "idle" });
    });
  }, delay);
}

scope.onmessage = ({ data }) => {
  if (data.type === "start") {
    enqueue(() => start(data.base, data.config));
    return;
  }
  waiting += 1;
  clearTimeout(idleTimer);
  enqueue(async () => {
    await answer(data);
    waiting -= 1;
    scheduleIdle();
  });
};
