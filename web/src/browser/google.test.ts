/** The browser build's Google sign-in, picker and storage switch, with fake Google globals. */
import { DRIVE_SIGNIN_EVENT } from "../api/client";

type Module = typeof import("./google");
type TokenConfig = {
  scope: string;
  callback: (response: object) => void;
  error_callback: (error: { type: string }) => void;
};

let google: Module;
/** Every Drive request and popup, in order. */
let log: string[];
let bodies: Record<string, unknown>;
let clients: TokenConfig[];
let overrides: unknown[];
let pickerCallback: (data: object) => void;
let builder: Record<string, unknown[]>;

function fakeGoogle() {
  const chain = new Proxy({} as Record<string, (...args: unknown[]) => unknown>, {
    get: (_, name: string) => (...args: unknown[]) => {
      if (name === "build") return { setVisible: () => undefined };
      if (name === "setCallback") pickerCallback = args[0] as typeof pickerCallback;
      builder[name] = args;
      return chain;
    },
  });
  window.google = {
    accounts: {
      oauth2: {
        initTokenClient: (config: TokenConfig) => {
          clients.push(config);
          return {
            requestAccessToken: (override: unknown) => {
              log.push("popup");
              overrides.push(override);
            },
          };
        },
      },
    },
    picker: {
      PickerBuilder: function () { return chain; },
      DocsView: function () { return chain; },
      ViewId: { DOCS: "all" },
      DocsViewMode: { LIST: "list" },
      Feature: { MULTISELECT_ENABLED: "multi" },
      Action: { PICKED: "picked", CANCEL: "cancel" },
    },
  } as never;
}

const tick = () => new Promise((resolve) => setTimeout(resolve));
const grant = async (token = "tok", expires_in = 3600) => {
  clients[clients.length - 1].callback({ access_token: token, expires_in, scope: "drive.file" });
  await tick();
};

beforeEach(async () => {
  vi.resetModules();
  vi.stubEnv("VITE_GOOGLE_CLIENT_ID", "client");
  vi.stubEnv("VITE_GOOGLE_API_KEY", "key");
  vi.stubEnv("VITE_GOOGLE_APP_ID", "123");
  localStorage.clear();
  sessionStorage.clear();
  log = [];
  bodies = {};
  clients = [];
  overrides = [];
  builder = {};
  const client = await import("../api/client");
  vi.spyOn(client.api, "request").mockImplementation(async (path, options) => {
    log.push(path);
    bodies[path] = options?.body;
    return { ok: true, email: "me@example.com" } as never;
  });
  google = await import("./google");
});

afterEach(async () => {
  vi.useRealTimers();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
  delete window.google;
  delete window.gapi;
  document.head.innerHTML = "";
  (await import("../lib/host")).setBrowserHost(undefined);
});

async function host() {
  google.installGoogle();
  const module = await import("../lib/host");
  return module.browserHost!;
}

it("opens the popup within the click and hands the token to the worker", async () => {
  fakeGoogle();
  const done = (await host()).connect(false);
  expect(log).toContain("popup"); // no await before it
  expect(clients[0].scope).toBe("https://www.googleapis.com/auth/drive.file");
  await grant();
  await done;
  expect(log.filter((entry) => entry !== "popup")).toEqual([
    "/api/drive/connect", "/api/drive/token", "/api/drive/status",
  ]);
  expect(bodies["/api/drive/token"]).toEqual({ access_token: "tok", expires_in: 3600, scope: "drive.file" });
  expect(google.storedSession()?.access_token).toBe("tok");
  expect(localStorage.getItem("chordc.googleToken")).toBeNull();
  expect(google.keepSignedIn()).toBe(false);
});

it("keeps the sign-in across browser restarts when asked", async () => {
  fakeGoogle();
  const browser = await host();
  browser.setKeepSignedIn(true);
  expect(google.keepSignedIn()).toBe(true);
  expect(localStorage.getItem("chordc.googleKeepSignedIn")).toBe("1");
  const signIn = browser.connect(false);
  await grant();
  await signIn;
  expect(sessionStorage.getItem("chordc.googleToken")).toBeNull();
  expect(JSON.parse(localStorage.getItem("chordc.googleToken")!)).toMatchObject({
    access_token: "tok",
  });
  // A new tab or a browser restart has no sessionStorage.
  sessionStorage.clear();
  expect(google.storedSession()?.access_token).toBe("tok");
});

it("moves the sign-in between storages when toggled", async () => {
  fakeGoogle();
  const browser = await host();
  const signIn = browser.connect(false);
  await grant();
  await signIn;
  expect(sessionStorage.getItem("chordc.googleToken")).not.toBeNull();

  browser.setKeepSignedIn(true);
  expect(sessionStorage.getItem("chordc.googleToken")).toBeNull();
  expect(localStorage.getItem("chordc.googleToken")).not.toBeNull();
  expect(google.keepSignedIn()).toBe(true);
  expect(google.storedSession()?.access_token).toBe("tok");

  browser.setKeepSignedIn(false);
  expect(localStorage.getItem("chordc.googleToken")).toBeNull();
  expect(sessionStorage.getItem("chordc.googleToken")).not.toBeNull();
  sessionStorage.clear();
  expect(google.storedSession()).toBeNull();
});

it("cancels when the popup is closed, and fails when it is blocked", async () => {
  fakeGoogle();
  const browser = await host();
  const closed = browser.connect(false).catch((error: Error) => error);
  clients[0].error_callback({ type: "popup_closed" });
  expect((await closed)?.constructor.name).toBe("SignInCancelled");
  expect(log).toContain("/api/drive/cancel");

  const blockedPopup = browser.connect(false);
  clients[1].error_callback({ type: "popup_failed_to_open" });
  await expect(blockedPopup).rejects.toThrow("Allow pop-ups");
  expect(log).toContain("/api/drive/fail");
});

it("ignores a popup answered after cancel", async () => {
  fakeGoogle();
  const browser = await host();
  const done = browser.connect(false).catch((error: Error) => error);
  browser.cancel();
  await grant();
  expect((await done)?.constructor.name).toBe("SignInCancelled");
  expect(log).not.toContain("/api/drive/token");
  expect(google.storedSession()).toBeNull();
});

it("says so when Google's scripts are blocked, and tries to load them again", async () => {
  const browser = await host();
  const scripts = () => Array.from(document.head.querySelectorAll("script"));
  expect(scripts()).toHaveLength(2);
  scripts().forEach((script) => script.onerror?.(new Event("error")));
  await tick();
  await expect(browser.connect(false)).rejects.toThrow("could not be loaded");
  expect(log).toContain("/api/drive/fail");
  expect(scripts()).toHaveLength(2);
});

it("picks with the valid token, and asks again once it has expired or was refused", async () => {
  fakeGoogle();
  const browser = await host();
  vi.useFakeTimers({ toFake: ["Date"] });
  const signIn = browser.connect(false);
  await grant();
  await signIn;

  log = [];
  const picking = browser.connect(true);
  await tick();
  expect(log).not.toContain("popup");
  expect(builder.setAppId).toEqual(["123"]);
  expect(builder.setDeveloperKey).toEqual(["key"]);
  expect(builder.setOAuthToken).toEqual(["tok"]);
  pickerCallback({ action: "loaded" });
  pickerCallback({ action: "picked", docs: [{ id: "f1" }, { id: "f2" }] });
  await picking;
  expect(bodies["/api/drive/picked"]).toEqual({ ids: ["f1", "f2"] });

  vi.setSystemTime(Date.now() + 3600_000);
  expect(google.storedSession()).toBeNull();
  const renewed = browser.connect(true);
  expect(log).toContain("popup");
  expect(overrides.at(-1)).toEqual({ login_hint: "me@example.com", prompt: "" });
  await grant("new");
  pickerCallback({ action: "cancel" });
  await expect(renewed).rejects.toBeInstanceOf((await import("../lib/host")).SignInCancelled);
  expect(log.at(-1)).toBe("/api/drive/cancel");

  window.dispatchEvent(new Event(DRIVE_SIGNIN_EVENT));
  expect(google.storedSession()).toBeNull();
});

it("forgets the token and account on sign-out, even when kept signed in", async () => {
  fakeGoogle();
  const browser = await host();
  browser.setKeepSignedIn(true);
  const signIn = browser.connect(false);
  await grant();
  await signIn;
  expect(localStorage.getItem("chordc.googleToken")).not.toBeNull();
  browser.forget();
  expect(sessionStorage.length).toBe(0);
  expect(localStorage.getItem("chordc.googleToken")).toBeNull();
  expect(localStorage.getItem("chordc.googleEmail")).toBeNull();
});

describe("switching storage", () => {
  const unsaved = (event: Event) => event.preventDefault();
  afterEach(() => window.removeEventListener("beforeunload", unsaved));

  async function switchOver(run: () => Promise<void>) {
    vi.useFakeTimers();
    const client = await import("../api/client");
    vi.spyOn(client.api, "preferences").mockResolvedValue({
      preferences: { autosaveDelayMs: 1000 },
    } as never);
    const done = run();
    await vi.advanceTimersByTimeAsync(10_000);
    await done;
    vi.useRealTimers();
  }

  it("waits for saves, remembers the choice and starts again", async () => {
    const browser = await host();
    const confirm = vi.spyOn(window, "confirm");
    await switchOver(browser.use_drive);
    expect(localStorage.getItem("chordc.storage")).toBe("drive");
    expect(confirm).not.toHaveBeenCalled();
    expect(window.location.hash).toBe("#/home");
  });

  it("waits for work still being stored without asking", async () => {
    const browser = await host();
    window.addEventListener("beforeunload", unsaved);
    const confirm = vi.spyOn(window, "confirm");
    await switchOver(() => {
      setTimeout(() => window.removeEventListener("beforeunload", unsaved), 1500);
      return browser.use_drive();
    });
    expect(confirm).not.toHaveBeenCalled();
    expect(localStorage.getItem("chordc.storage")).toBe("drive");
  });

  it("asks before losing unsaved work, and stays if told to", async () => {
    const browser = await host();
    window.addEventListener("beforeunload", unsaved);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    await switchOver(browser.use_drive);
    expect(confirm).toHaveBeenCalledOnce();
    expect(localStorage.getItem("chordc.storage")).toBeNull();
    expect(document.body.inert).toBe(false);
  });
});
