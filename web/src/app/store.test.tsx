/** Characterization tests for the parts of the store that protect unsaved work. */
import { act, renderHook } from "@testing-library/react";
import { api } from "../api/client";
import type { CompileResult } from "../api/types";
import { DEFAULT_PREFERENCES, type Preferences } from "../preferences/schema";
import { EditorProvider, useEditor } from "./store";
import { titleStem } from "../lib/utils";
import { DEMOS } from "../lib/demos";

const DRAFTS = "chordc.tabs.v2:/music";
const song = { id: "a", path: "song.txt", name: "song.txt", source: "C G", savedSource: "C G" };

// -- an in-memory server with the real revision rules --------------------
let files: Map<string, string>;
let held: { match: string; gate: Promise<void> } | null;
let readOnly = false;
const rev = (source: string) => `rev:${source}`;

/** Keep the next request matching "METHOD url" from reaching the server. */
function hold(match: string): () => Promise<void> {
  let open!: () => void;
  held = { match, gate: new Promise<void>((resolve) => (open = resolve)) };
  return () => act(async () => open());
}

function serve(method: string, url: URL, body: Record<string, string>): [number, object] {
  const path = url.searchParams.get("path") ?? body.path;
  const current = files.get(path);
  switch (`${method} ${url.pathname}`) {
    case "GET /api/tree":
      return [200, { folder: "/music", entries: [] }];
    case "GET /api/file": {
      if (current === undefined) return [404, { error: "file not found" }];
      const same = url.searchParams.get("revision") === rev(current);
      const text = same ? { unchanged: true } : { source: current };
      return [200, { path, revision: rev(current), ...text }];
    }
    case "POST /api/file/new":
      if (readOnly) return [403, { error: "Permission denied" }];
      if (current !== undefined) return [400, { error: "a file or folder with that name exists" }];
      files.set(path, body.source);
      return [200, { path, kind: "file" }];
    case "POST /api/file": {
      const base = body.baseRevision;
      if (base !== undefined && current !== body.source) {
        const revision = current === undefined ? null : rev(current);
        if (revision !== base) return [409, { error: "changed", revision }];
      }
      files.set(path, body.source);
      return [200, { path, revision: rev(body.source) }];
    }
    case "POST /api/file/rename":
    case "DELETE /api/file":
      for (const [key, value] of [...files]) {
        if (key !== path && !key.startsWith(path + "/")) continue;
        files.delete(key);
        if (body.newPath) files.set(body.newPath + key.slice(path.length), value);
      }
      return [200, { path: body.newPath ?? path }];
    default:
      return [200, { token: "t", issues: [], lines: [] }];
  }
}

async function fakeFetch(input: string, init: RequestInit = {}) {
  const method = init.method ?? "GET";
  const wait = held && `${method} ${input}`.startsWith(held.match) ? held.gate : null;
  if (wait) held = null;
  await wait;
  const [status, payload] = serve(
    method,
    new URL(input, "http://x"),
    JSON.parse((init.body as string) ?? "{}"),
  );
  return { ok: status < 400, status, statusText: "", json: async () => payload };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

const pass = (ms = 0) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));

async function boot(preferences: Partial<Preferences> = {}) {
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true,
    issues: [],
    preferences: { ...DEFAULT_PREFERENCES, autoCompile: false, ...preferences },
  } as never);
  const hook = renderHook(() => useEditor(), { wrapper: EditorProvider });
  await pass();
  expect(hook.result.current.ready).toBe(true);
  return hook.result;
}

const storeDrafts = (key: string, ...tabs: object[]) =>
  localStorage.setItem(key, JSON.stringify({ activeId: "a", tabs }));

beforeEach(() => {
  vi.useFakeTimers();
  localStorage.clear();
  window.location.hash = "";
  files = new Map([["song.txt", "C G"]]);
  held = null;
  readOnly = false;
  vi.stubGlobal("fetch", fakeFetch);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("starts with no tab, and an untouched demo sheet is not unsaved work", async () => {
  const editor = await boot();
  expect(editor.current.tabs).toEqual([]);
  expect(window.location.hash).toBe("#/home");

  const confirm = vi.spyOn(window, "confirm");
  act(() => void editor.current.openDemo(DEMOS[0]));
  act(() => void editor.current.openDemo(DEMOS[0]));
  expect(editor.current.tabs.map((tab) => tab.name)).toEqual([`${DEMOS[0].title}.txt`]);
  act(() => editor.current.closeTab(editor.current.activeId!));
  expect(confirm).not.toHaveBeenCalled();
  expect(editor.current.tabs).toEqual([]);
});

it("opens a demo sheet with its options and writes nothing, in Google Drive too", async () => {
  const editor = await boot();
  vi.spyOn(api, "tree").mockResolvedValue({ folder: "/music", storage: "drive", entries: [] });
  await act(() => editor.current.refreshTree(true));
  const create = vi.spyOn(api, "create");
  const demo = DEMOS.find((item) => Object.keys(item.options).length)!;
  act(() => void editor.current.openDemo(demo));
  await pass(5000);
  expect(editor.current.tree?.storage).toBe("drive");
  expect(editor.current.activeTab?.path).toBeNull();
  expect(editor.current.compileOptions).toMatchObject(demo.options);
  expect(create).not.toHaveBeenCalled();
  expect([...files.keys()]).toEqual(["song.txt"]);
});

it("writes a new chart at once, without overwriting a file it did not know about", async () => {
  // The tree lists nothing: song.txt "appeared" between the look and the write.
  const editor = await boot();
  const tree = vi.spyOn(api, "tree").mockResolvedValue({
    folder: "/music",
    entries: [{ path: "song.txt", name: "song.txt", kind: "file" }],
  } as never);
  await act(async () => editor.current.newTab("F", "song.txt"));
  await pass();
  expect(tree).toHaveBeenCalled();
  expect(files.get("song.txt")).toBe("C G");
  expect(files.get("song-2.txt")).toBe("F");
  expect(editor.current.activeTab).toMatchObject({ path: "song-2.txt", revision: rev("F") });
  expect(editor.current.isDirty(editor.current.activeTab)).toBe(false);
  // Names differing only in case are the same file on Windows.
  await act(async () => editor.current.newTab("G", "SONG.txt"));
  await pass();
  expect(files.get("SONG-3.txt")).toBe("G");
});

it("keeps a new chart as an unsaved tab when the folder cannot be written", async () => {
  const editor = await boot();
  readOnly = true;
  await act(async () => editor.current.newTab("F", "Night Train.txt", "gigs"));
  await pass();
  expect(editor.current.activeTab).toMatchObject({ path: null, name: "gigs/Night Train.txt", source: "F" });
  expect(editor.current.toasts.map((item) => item.message)).toContain(
    "Could not create in the folder, kept as an unsaved tab: Permission denied",
  );
});

it("turns a title into a file name Windows accepts", () => {
  expect(titleStem("AC/DC Test")).toBe("AC-DC Test");
  expect(titleStem(" .38 Special... ")).toBe("38 Special");
  expect(titleStem("CON")).toBe("CON_");
  expect(titleStem("com1.live")).toBe("com1_.live");
  expect(titleStem("Contact")).toBe("Contact");
  expect(titleStem("..")).toBe("");
});

it("restores this folder's unsaved draft and flags it as recovered", async () => {
  storeDrafts(DRAFTS, { ...song, source: "C G Am" });
  const editor = await boot();
  expect(editor.current.activeTab).toMatchObject({
    path: "song.txt",
    source: "C G Am",
    savedSource: "C G",
    recovered: true,
  });
  expect(editor.current.toasts.map((t) => t.message)).toContain(
    "Recovered an unsaved draft from your last session",
  );
});

it("migrates folderless drafts without giving them a disk path", async () => {
  storeDrafts("chordc.tabs.v2", { ...song, source: "C G Am" });
  const write = vi.spyOn(api, "writeFile");
  const editor = await boot({ autosave: "file" });
  expect(editor.current.activeTab).toMatchObject({ path: null, source: "C G Am" });
  expect(JSON.parse(localStorage.getItem(DRAFTS)!).tabs[0]).toMatchObject({ path: null });
  expect(localStorage.getItem("chordc.tabs.v2")).toBeNull();
  await pass(5000);
  expect(write).not.toHaveBeenCalled();
});

it("writes the draft only after the idle delay, and never when autosave is off", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot();
  await pass(1500);
  act(() => editor.current.setSource("C G F"));
  await pass(1499);
  expect(JSON.parse(localStorage.getItem(DRAFTS)!).tabs[0].source).toBe("C G");
  await pass(1);
  expect(JSON.parse(localStorage.getItem(DRAFTS)!)).toMatchObject({
    activeId: "a",
    tabs: [{ source: "C G F", savedSource: "C G", path: "song.txt" }],
  });
  expect(editor.current.lastDraftAt.a).toBeDefined();

  act(() => editor.current.updatePreferences({ autosave: "off" }));
  act(() => editor.current.setSource("C G F E"));
  await pass(5000);
  expect(JSON.parse(localStorage.getItem(DRAFTS)!).tabs[0].source).toBe("C G F");
});

it("never autosaves blank content to a file", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot({ autosave: "file" });
  const write = vi.spyOn(api, "writeFile");
  act(() => editor.current.setSource("C"));
  await pass(1000);
  act(() => editor.current.setSource(" \n "));
  await pass(10000);
  expect(write).not.toHaveBeenCalled();
  act(() => editor.current.setSource("D"));
  await pass(1500);
  expect(write.mock.calls).toEqual([["song.txt", "D", rev("C G")]]);
  expect(editor.current.isDirty(editor.current.activeTab)).toBe(false);
});

it.each(["manual", "autosave"])("never conflicts with its own %s write", async (kind) => {
  storeDrafts(DRAFTS, song);
  const editor = await boot({ autosave: kind === "manual" ? "draft" : "file" });
  const release = hold("POST /api/file");
  act(() => editor.current.setSource("C G A"));
  if (kind === "manual") await act(async () => void editor.current.save());
  else await pass(1500);
  act(() => editor.current.setSource("C G A B"));
  // A second save and a disk check queue behind the write still in flight.
  act(() => void editor.current.save());
  act(() => void window.dispatchEvent(new Event("focus")));
  await release();
  await pass(2000);
  expect(editor.current.activeTab).toMatchObject({ source: "C G A B", savedSource: "C G A B" });
  expect(editor.current.activeTab?.conflict).toBeUndefined();
  expect(files.get("song.txt")).toBe("C G A B");
});

it("stops a save over an outside change, and catches a third change too", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot();
  act(() => editor.current.setSource("mine"));
  files.set("song.txt", "theirs");
  await act(() => editor.current.save());
  expect(editor.current.activeTab?.conflict).toEqual({ revision: rev("theirs") });
  expect(files.get("song.txt")).toBe("theirs");

  files.set("song.txt", "third");
  await act(() => editor.current.overwriteDisk());
  expect(editor.current.activeTab?.conflict).toEqual({ revision: rev("third") });
  expect(files.get("song.txt")).toBe("third");

  await act(() => editor.current.overwriteDisk());
  expect(files.get("song.txt")).toBe("mine");
  expect(editor.current.isDirty(editor.current.activeTab)).toBe(false);
});

it("pauses file autosave on conflict, keeps drafts, and reopens on save", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot({ autosave: "file" });
  act(() => editor.current.setSource("mine"));
  files.set("song.txt", "theirs");
  await pass(1500);
  act(() => editor.current.dismissConflict());
  act(() => editor.current.setSource("mine too"));
  await pass(8000);
  expect(files.get("song.txt")).toBe("theirs");
  expect(editor.current.activeTab?.conflict).toMatchObject({ dismissed: true });
  expect(JSON.parse(localStorage.getItem(DRAFTS)!).tabs[0].source).toBe("mine too");

  await act(() => editor.current.save());
  expect(editor.current.activeTab?.conflict).toEqual({ revision: rev("theirs") });
  await act(() => editor.current.takeDiskVersion());
  expect(editor.current.activeTab).toMatchObject({ source: "theirs", savedSource: "theirs" });
  expect(editor.current.activeTab?.conflict).toBeUndefined();
});

it("restores against the disk: clean updates, dirty conflicts, missing keeps text", async () => {
  const tab = (id: string, source: string) =>
    ({ id, path: `${id}.txt`, name: `${id}.txt`, source, savedSource: "old" });
  storeDrafts(DRAFTS, tab("clean", "old"), tab("dirty", "mine"), tab("gone", "old"));
  files = new Map([["clean.txt", "new"], ["dirty.txt", "new"]]);
  const editor = await boot();
  const [clean, dirty, gone] = editor.current.tabs;
  expect(clean).toMatchObject({ source: "new", savedSource: "new", recovered: false });
  expect(dirty).toMatchObject({ source: "mine", conflict: { revision: rev("new") } });
  expect(gone).toMatchObject({ source: "old", conflict: { revision: null } });
  expect(editor.current.isDirty(gone)).toBe(true);
});

it("keeps drafts when the files cannot be read, and will not overwrite blind", async () => {
  storeDrafts(DRAFTS, { ...song, source: "mine" });
  vi.spyOn(api, "pollFile").mockRejectedValue(new Error("locked"));
  files.set("song.txt", "theirs");
  const editor = await boot();
  expect(editor.current.activeTab).toMatchObject({ source: "mine", recovered: true });
  await act(() => editor.current.save());
  expect(files.get("song.txt")).toBe("theirs");
  expect(editor.current.activeTab?.conflict).toEqual({ revision: rev("theirs") });
});

it("picks up outside changes, but ignores an answer overtaken by typing", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot();
  files.set("song.txt", "theirs");
  await pass(10_000);
  expect(editor.current.activeTab).toMatchObject({ source: "theirs", savedSource: "theirs" });

  files.set("song.txt", "later");
  const release = hold("GET /api/file");
  await pass(10_000);
  act(() => editor.current.setSource("typing"));
  await release();
  expect(editor.current.activeTab).toMatchObject({ source: "typing", savedSource: "theirs" });
});

it("flushes drafts on hide, and writes during continuous typing", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot();
  const stored = () => JSON.parse(localStorage.getItem(DRAFTS)!).tabs[0].source;
  await pass(1500);
  act(() => editor.current.setSource("a"));
  act(() => void window.dispatchEvent(new Event("pagehide")));
  expect(stored()).toBe("a");

  for (let i = 0; i < 6; i += 1) {
    act(() => editor.current.setSource(`b${i}`));
    await pass(1000);
  }
  expect(stored()).toMatch(/^b/);

  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("quota");
  });
  act(() => editor.current.setSource("c"));
  act(() => {
    expect(editor.current.shouldWarnOnUnload()).toBe(true);
    expect(editor.current.shouldWarnOnUnload()).toBe(true);
  });
  expect(editor.current.toasts.filter((t) => t.message.startsWith("Drafts"))).toHaveLength(1);
});

it("does not recreate or re-point a file renamed during a write", async () => {
  storeDrafts(DRAFTS, song);
  vi.spyOn(window, "prompt").mockReturnValue("new.txt");
  const editor = await boot();
  const release = hold("POST /api/file");
  act(() => editor.current.setSource("mine"));
  await act(async () => void editor.current.save()); // the write is now on the wire
  await act(async () => void editor.current.renameEntry("song.txt"));
  await release();
  await pass();
  expect([...files]).toEqual([["new.txt", "mine"]]);
  expect(editor.current.activeTab).toMatchObject({ path: "new.txt", savedSource: "mine" });
});

it("confirms before Save As replaces a file, and copies the chart's options", async () => {
  storeDrafts(DRAFTS, song);
  files.set("other.txt", "keep");
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const editor = await boot({ chartOverrides: { "song.txt": { columns: 2 } } });
  await act(() => editor.current.saveAs("other.txt"));
  expect(files.get("other.txt")).toBe("keep");
  confirm.mockReturnValue(true);
  await act(() => editor.current.saveAs("other.txt"));
  expect(files.get("other.txt")).toBe("C G");
  expect(editor.current.preferences.chartOverrides).toEqual({
    "song.txt": { columns: 2 },
    "other.txt": { columns: 2 },
  });
});

it("reports a failing autosave once per streak", async () => {
  storeDrafts(DRAFTS, song);
  const editor = await boot({ autosave: "file" });
  vi.spyOn(api, "writeFile").mockRejectedValue(new Error("locked"));
  for (const text of ["x", "y"]) {
    act(() => editor.current.setSource(text));
    await pass(1500);
  }
  const failures = editor.current.toasts.filter((t) => t.message.includes("failed"));
  expect(failures).toHaveLength(1);
});

it("ignores and aborts a stale compile", async () => {
  storeDrafts(DRAFTS, song);
  const first = deferred<CompileResult>();
  const second = deferred<CompileResult>();
  const compile = vi
    .spyOn(api, "compile")
    .mockReturnValueOnce(first.promise)
    .mockReturnValueOnce(second.promise);
  const editor = await boot();
  await pass(100); // the initial option-driven compile
  act(() => editor.current.setSource("D"));
  act(() => void editor.current.compileNow());
  expect(compile.mock.calls[0][2]?.aborted).toBe(true);
  const newer = { ok: true, pdf_base64: "Yg==" } as CompileResult;
  await act(async () => second.resolve(newer));
  await act(async () => first.resolve({ ok: false, error: "old" } as CompileResult));
  expect(editor.current.compile).toBe(newer);
  expect(editor.current.compileStatus).toBe("ok");
  expect(editor.current.compileError).toBeNull();
  expect(editor.current.outOfDate).toBe(false);
});

it("keeps tabs and chart overrides attached across rename and delete", async () => {
  const nested = { ...song, path: "set/song.txt", name: "set/song.txt" };
  storeDrafts(DRAFTS, nested);
  files = new Map([["set/song.txt", "C G"]]);
  vi.spyOn(window, "prompt").mockReturnValue("gig");
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const editor = await boot({ chartOverrides: { "set/song.txt": { columns: 2 } } });
  expect(editor.current.options).toEqual({ columns: 2 });
  await act(() => editor.current.renameEntry("set"));
  expect(editor.current.activeTab?.path).toBe("gig/song.txt");
  expect(editor.current.preferences.chartOverrides).toEqual({ "gig/song.txt": { columns: 2 } });
  expect(editor.current.options).toEqual({ columns: 2 });
  await act(() => editor.current.deleteEntry("gig"));
  expect(editor.current.tabs).toEqual([]);
  expect(editor.current.preferences.chartOverrides).toEqual({});
});

test("text typed while a delete is in flight keeps the tab open", async () => {
  files.set("other.txt", "Am");
  storeDrafts(DRAFTS, { ...song, source: "C G Am" });
  vi.spyOn(window, "confirm").mockReturnValue(true);
  const store = await boot();
  await act(() => store.current.openFile("other.txt"));
  act(() => store.current.activateTab("a"));
  const release = hold("DELETE /api/file");
  let deletion!: Promise<void>;
  act(() => void (deletion = store.current.deleteEntry("song.txt")));
  act(() => store.current.setSource("C G Am F"));
  await release();
  await act(() => deletion);
  expect(store.current.activeTab).toMatchObject({
    source: "C G Am F",
    conflict: { revision: null },
  });
  // Unedited since the confirm: it goes, unsaved text included.
  await act(() => store.current.deleteEntry("song.txt"));
  expect(store.current.tabs.map((tab) => tab.path)).toEqual(["other.txt"]);
});

test("concurrent opens of one file share a single tab", async () => {
  files.set("other.txt", "Am");
  const store = await boot();
  const release = hold("GET /api/file?path=other.txt");
  let opens!: Promise<boolean[]>;
  act(() => {
    const { openFile } = store.current;
    opens = Promise.all([openFile("other.txt"), openFile("other.txt")]);
  });
  await release();
  await pass();
  expect(await opens).toEqual([true, true]);
  expect(store.current.tabs.filter((tab) => tab.path === "other.txt")).toHaveLength(1);
});

it("asks before discarding a recovered draft", async () => {
  storeDrafts(DRAFTS, { ...song, source: "C G Am" });
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const editor = await boot();
  act(() => editor.current.discardDraft("a"));
  expect(editor.current.activeTab?.source).toBe("C G Am");
  confirm.mockReturnValue(true);
  act(() => editor.current.discardDraft("a"));
  expect(editor.current.activeTab?.source).toBe("C G");
});

it.each([
  ["My Song", "My Song.txt"],
  ["No. 5", "No. 5.txt"],
  ["AC/DC - Thunder", "AC-DC - Thunder.txt"],
  ["gigs/AC/DC.chart", "Gigs/AC-DC.chart"],
])("saves the typed name %s as %s", async (typed, path) => {
  storeDrafts(DRAFTS, { ...song, path: null, source: "---\ntitle: AC/DC\n---\nC" });
  vi.spyOn(api, "tree").mockResolvedValue({
    folder: "/music",
    entries: [{ path: "Gigs", name: "Gigs", kind: "folder" }],
  });
  const prompt = vi.spyOn(window, "prompt").mockReturnValue(typed);
  const editor = await boot();
  await act(() => editor.current.saveAs());
  expect(prompt).toHaveBeenCalledWith("Save chart as:", "AC-DC.txt");
  expect(files.has(path)).toBe(true);
});
