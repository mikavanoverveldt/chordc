/** Entry of the browser build: start Python in two workers, then the editor. */
import "../styles/base.css";
import "../styles/loading.css";
import { LIBRARY_PROGRESS_EVENT, setTransport } from "../api/client";
import { googleConfigured, installGoogle, storedSession } from "./google";
import { installOffline, reloadNewest } from "./offline";
import { BETA, createTransport, DATA, type Role, type WorkerLike } from "./transport";

const root = document.getElementById("root")!;

function element(tag: string, className = "", text = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function showLoading(text: string) {
  const status = element("p", "muted", text);
  status.setAttribute("role", "status");
  const content = element("div", "loading-content");
  content.append(element("span", "wordmark", BETA ? "chordc beta" : "chordc"), status);
  const screen = element("main", "loading-screen");
  screen.append(content);
  root.replaceChildren(screen);
  return status;
}

function showError(title: string, detail: string, action: string, onClick: () => void) {
  const button = element("button", "button primary", action);
  button.addEventListener("click", onClick);
  const body = element("div", "fatal-body");
  body.setAttribute("role", "alert");
  body.append(element("h1", "", title), element("p", "", detail), button);
  const screen = element("main", "fatal-screen");
  screen.append(body);
  root.replaceChildren(screen);
}

/** Held until the page closes: two tabs would overwrite each other's charts. */
const lockLibrary = () =>
  new Promise<boolean>((resolve, reject) => {
    navigator.locks
      .request(BETA ? "chordc-library-beta" : "chordc-library", { ifAvailable: true }, (lock) => {
        resolve(lock !== null);
        return lock ? new Promise<never>(() => undefined) : undefined;
      })
      .catch(reject);
  });

const spawn = () =>
  new Worker(new URL("./worker.ts", import.meta.url), { type: "module" }) as unknown as WorkerLike;

async function boot() {
  const status = showLoading("Starting…");
  if (!(await lockLibrary())) {
    showError(
      "chordc is already open in another tab",
      "Close the other tab, then try again.",
      "Try again",
      () => void run(),
    );
    return;
  }
  void navigator.storage?.persist?.().catch(() => undefined);

  const config = (role: Role) =>
    JSON.stringify({
      role,
      storage: localStorage.getItem("chordc.storage") === "drive" ? "drive" : "local",
      folder: `${DATA}/library`,
      appData: `${DATA}/app`,
      googleConfigured,
      session: role === "library" ? storedSession() : null,
    });
  const transport = createTransport({
    workers: { compute: spawn(), library: spawn() },
    base: new URL("py/", document.baseURI).href,
    configs: { compute: config("compute"), library: config("library") },
    onProgress: (role, text) => {
      if (role === "library") status.textContent = text;
    },
    onLoading: (done, total) => {
      const text = `Loading ${done} of ${total} charts…`;
      window.dispatchEvent(new CustomEvent(LIBRARY_PROGRESS_EVENT, { detail: text }));
    },
  });
  window.addEventListener("beforeunload", (event) => {
    if (!transport.unsaved()) return;
    event.preventDefault();
    event.returnValue = "";
  });

  await transport.ready;
  setTransport(transport.send);
  installGoogle();
  await import("../main");
  // Last, so that its copy of the site comes mostly from the HTTP cache.
  void installOffline().catch((error) => console.warn(error));
}

async function run() {
  try {
    await boot();
  } catch (error) {
    console.error(error);
    showError(
      "The editor did not load",
      error instanceof Error ? error.message : String(error),
      "Reload",
      // A fixed version may be waiting.
      () => void reloadNewest(),
    );
  }
}

void run();
