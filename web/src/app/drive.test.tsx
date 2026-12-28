/** Google Drive: the storage dialog, sign-in polling, picking and saving. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { api } from "../api/client";
import type { DriveStatus } from "../api/types";
import { FolderButton } from "../components/FolderButton";
import { DriveDialogs } from "../components/StorageDialog";
import { SignInCancelled, localPlace, setBrowserHost } from "../lib/host";
import { DEFAULT_PREFERENCES, type Preferences } from "../preferences/schema";
import { EditorProvider, useEditor, type EditorContextValue } from "./store";

const FOLDER = "Google Drive (me)";
const song = { id: "a", path: "song.txt", name: "song.txt", source: "C G", savedSource: "C G" };
const rev = (source: string) => `rev:${source}`;

let files: Map<string, string>;
let storage: "local" | "drive";
let drive: DriveStatus;
/** Every write the server received, as [url, body]. */
let posts: Array<[string, Record<string, unknown>]>;
/** The next file save answers 401. */
let expired: boolean;
let editor: EditorContextValue;

function serve(method: string, url: URL, body: Record<string, string>): [number, object] {
  const path = url.searchParams.get("path") ?? body.path;
  const current = files.get(path);
  switch (`${method} ${url.pathname}`) {
    case "GET /api/tree": {
      const entries = [...files.keys()].map((name) => ({ path: name, name, kind: "file" }));
      return [200, { folder: storage === "drive" ? FOLDER : "/music", storage, entries }];
    }
    case "GET /api/drive/status":
      return [200, { ...drive }];
    case "POST /api/drive/connect":
      drive = { ...drive, state: "waiting", error: "" };
      return [200, { ok: true }];
    case "POST /api/drive/cancel":
      drive = { ...drive, state: "idle" };
      return [200, { ok: true }];
    case "GET /api/file":
      if (current === undefined) return [404, { error: "file not found" }];
      return [200, { path, revision: rev(current), source: current }];
    case "POST /api/file/new":
      if (current !== undefined) return [400, { error: "exists" }];
      files.set(path, body.source);
      return [200, { path, kind: "file" }];
    case "POST /api/file": {
      if (expired) return [401, { error: "Sign in to Google Drive again" }];
      const revision = current === undefined ? null : rev(current);
      if (current !== body.source && revision !== body.baseRevision) {
        return [409, { error: "changed", revision }];
      }
      files.set(path, body.source);
      return [200, { path, revision: rev(body.source) }];
    }
    default:
      return [200, { token: "t", issues: [], lines: [] }];
  }
}

async function fakeFetch(input: string, init: RequestInit = {}) {
  const method = init.method ?? "GET";
  const body = JSON.parse((init.body as string) ?? "{}");
  if (method !== "GET") posts.push([input, body]);
  const [status, payload] = serve(method, new URL(input, "http://x"), body);
  return { ok: status < 400, status, statusText: "", json: async () => payload };
}

const sent = (url: string) => posts.filter(([to]) => to === url).map(([, body]) => body);
const pass = (ms = 0) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
const click = async (name: string) => {
  fireEvent.click(screen.getByRole("button", { name }));
  await pass();
};

function Probe() {
  editor = useEditor();
  return <FolderButton className="folder" folder={editor.tree?.folder ?? ""} />;
}

async function boot(preferences: Partial<Preferences> = {}) {
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true,
    issues: [],
    preferences: { ...DEFAULT_PREFERENCES, autoCompile: false, ...preferences },
  } as never);
  render(
    <EditorProvider>
      <Probe />
      <DriveDialogs />
    </EditorProvider>,
  );
  await pass();
  expect(editor.ready).toBe(true);
}

beforeEach(() => {
  // Fading copies of closed dialogs outlive a test: their timers were faked.
  document.body.innerHTML = "";
  vi.useFakeTimers();
  localStorage.clear();
  files = new Map([["song.txt", "C G"]]);
  storage = "local";
  posts = [];
  expired = false;
  drive = {
    ok: true,
    available: true,
    configured: true,
    configPath: "C:/data/google-client.json",
    connected: false,
    email: "",
    state: "idle",
    error: "",
    picked: [],
    skipped: [],
  };
  vi.stubGlobal("fetch", fakeFetch);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  delete window.pywebview;
  setBrowserHost(undefined);
});

it("leaves the folder name as it was when Drive is not on offer", async () => {
  drive.available = false;
  await boot();
  expect(screen.getByText("music")).toBeInTheDocument();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says Drive is unavailable, and in a browser offers no switching", async () => {
  drive.configured = false;
  await boot();
  await click("music");
  expect(screen.getByText("Google Drive is not available in this copy of chordc yet.")).toBeInTheDocument();
  expect(screen.getByText("chordc serve --drive")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /folder|Use/ })).toBeNull();
  drive.configured = true;
  await click("Check again");
  expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeInTheDocument();
});

it("polls while the browser sign-in is open, then switches the app to Drive", async () => {
  const use_drive = vi.fn(async () => undefined);
  window.pywebview = { api: { use_drive } };
  await boot();
  await click("music");
  expect(screen.queryByRole("checkbox", { name: "Keep me signed in" })).toBeNull();
  await click("Sign in with Google");
  await pass(3000);
  expect(screen.getByText("Finish signing in in your browser")).toBeInTheDocument();

  drive = { ...drive, state: "error", error: "Access was denied" };
  await pass(1000);
  expect(screen.getByRole("alert")).toHaveTextContent("Access was denied");
  expect(use_drive).not.toHaveBeenCalled();

  await click("Sign in with Google");
  drive = { ...drive, state: "idle", connected: true, email: "me" };
  await pass(1000);
  expect(use_drive).toHaveBeenCalledOnce();
});

it("cancels and stops polling when closed while waiting", async () => {
  await boot();
  await click("music");
  await click("Sign in with Google");
  const poll = vi.spyOn(api, "driveStatus");
  await click("Close dialog");
  await pass(5000);
  expect(sent("/api/drive/cancel")).toHaveLength(1);
  expect(poll).not.toHaveBeenCalled();
});

it("opens the first picked chart and names the skipped files", async () => {
  storage = "drive";
  drive = { ...drive, connected: true, email: "me" };
  await boot();
  const after = vi.fn();
  act(() => editor.openFromDrive(after));
  await pass();
  expect(sent("/api/drive/connect")).toEqual([{ pick: true }]);
  expect(screen.getByTestId("drive-pick-dialog")).toBeInTheDocument();

  files.set("picked.txt", "Am");
  drive = { ...drive, state: "idle", picked: ["picked.txt"], skipped: ["photo.png"] };
  await pass(1000);
  expect(editor.activeTab?.path).toBe("picked.txt");
  expect(editor.tree?.entries.map((entry) => entry.path)).toContain("picked.txt");
  expect(after).toHaveBeenCalledWith(true);
  expect(editor.toasts.map((item) => item.message)).toContain("Skipped, not a chart: photo.png");
  expect(screen.queryByTestId("drive-pick-dialog")).toBeNull();
});

it("creates a new chart in Drive at once, without overwriting a name", async () => {
  storage = "drive";
  await boot();
  await act(async () => editor.newTab("F", "song.txt"));
  await pass();
  expect(files.get("song.txt")).toBe("C G");
  expect(files.get("song-2.txt")).toBe("F");
  expect(editor.activeTab).toMatchObject({ path: "song-2.txt", revision: rev("F") });
});

it("asks for a PDF on manual save and on closing, never on autosave", async () => {
  storage = "drive";
  localStorage.setItem(
    `chordc.tabs.v2:${FOLDER}`,
    JSON.stringify({ activeId: "a", tabs: [song] }),
  );
  await boot({ autosave: "file", chartOverrides: { "song.txt": { columns: 2 } } });

  act(() => editor.setSource("D"));
  await pass(2000);
  expect(sent("/api/file")).toEqual([{ path: "song.txt", source: "D", baseRevision: rev("C G") }]);

  await act(() => editor.save());
  expect(sent("/api/file")[1]).toMatchObject({ pdf: true, options: { columns: 2 } });

  // Nothing changed since that PDF: closing sends nothing.
  act(() => editor.closeTab("a"));
  await pass();
  expect(sent("/api/file")).toHaveLength(2);

  await act(() => editor.openFile("song.txt"));
  act(() => editor.setSource("E"));
  await pass(2000);
  files.set("song.txt", "theirs");
  act(() => editor.closeTab(editor.activeId!));
  await pass();
  expect(sent("/api/file")[3]).toMatchObject({ source: "E", baseRevision: rev("E"), pdf: true });
  expect(files.get("song.txt")).toBe("theirs");
  expect(editor.toasts.filter((item) => item.kind === "error")).toEqual([]);
});

it("opens the storage dialog on a 401, once, and keeps the unsaved text", async () => {
  storage = "drive";
  drive = { ...drive, connected: true, email: "me" };
  await boot();
  await act(async () => void (await editor.openFile("song.txt")));
  act(() => editor.setSource("mine"));
  expired = true;
  await act(() => editor.save());
  await pass();
  expect(screen.getByText("Sign in to Google Drive again.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeInTheDocument();
  expect(editor.activeTab?.source).toBe("mine");

  await click("Close dialog");
  await act(() => editor.save());
  await pass();
  expect(screen.queryByTestId("storage-dialog")).toBeNull();
});

it("leaves an empty Drive library without a warning, but not an unsaved chart", async () => {
  storage = "drive";
  files.clear();
  await boot({ autosave: "file" });
  expect(editor.activeTab).toBeNull();
  act(() => expect(editor.shouldWarnOnUnload()).toBe(false));

  files.set("song.txt", "C G");
  await act(async () => void (await editor.openFile("song.txt")));
  act(() => editor.setSource("C G Am"));
  act(() => expect(editor.shouldWarnOnUnload()).toBe(true));
});

/** The browser build's host, standing in for `browser/google.ts`. */
function browser(connect: () => Promise<void> = async () => undefined, initialKeep = false) {
  let keep = initialKeep;
  const host = {
    connect: vi.fn(connect),
    cancel: vi.fn(),
    forget: vi.fn(),
    keepSignedIn: vi.fn(() => keep),
    setKeepSignedIn: vi.fn((value: boolean) => {
      keep = value;
    }),
    use_drive: vi.fn(async () => undefined),
    use_local: vi.fn(async () => undefined),
  };
  setBrowserHost(host);
  return host;
}

it("in the browser build, names browser storage and warns about site data", async () => {
  browser();
  drive.configured = false;
  await boot();
  await click("This browser");
  expect(screen.getByRole("region", { name: "This browser" })).toHaveTextContent("Clearing site data");
  expect(screen.getByText("Google Drive is not set up on this site.")).toBeInTheDocument();
  expect(screen.queryByText("chordc serve --drive")).toBeNull();
  expect(screen.queryByRole("button", { name: /folder|Check again/ })).toBeNull();
});

it("in the browser build, signs in through the host, switches and signs out", async () => {
  const host = browser(async () => {
    drive = { ...drive, connected: true, email: "me" };
  });
  await boot();
  await click("This browser");
  await click("Sign in with Google");
  await pass(1000);
  expect(host.connect).toHaveBeenCalledWith(false);
  expect(sent("/api/drive/connect")).toEqual([]);
  expect(host.use_drive).toHaveBeenCalledOnce();

  await click("Use Google Drive");
  expect(host.use_drive).toHaveBeenCalledTimes(2);
  await click("Sign out");
  expect(host.forget).toHaveBeenCalledOnce();
});

it("in the browser build, offers a Keep me signed in toggle when signed out", async () => {
  const host = browser();
  await boot();
  await click("This browser");
  const toggle = screen.getByRole("checkbox", { name: "Keep me signed in" });
  expect(toggle).not.toBeChecked();
  expect(toggle).toHaveAccessibleDescription(/about an hour/);
  fireEvent.click(toggle);
  expect(host.setKeepSignedIn).toHaveBeenCalledWith(true);
  expect(toggle).toBeChecked();
  fireEvent.click(toggle);
  expect(host.setKeepSignedIn).toHaveBeenLastCalledWith(false);
  expect(toggle).not.toBeChecked();
});

it("in the browser build, shows the saved Keep me signed in choice when signed in", async () => {
  browser(undefined, true);
  drive = { ...drive, connected: true, email: "me" };
  await boot();
  await click("This browser");
  expect(screen.getByRole("checkbox", { name: "Keep me signed in" })).toBeChecked();
});

it("in the browser build, shows no error and switches nothing when the popup is closed", async () => {
  const host = browser(async () => {
    throw new SignInCancelled();
  });
  await boot();
  await click("This browser");
  await click("Sign in with Google");
  await pass(2000);
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.getByRole("button", { name: "Sign in with Google" })).toBeInTheDocument();
  expect(host.use_drive).not.toHaveBeenCalled();
});

it("in the browser build, one click renews an expired sign-in and keeps the edits", async () => {
  storage = "drive";
  drive = { ...drive, connected: true, email: "me" };
  const host = browser(async () => {
    expired = false;
  });
  await boot();
  await act(async () => void (await editor.openFile("song.txt")));
  act(() => editor.setSource("mine"));
  expired = true;
  await act(() => editor.save());
  await pass();
  await click("Sign in with Google");
  await pass(1000);
  expect(host.connect).toHaveBeenCalledOnce();
  expect(screen.queryByText("Sign in to Google Drive again.")).toBeNull();
  expect(editor.activeTab?.source).toBe("mine");
  await click("Use this browser");
  expect(host.use_local).toHaveBeenCalledOnce();
});

it("in the browser build, saves a changed setting at once and words places for a browser", async () => {
  files.clear();
  browser();
  await boot();
  act(() => editor.updatePreferences({ drivePdf: false }));
  await pass();
  expect(sent("/api/preferences").at(-1)).toMatchObject({ preferences: { drivePdf: false } });
  expect(localPlace("this folder")).toBe("this browser");
});
