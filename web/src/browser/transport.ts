/**
 * Stands in for `fetch`: each /api call is a message to one of two Python
 * workers. A worker gets one request at a time; the rest wait here, so an
 * aborted one is never sent.
 */

/** The beta site shares its origin with the real one, so it stores its charts apart. */
export const BETA = import.meta.env.VITE_BETA === "1";
export const DATA = BETA ? "/data-beta" : "/data";

export type Role = "compute" | "library";

export type ToWorker =
  | { type: "start"; base: string; config: string }
  | { type: "request"; id: number; method: string; url: string; body: string };

export type FromWorker =
  | { type: "progress"; text: string }
  /** Charts downloaded so far, during a request. */
  | { type: "loading"; done: number; total: number }
  | { type: "ready" }
  | { type: "error"; message: string }
  /** Background work and storing are done. */
  | { type: "idle" }
  | {
      type: "response";
      id: number;
      status: number;
      headers: Record<string, string>;
      bytes: Uint8Array<ArrayBuffer>;
    };

export type WorkerLike = {
  postMessage(message: ToWorker): void;
  terminate(): void;
  onmessage: ((event: { data: FromWorker }) => void) | null;
  onerror: ((event: { message?: string }) => void) | null;
  onmessageerror: ((event: unknown) => void) | null;
};

const COMPUTE = new Set([
  "/api/compile",
  "/api/tokens",
  "/api/transpose",
  "/api/chord-card",
  "/api/effective-options",
  "/api/export",
  "/api/vocabulary",
]);

/** Silence this long while starting means it never will. */
const START_TIMEOUT_MS = 5 * 60_000;

type Job = {
  message: Extract<ToWorker, { type: "request" }>;
  resolve: (response: Response) => void;
  reject: (error: Error) => void;
  done: () => void;
};

export function createTransport(options: {
  workers: Record<Role, WorkerLike>;
  base: string;
  configs: Record<Role, string>;
  onProgress?: (role: Role, text: string) => void;
  onLoading?: (done: number, total: number) => void;
}) {
  let nextId = 1;
  /** The library has written something it may still be storing. */
  let storing = false;

  const lane = (role: Role) => {
    const worker = options.workers[role];
    const queue: Job[] = [];
    let current: Job | null = null;
    let ready = false;
    let dead: Error | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let started!: () => void;
    let failed!: (error: Error) => void;
    const start = new Promise<void>((resolve, reject) => {
      started = resolve;
      failed = reject;
    });

    const pump = () => {
      if (!ready || dead || current) return;
      current = queue.shift() ?? null;
      if (current) worker.postMessage(current.message);
    };

    const die = (reason: string) => {
      if (dead) return;
      dead = new Error(
        (ready ? "chordc stopped working" : "chordc could not start") +
          `: ${reason}. Reload the page.`,
      );
      clearTimeout(timer);
      worker.terminate();
      failed(dead);
      for (const job of [current, ...queue.splice(0)]) {
        job?.done();
        job?.reject(dead);
      }
      current = null;
      if (role === "library") storing = false;
    };

    const watch = () => {
      clearTimeout(timer);
      timer = setTimeout(() => die("it did not respond"), START_TIMEOUT_MS);
    };

    worker.onmessage = ({ data }) => {
      if (dead) return;
      if (data.type === "progress") {
        watch();
        options.onProgress?.(role, data.text);
      } else if (data.type === "loading") {
        options.onLoading?.(data.done, data.total);
      } else if (data.type === "ready") {
        clearTimeout(timer);
        ready = true;
        started();
        pump();
      } else if (data.type === "error") {
        die(data.message);
      } else if (data.type === "idle") {
        storing = false;
      } else if (current && data.id === current.message.id) {
        const job = current;
        current = null;
        if (role === "library" && job.message.method !== "GET") storing = true;
        job.done();
        const empty = data.status === 204 || data.status === 304;
        // Does nothing if the request was aborted meanwhile.
        job.resolve(
          new Response(empty ? null : data.bytes, { status: data.status, headers: data.headers }),
        );
        pump();
      }
    };
    worker.onerror = (event) => die(event.message || "a background process failed");
    worker.onmessageerror = () => die("a background process sent an unreadable message");

    watch();
    worker.postMessage({ type: "start", base: options.base, config: options.configs[role] });

    const send = (url: string, init: RequestInit) =>
      new Promise<Response>((resolve, reject) => {
        const signal = init.signal;
        const aborted = () => new DOMException("The request was aborted.", "AbortError");
        if (signal?.aborted) return reject(aborted());
        if (dead) return reject(dead);
        const onAbort = () => {
          const index = queue.indexOf(job);
          if (index >= 0) queue.splice(index, 1);
          reject(aborted());
        };
        const job: Job = {
          message: {
            type: "request",
            id: nextId++,
            method: init.method || "GET",
            url,
            body: typeof init.body === "string" ? init.body : "",
          },
          resolve,
          reject,
          done: () => signal?.removeEventListener("abort", onAbort),
        };
        signal?.addEventListener("abort", onAbort, { once: true });
        queue.push(job);
        pump();
      });

    /** True while a write is queued or running, aborted or not. */
    const writing = () =>
      [current, ...queue].some((job) => job && job.message.method !== "GET");

    return { send, start, writing };
  };

  const lanes = { compute: lane("compute"), library: lane("library") };

  return {
    send: (path: string, init: RequestInit = {}) =>
      lanes[COMPUTE.has(path.split("?")[0]) ? "compute" : "library"].send(path, init),
    /** Resolves when both workers can answer; rejects if either cannot start. */
    ready: Promise.all([lanes.compute.start, lanes.library.start]).then(() => undefined),
    /** True when leaving the page now could lose a write. */
    unsaved: () => storing || lanes.library.writing(),
  };
}
