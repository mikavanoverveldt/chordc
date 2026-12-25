/** Moving into a new folder, and renaming by the title the list shows. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { api, LIBRARY_CHANGED_EVENT } from "../api/client";
import { EditorProvider, useEditor, type EditorContextValue } from "../app/store";
import { DEFAULT_PREFERENCES } from "../preferences/schema";
import { HomeScreen } from "./HomeScreen";

const CHART = "---\ntitle: Freight Train\n---\n\nC G\n";
let files: Map<string, string>;
let editor: EditorContextValue;
const openChart = vi.fn();

function Probe() {
  editor = useEditor();
  return editor.ready ? <HomeScreen onOpenEditor={vi.fn()} onOpenChart={openChart} onEditInCompilation={vi.fn()} /> : null;
}

const pass = () => act(async () => void (await new Promise((done) => setTimeout(done, 0))));

beforeEach(async () => {
  localStorage.clear();
  files = new Map([["a.txt", CHART], ["b.txt", CHART]]);
  const read = (path: string) => ({ path, source: files.get(path)!, revision: files.get(path)! });
  const move = (from: string, to: string) => {
    files.set(to, files.get(from)!);
    files.delete(from);
  };
  vi.spyOn(api, "preferences").mockResolvedValue({
    exists: true, issues: [], preferences: { ...DEFAULT_PREFERENCES, autoCompile: false },
  } as never);
  vi.spyOn(api, "vocabulary").mockResolvedValue({} as never);
  vi.spyOn(api, "tree").mockImplementation(async () => ({
    folder: "/music", storage: "local",
    entries: [...files.keys()].map((path) => ({ path, name: path, kind: "file" })),
  }) as never);
  vi.spyOn(api, "library").mockImplementation(async () => ({
    folder: "/music", folders: [], compilations: [], recent: [], counts: {},
    charts: [...files.keys()].map((path) => ({
      path, name: path.split("/").pop()!, folder: path.includes("/") ? path.split("/")[0] : "",
      title: /title: (.*)/.exec(files.get(path)!)![1], artist: "", key: "", edited: 0,
    })),
  }) as never);
  vi.spyOn(api, "readFile").mockImplementation(async (path) => read(path) as never);
  vi.spyOn(api, "pollFile").mockImplementation(async (path) => read(path) as never);
  vi.spyOn(api, "create").mockImplementation(async (path) => ({ path, kind: "folder" }) as never);
  vi.spyOn(api, "rename").mockImplementation(async (from, to) => {
    move(from, to);
    return { path: to } as never;
  });
  vi.spyOn(api, "writeFile").mockImplementation(async (path, source) => {
    files.set(path, source);
    return { path, revision: source } as never;
  });
  render(<EditorProvider><Probe /></EditorProvider>);
  await pass();
});
afterEach(() => vi.restoreAllMocks());

it("moves the whole selection into a folder made from the Move menu", async () => {
  vi.spyOn(window, "prompt").mockReturnValue("Gig");
  fireEvent.click(screen.getByTestId("home-chart-a.txt"));
  fireEvent.click(screen.getByTestId("home-chart-b.txt"), { ctrlKey: true });
  await pass();
  fireEvent.click(screen.getByTestId("home-action-move"));
  fireEvent.click(screen.getByText("New folder…"));
  await pass();
  expect([...files.keys()]).toEqual(["Gig/a.txt", "Gig/b.txt"]);
});

it("deletes a Drive folder from its menu, and Undo brings it back", async () => {
  let there = true;
  const folders = () => (there ? [{ path: "Gig", name: "Gig" }] : []);
  vi.mocked(api.tree).mockImplementation(async () => ({
    folder: "Drive", storage: "drive",
    entries: folders().map((folder) => ({ ...folder, kind: "folder" })),
  }) as never);
  vi.mocked(api.library).mockImplementation(async () => ({
    folder: "Drive", folders: folders(), compilations: [], recent: [], counts: {}, charts: [],
  }) as never);
  const remove = vi.spyOn(api, "remove").mockImplementation(async (path) => {
    there = false;
    return { ok: true, path, trash_id: "1" };
  });
  const restore = vi.spyOn(api, "restore").mockImplementation(async () => {
    there = true;
    return { restored: [{ path: "Gig", kind: "folder" }] } as never;
  });
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  await act(async () => {
    window.dispatchEvent(new Event(LIBRARY_CHANGED_EVENT));
    await editor.refreshTree(true);
  });
  const folder = () => screen.queryByTitle("Gig");
  const choose = () => {
    fireEvent.contextMenu(folder()!);
    fireEvent.click(screen.getByRole("menuitem", { name: "Delete" }));
  };
  choose();
  await pass();
  expect(confirm.mock.calls[0][0]).toContain("whole folder goes to Google Drive's trash");
  expect(remove).not.toHaveBeenCalled();

  confirm.mockReturnValue(true);
  choose();
  await pass();
  expect(remove).toHaveBeenCalledWith("Gig");
  expect(folder()).toBeNull();

  await act(async () => editor.toasts.at(-1)!.action!.run());
  await pass();
  expect(restore).toHaveBeenCalledWith("1");
  expect(folder()).toBeInTheDocument();
});

it("renames the open folder from its menu and stays in it", async () => {
  let name = "Gig";
  vi.mocked(api.library).mockImplementation(async () => ({
    folder: "/music", folders: [{ path: name, name }], compilations: [], recent: [], counts: {}, charts: [],
  }) as never);
  vi.mocked(api.rename).mockImplementation(async (_from, to) => {
    name = to;
    return { path: to } as never;
  });
  await act(async () => void window.dispatchEvent(new Event(LIBRARY_CHANGED_EVENT)));
  fireEvent.click(screen.getByTitle("Gig"));
  vi.spyOn(window, "prompt").mockReturnValue("Tour");
  fireEvent.click(screen.getByRole("button", { name: "Actions for Gig" }));
  fireEvent.click(screen.getByRole("menuitem", { name: "Rename" }));
  await pass();
  expect(api.rename).toHaveBeenCalledWith("Gig", "Tour");
  expect(screen.queryByTitle("Gig")).toBeNull();
  expect(screen.getByTitle("Tour")).toHaveAttribute("aria-current", "page");
});

it("renames the title shown and the file, keeping unsaved text unsaved", async () => {
  await act(async () => void (await editor.openFile("a.txt")));
  act(() => editor.setSource(CHART + "D\n"));
  fireEvent.contextMenu(screen.getByTestId("home-chart-a.txt"));
  fireEvent.click(screen.getByRole("menuitem", { name: /Rename/ }));
  const input = screen.getByLabelText("New chart name");
  expect(input).toHaveValue("Freight Train");
  fireEvent.change(input, { target: { value: "Night Train" } });
  fireEvent.click(screen.getByRole("button", { name: "Rename" }));
  await pass();
  const renamed = CHART.replace("Freight", "Night");
  expect(files.get("Night Train.txt")).toBe(renamed);
  expect(editor.activeTab).toMatchObject({
    path: "Night Train.txt", source: renamed + "D\n", savedSource: renamed, revision: renamed,
  });
  expect(editor.activeTab?.conflict).toBeUndefined();
});

it("leaves a conflicted chart's file text alone and retitles the tab", async () => {
  await act(async () => void (await editor.openFile("a.txt")));
  act(() => editor.setSource(CHART + "D\n"));
  files.set("a.txt", CHART + "E\n");
  await act(async () => void window.dispatchEvent(new Event("focus")));
  await pass();
  await act(async () => void (await editor.retitle("a.txt", "Night Train")));
  expect(files.get("Night Train.txt")).toBe(CHART + "E\n");
  expect(editor.activeTab?.source).toBe(CHART.replace("Freight", "Night") + "D\n");
});

it("opens on a tap and selects on a long press with a coarse pointer", async () => {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query === "(pointer: coarse)", addEventListener: vi.fn(), removeEventListener: vi.fn(),
  }));
  // Typing re-renders, so the screen reads the stubbed pointer.
  fireEvent.change(screen.getByTestId("home-search"), { target: { value: "Freight" } });
  await pass();
  fireEvent.click(screen.getByTestId("home-chart-a.txt"));
  expect(openChart).toHaveBeenCalledWith("a.txt", expect.anything());

  openChart.mockClear();
  const row = screen.getByTestId("home-chart-b.txt");
  vi.useFakeTimers();
  fireEvent.pointerDown(row, { isPrimary: true });
  act(() => void vi.advanceTimersByTime(500));
  fireEvent.click(row);
  vi.useRealTimers();
  expect(row).toHaveAttribute("aria-selected", "true");
  // In selection mode a tap toggles.
  fireEvent.pointerDown(document.body);
  fireEvent.click(screen.getByTestId("home-chart-a.txt"));
  expect(screen.getByTestId("home-chart-a.txt")).toHaveAttribute("aria-selected", "true");
  expect(openChart).not.toHaveBeenCalled();
  vi.unstubAllGlobals();
});
